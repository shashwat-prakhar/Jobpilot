"""Text normalization, HTML cleaning, and content hashing for job postings."""

import hashlib
import html
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")
_TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "ref",
    "source",
}


def strip_html(raw_html: str) -> str:
    """Strip HTML tags, unescape HTML entities, and collapse whitespace."""
    if not raw_html:
        return ""
    # Strip HTML tags
    text_without_tags = _HTML_TAG_RE.sub(" ", raw_html)
    # Unescape HTML entities (&amp; &lt; etc.)
    unescaped = html.unescape(text_without_tags)
    # Collapse multiple whitespaces/newlines to clean single spaces/lines
    collapsed = _WHITESPACE_RE.sub(" ", unescaped).strip()
    return collapsed


def canonicalize_url(raw_url: str) -> str:
    """Normalize URLs by stripping tracking query params and lowercasing host."""
    if not raw_url:
        return ""
    parsed = urlparse(raw_url.strip())
    # Keep non-tracking query parameters
    filtered_queries = [
        (k, v) for k, v in parse_qsl(parsed.query) if k.lower() not in _TRACKING_PARAMS
    ]
    new_query = urlencode(filtered_queries)
    return urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/"),
            parsed.params,
            new_query,
            "",  # strip fragment
        )
    )


def compute_content_hash(title: str, company: str, description: str) -> str:
    """Compute deterministic SHA-256 hash over normalized job content."""
    normalized_title = strip_html(title).strip().lower()
    normalized_company = strip_html(company).strip().lower()
    normalized_desc = strip_html(description).strip().lower()

    payload = f"{normalized_title}|{normalized_company}|{normalized_desc}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
