"""Hacker News 'Who is hiring?' job ingestion source via Algolia HN Search API."""

import re
from collections.abc import Iterable
from datetime import UTC, datetime

import httpx

from jobpilot.config import get_settings
from jobpilot.ingestion.normalize import strip_html
from jobpilot.ingestion.sources.base import Source
from jobpilot.logging import get_logger
from jobpilot.schemas.job import RawJob

logger = get_logger(__name__)


class HNHiringSource(Source):
    """Fetches job postings from the monthly Hacker News 'Ask HN: Who is hiring?' thread

    via the public Algolia HN Search API using date-sorted search.
    """

    def __init__(self, api_url: str | None = None) -> None:
        settings = get_settings()
        self.api_url = api_url or settings.hn_algolia_api_url

    @property
    def name(self) -> str:
        return "hn_hiring"

    def _get_latest_thread(self, client: httpx.Client) -> tuple[int, str, str] | None:
        """Find the story ID, title, and date of the most recent 'Ask HN: Who is hiring?' thread.

        Uses Algolia's search_by_date endpoint to ensure the newest chronological post is chosen.
        """
        search_url = f"{self.api_url}/search_by_date"
        params = {
            "query": "Ask HN: Who is hiring?",
            "tags": "story,author_whoishiring",
            "hitsPerPage": 10,
        }
        try:
            resp = client.get(search_url, params=params)
            resp.raise_for_status()
            data = resp.json()
            hits = data.get("hits", [])
            for hit in hits:
                title = str(hit.get("title") or "").strip()
                # Must start with 'Ask HN: Who is hiring?'
                if title.lower().startswith("ask hn: who is hiring"):
                    story_id = hit.get("objectID")
                    created_at = str(hit.get("created_at") or "")
                    if story_id:
                        return int(story_id), title, created_at
        except Exception as exc:
            logger.error("hn_search_thread_failed", error=str(exc))
        return None

    def fetch(self, limit: int | None = None) -> Iterable[RawJob]:
        """Fetch top-level comments representing job openings from the latest thread.

        Treats all retrieved fields strictly as untrusted data.
        """
        headers = {
            "User-Agent": "JobPilot/0.1.0 (Job Matching Research Project; contact@jobpilot.local)",
            "Accept": "application/json",
        }

        try:
            with httpx.Client(timeout=30.0, headers=headers, follow_redirects=True) as client:
                latest = self._get_latest_thread(client)
                if not latest:
                    logger.warning("hn_hiring_no_thread_found")
                    return

                story_id, thread_title, thread_date = latest
                logger.info(
                    "hn_hiring_thread_selected",
                    story_id=story_id,
                    title=thread_title,
                    date=thread_date,
                )

                # Query comments for this specific story
                comments_url = f"{self.api_url}/search"
                page = 0
                count = 0
                max_hits_per_page = 50

                while True:
                    params = {
                        "tags": f"comment,story_{story_id}",
                        "hitsPerPage": max_hits_per_page,
                        "page": page,
                    }
                    resp = client.get(comments_url, params=params)
                    resp.raise_for_status()
                    data = resp.json()
                    hits = data.get("hits", [])
                    if not hits:
                        break

                    for hit in hits:
                        comment_id = str(hit.get("objectID") or "")
                        # Top-level comments have parent_id equal to the story_id
                        parent_id = hit.get("parent_id")
                        if parent_id != story_id:
                            continue

                        raw_html = hit.get("comment_text") or ""
                        if not raw_html:
                            continue

                        clean_text = strip_html(raw_html)
                        if len(clean_text) < 50:
                            # Skip low-content noise/meta comments
                            continue

                        # Extract metadata heuristics from the first HTML paragraph/line
                        # (before strip_html collapses <p>/<br>/newlines into spaces)
                        html_lines = [
                            strip_html(seg)
                            for seg in re.split(
                                r"(?:<p\b[^>]*>|</p>|<br\s*/?>|\r?\n)", raw_html, flags=re.I
                            )
                        ]
                        first_line = next((ln for ln in html_lines if ln), "")

                        # First line on HN hiring typically formatted: "Company | Title | Location | Remote"
                        parts = [p.strip() for p in re.split(r"[|;•]", first_line) if p.strip()]
                        company = (parts[0] if parts else "HN Hiring Company")[:255]
                        title = (parts[1] if len(parts) > 1 else "Software Engineer")[:255]
                        location = (parts[2] if len(parts) > 2 else "Remote / See description")[
                            :255
                        ]

                        created_at = datetime.now(UTC)
                        created_at_i = hit.get("created_at_i")
                        if isinstance(created_at_i, (int, float)):
                            try:
                                created_at = datetime.fromtimestamp(created_at_i, tz=UTC)
                            except (ValueError, OSError):
                                pass

                        url = f"https://news.ycombinator.com/item?id={comment_id}"

                        yield RawJob(
                            source=self.name,
                            source_id=comment_id,
                            url=url,
                            title=title,
                            company=company,
                            location=location,
                            description=clean_text,
                            posted_at=created_at,
                            raw_payload={"story_id": story_id, "by": hit.get("author")},
                        )

                        count += 1
                        if limit is not None and count >= limit:
                            return

                    nb_pages = data.get("nbPages", 0)
                    page += 1
                    if page >= nb_pages:
                        break

        except Exception as exc:
            logger.error("hn_hiring_fetch_failed", error=str(exc))
