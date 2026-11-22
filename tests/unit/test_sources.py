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
    - Valid salaries preserved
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

        # In remoteok_sample.json:
        # idx 0: legal header -> skipped
        # idx 1: malformed (id="", position="") -> skipped with warning
        # idx 2: 2001 (salary 0) -> valid job
        # idx 3: 2002 (salary 120k-160k) -> valid job
        # idx 4: 2003 (salary 140k-180k) -> valid job
        assert len(jobs) == 3

        # Check malformed job logged warning
        out = capsys.readouterr().out
        assert "remoteok_malformed_job_skipped" in out

        # Check salary 0 -> None on job 2001
        job_2001 = jobs[0]
        assert job_2001.source_id == "2001"
        assert job_2001.title == "Backend Python Developer"
        assert job_2001.salary_min is None
        assert job_2001.salary_max is None

        # Check valid salaries preserved on job 2002
        job_2002 = jobs[1]
        assert job_2002.source_id == "2002"
        assert job_2002.salary_min == 120000
        assert job_2002.salary_max == 160000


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

        jobs = list(source.fetch(limit=1))
        assert len(jobs) == 1
        assert jobs[0].source_id == "2001"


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

        # In hn_algolia_sample.json:
        # comment 40000001: top-level -> valid job
        # comment 40000002: sub-comment -> skipped
        # comment 40000003: top-level -> valid job
        assert len(jobs) == 2
        assert jobs[0].source_id == "40000001"
        assert "Acme Corp" in jobs[0].company
        assert jobs[1].source_id == "40000003"
        assert "BioTech Labs" in jobs[1].company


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
        assert jobs[0].source_id == "40000001"
