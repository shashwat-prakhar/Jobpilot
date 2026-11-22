"""Unit tests for text normalization, HTML stripping, and content hashing."""

from jobpilot.ingestion.normalize import canonicalize_url, compute_content_hash, strip_html


def test_strip_html_basic() -> None:
    raw = "<div><h1>Senior Python Engineer</h1><p>We are hiring! &amp; growing fast.</p></div>"
    expected = "Senior Python Engineer We are hiring! & growing fast."
    assert strip_html(raw) == expected


def test_strip_html_empty_and_whitespace() -> None:
    assert strip_html("") == ""
    assert strip_html("   \n\t  ") == ""


def test_canonicalize_url_strips_tracking() -> None:
    url = "https://example.com/jobs/123/?utm_source=twitter&utm_medium=social&ref=newsletter&app_id=456"
    expected = "https://example.com/jobs/123?app_id=456"
    assert canonicalize_url(url) == expected


def test_canonicalize_url_clean() -> None:
    url = "https://example.com/jobs/dev-lead"
    assert canonicalize_url(url) == "https://example.com/jobs/dev-lead"


def test_compute_content_hash_deterministic() -> None:
    h1 = compute_content_hash("Backend Engineer", "Acme Corp", "Build robust APIs in Python.")
    h2 = compute_content_hash("  Backend Engineer  ", "ACME CORP", "Build robust APIs in Python.  ")
    assert h1 == h2
    assert len(h1) == 64


def test_compute_content_hash_any_field_change_alters_hash() -> None:
    base_title = "Backend Engineer"
    base_company = "Acme Corp"
    base_desc = "Build robust APIs in Python."
    base_hash = compute_content_hash(base_title, base_company, base_desc)

    # 1. Title change alters hash
    assert compute_content_hash("Frontend Engineer", base_company, base_desc) != base_hash

    # 2. Company change alters hash
    assert compute_content_hash(base_title, "Beta Corp", base_desc) != base_hash

    # 3. Description change alters hash
    assert compute_content_hash(base_title, base_company, "Different description") != base_hash
