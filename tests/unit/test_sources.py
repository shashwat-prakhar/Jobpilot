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
            if params and "story,author_whoishiring" in str(params.get("tags")):
                resp.json.return_value = hn_algolia_fixture["thread_search"]
            else:
                resp.json.return_value = hn_algolia_fixture["comments"]
            resp.raise_for_status.return_value = None
            return resp

        mock_client.get.side_effect = mock_get
        mock_client_cls.return_value.__enter__.return_value = mock_client

        jobs = list(source.fetch())

        # Top-level comments only (parent_id == story_id)
        assert len(jobs) == 8
        assert jobs[0].source == "hn_hiring"
        assert jobs[0].source_id == "12958151"


def test_hn_hiring_source_limit_honored(hn_algolia_fixture: dict) -> None:
    source = HNHiringSource()

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()

        def mock_get(url, params=None):
            resp = MagicMock()
            if params and "story,author_whoishiring" in str(params.get("tags")):
                resp.json.return_value = hn_algolia_fixture["thread_search"]
            else:
                resp.json.return_value = hn_algolia_fixture["comments"]
            resp.raise_for_status.return_value = None
            return resp

        mock_client.get.side_effect = mock_get
        mock_client_cls.return_value.__enter__.return_value = mock_client

        jobs = list(source.fetch(limit=1))
        assert len(jobs) == 1
        assert jobs[0].source_id == "12958151"
