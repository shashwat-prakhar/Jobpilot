"""RemoteOK job ingestion source."""

from collections.abc import Iterable
from datetime import UTC, datetime

import httpx

from jobpilot.config import get_settings
from jobpilot.ingestion.sources.base import Source
from jobpilot.logging import get_logger
from jobpilot.schemas.job import RawJob

logger = get_logger(__name__)


class RemoteOKSource(Source):
    """Fetches remote job listings from the RemoteOK public JSON API."""

    def __init__(self, api_url: str | None = None) -> None:
        settings = get_settings()
        self.api_url = api_url or settings.remoteok_api_url

    @property
    def name(self) -> str:
        return "remoteok"

    def fetch(self, limit: int | None = None) -> Iterable[RawJob]:
        """
        Fetch postings from RemoteOK.

        Treats all retrieved fields strictly as untrusted data.
        """
        headers = {
            "User-Agent": "JobPilot/0.1.0 (Job Matching Research Project; contact@jobpilot.local)",
            "Accept": "application/json",
        }
        logger.info("fetching_remoteok_jobs", url=self.api_url)

        try:
            with httpx.Client(timeout=30.0, follow_redirects=True) as client:
                response = client.get(self.api_url, headers=headers)
                response.raise_for_status()
                data = response.json()
        except Exception as exc:
            logger.error("remoteok_fetch_failed", error=str(exc))
            return []

        if not isinstance(data, list):
            logger.warning("remoteok_unexpected_payload_format", type=type(data).__name__)
            return []

        count = 0
        for item in data:
            if not isinstance(item, dict):
                continue

            # First item in RemoteOK is often a metadata/legal disclaimer object
            job_id = str(item.get("id") or "")
            position = str(item.get("position") or "")
            if not job_id or not position:
                continue

            # Extract fields safely as untrusted data
            company = str(item.get("company") or "Unknown Company")
            url = str(item.get("url") or f"https://remoteok.com/l/{job_id}")
            location = str(item.get("location") or "Remote")
            description = str(item.get("description") or "")
            epoch_time = item.get("date")

            posted_at = datetime.now(UTC)
            if isinstance(epoch_time, (int, float)):
                try:
                    posted_at = datetime.fromtimestamp(epoch_time, tz=UTC)
                except (ValueError, OSError):
                    pass
            elif isinstance(epoch_time, str):
                try:
                    posted_at = datetime.fromisoformat(epoch_time.replace("Z", "+00:00"))
                except ValueError:
                    pass

            tags = item.get("tags") or []
            if isinstance(tags, list):
                raw_tags = [str(t) for t in tags]
            else:
                raw_tags = []

            yield RawJob(
                source=self.name,
                source_id=job_id,
                url=url,
                title=position,
                company=company,
                location=location,
                description=description,
                posted_at=posted_at,
                raw_payload={"tags": raw_tags},
            )

            count += 1
            if limit is not None and count >= limit:
                break
