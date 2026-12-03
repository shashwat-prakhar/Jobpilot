"""Unit tests for RemoteOK and Hacker News hiring job sources using recorded fixtures."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from jobpilot.ingestion.sources.hn_hiring import HNHiringSource
from jobpilot.ingestion.sources.remoteok import RemoteOKSource

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"


@pytest.fixture
def remoteok_fixture() -> list[dict]:
    path = FIXTURES_DIR / "remoteok_sample.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def hn_algolia_fixture() -> dict:
    path = FIXTURES_DIR / "hn_algolia_sample.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_remoteok_source_parsing_with_fixture(
    remoteok_fixture: list[dict], capsys: pytest.CaptureFixture
) -> None:
    """RemoteOK parsing against recorded JSON fixture:

    - Legal/metadata first element skipped
    - Malformed job skipped with a logged warning
    - Salary 0 -> None
    - Valid job records parsed
    - No live network
    """
    source = RemoteOKSource()

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.json.return_value = remoteok_fixture
        mock_response.raise_for_status.return_value = None
        mock_client.get.return_value = mock_response
        mock_client_cls.return_value.__enter__.return_value = mock_client

        jobs = list(source.fetch())

        # In recorded real remoteok_sample.json (11 total items):
        # idx 0: real legal disclaimer -> skipped
        # idx 1: real job 1137959 (raw salary_min: 0) -> valid job
        # idx 2: injected corrupt listing -> skipped with warning
        # idx 3..10: real listings -> valid jobs
        assert len(jobs) == 9

        # Check malformed job logged warning
        out = capsys.readouterr().out
        assert "remoteok_malformed_job_skipped" in out

        # Check salary 0 -> None on job 1137959
        job_first = jobs[0]
        assert job_first.source_id == "1137959"
        assert job_first.salary_min is None
        assert job_first.salary_max is None


def test_remoteok_source_limit_honored(remoteok_fixture: list[dict]) -> None:
    """Verify limit parameter stops iteration early."""
    source = RemoteOKSource()

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.json.return_value = remoteok_fixture
        mock_response.raise_for_status.return_value = None
        mock_client.get.return_value = mock_response
        mock_client_cls.return_value.__enter__.return_value = mock_client

        jobs = list(source.fetch(limit=2))
        assert len(jobs) == 2
        assert jobs[0].source_id == "1137959"


def test_hn_hiring_source_parsing_with_fixture(hn_algolia_fixture: dict) -> None:
    """HN Algolia parsing against recorded fixture:

    - Latest story ID identified
    - Top-level comments parsed as jobs
    - Sub-comments skipped
    - No live network
    """
    source = HNHiringSource()

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()

        def mock_get(url, params=None):
            resp = MagicMock()
            if "search_by_date" in url:
                resp.json.return_value = hn_algolia_fixture["thread_search"]
            else:
                resp.json.return_value = hn_algolia_fixture["comments"]
            resp.raise_for_status.return_value = None
            return resp

        mock_client.get.side_effect = mock_get
        mock_client_cls.return_value.__enter__.return_value = mock_client

        jobs = list(source.fetch())

        # Top-level comments only from November 2026 thread
        assert len(jobs) == 19
        assert jobs[0].source == "hn_hiring"
        assert jobs[0].source_id == "50518905"
        assert "outGoing" in jobs[0].company


def test_hn_hiring_source_limit_honored(hn_algolia_fixture: dict) -> None:
    source = HNHiringSource()

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()

        def mock_get(url, params=None):
            resp = MagicMock()
            if "search_by_date" in url:
                resp.json.return_value = hn_algolia_fixture["thread_search"]
            else:
                resp.json.return_value = hn_algolia_fixture["comments"]
            resp.raise_for_status.return_value = None
            return resp

        mock_client.get.side_effect = mock_get
        mock_client_cls.return_value.__enter__.return_value = mock_client

        jobs = list(source.fetch(limit=1))
        assert len(jobs) == 1
        assert jobs[0].source_id == "50518905"


def test_hn_hiring_source_selects_newest_thread_by_date(capsys: pytest.CaptureFixture) -> None:
    """When several threads are returned from search_by_date, the newest thread starting with

    'Ask HN: Who is hiring?' is selected, and its title and date are logged.
    """
    source = HNHiringSource()

    mock_search_results = {
        "hits": [
            {
                "objectID": "99999999",
                "title": "Ask HN: Freelancer? Seeking Freelancer? (November 2026)",  # Different thread
                "created_at": "2026-11-03T16:00:00Z",
            },
            {
                "objectID": "50338728",
                "title": "Ask HN: Who is hiring? (November 2026)",  # Newest valid thread
                "created_at": "2026-11-02T16:01:37Z",
            },
            {
                "objectID": "49922569",
                "title": "Ask HN: Who is hiring? (October 2026)",  # Older thread
                "created_at": "2026-10-01T15:02:07Z",
            },
            {
                "objectID": "49522897",
                "title": "Ask HN: Who is hiring? (September 2026)",  # Even older thread
                "created_at": "2026-09-01T15:01:17Z",
            },
        ]
    }

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_resp = MagicMock()
        mock_resp.json.return_value = mock_search_results
        mock_resp.raise_for_status.return_value = None
        mock_client.get.return_value = mock_resp
        mock_client_cls.return_value.__enter__.return_value = mock_client

        thread_info = source._get_latest_thread(mock_client)
        assert thread_info is not None
        story_id, title, created_at = thread_info

        # Must pick November 2026 (50338728), skipping Freelancer and older threads
        assert story_id == 50338728
        assert title == "Ask HN: Who is hiring? (November 2026)"
        assert created_at == "2026-11-02T16:01:37Z"

        # Also test log output on fetch()
        mock_comments = {"nbPages": 1, "hits": []}

        def mock_get(url, params=None):
            r = MagicMock()
            r.json.return_value = mock_search_results if "search_by_date" in url else mock_comments
            r.raise_for_status.return_value = None
            return r

        mock_client.get.side_effect = mock_get
        list(source.fetch())

        out = capsys.readouterr().out
        assert "hn_hiring_thread_selected" in out
        assert "Ask HN: Who is hiring? (November 2026)" in out


def test_hn_hiring_extracts_first_paragraph_and_bounds_lengths() -> None:
    """Header fields are parsed from the first paragraph before <p> body text and bounded to <=255 chars."""
    source = HNHiringSource()
    long_body = "We are building large-scale distributed infrastructure. " * 20
    mock_thread = {
        "hits": [
            {
                "objectID": "50716606",
                "title": "Ask HN: Who is hiring? (December 2026)",
                "created_at": "2026-12-01T16:01:40Z",
            }
        ]
    }
    mock_comments = {
        "nbPages": 1,
        "hits": [
            {
                "objectID": "50737644",
                "parent_id": 50716606,
                "comment_text": (
                    f"NX1 Capital | AI Engineer | On-site (NYC) Full-time<p>{long_body}</p>"
                ),
                "created_at_i": 1796251685,
                "author": "nx1",
            }
        ],
    }

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()

        def mock_get(url, params=None):
            r = MagicMock()
            r.json.return_value = mock_thread if "search_by_date" in url else mock_comments
            r.raise_for_status.return_value = None
            return r

        mock_client.get.side_effect = mock_get
        mock_client_cls.return_value.__enter__.return_value = mock_client

        jobs = list(source.fetch())
        assert len(jobs) == 1
        assert jobs[0].company == "NX1 Capital"
        assert jobs[0].title == "AI Engineer"
        assert jobs[0].location == "On-site (NYC) Full-time"
        assert len(jobs[0].location) <= 255
        assert len(jobs[0].description) > 500
