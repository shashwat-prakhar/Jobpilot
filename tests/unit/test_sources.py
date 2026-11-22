"""Unit tests for RemoteOK and Hacker News hiring job sources."""

from unittest.mock import MagicMock, patch

from jobpilot.ingestion.sources.hn_hiring import HNHiringSource
from jobpilot.ingestion.sources.remoteok import RemoteOKSource


def test_remoteok_source_fetch_success() -> None:
    mock_payload = [
        {"legal": "disclaimer"},  # Header row to skip
        {
            "id": "1001",
            "position": "Staff Backend Engineer",
            "company": "Cloud Corp",
            "location": "Worldwide",
            "description": "<p>Build cloud APIs in Go and Python</p>",
            "url": "https://remoteok.com/l/1001",
            "date": 1700000000,
            "tags": ["python", "golang", "aws"],
        },
        {
            "id": "1002",
            "position": "Frontend Lead",
            "company": "UI Labs",
            "location": "Remote",
            "description": "Lead our React and Next.js frontend teams",
            "url": "https://remoteok.com/l/1002",
            "date": "2024-01-01T12:00:00Z",
            "tags": ["react", "typescript"],
        },
    ]

    source = RemoteOKSource()
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.json.return_value = mock_payload
        mock_response.raise_for_status.return_value = None
        mock_client.get.return_value = mock_response
        mock_client_cls.return_value.__enter__.return_value = mock_client

        jobs = list(source.fetch())
        assert len(jobs) == 2
        assert jobs[0].source == "remoteok"
        assert jobs[0].source_id == "1001"
        assert jobs[0].title == "Staff Backend Engineer"
        assert jobs[0].company == "Cloud Corp"
        assert jobs[0].raw_payload["tags"] == ["python", "golang", "aws"]

        assert jobs[1].source_id == "1002"
        assert jobs[1].title == "Frontend Lead"


def test_remoteok_source_fetch_empty_or_error() -> None:
    source = RemoteOKSource()
    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.get.side_effect = Exception("Connection timed out")
        mock_client_cls.return_value.__enter__.return_value = mock_client

        jobs = list(source.fetch())
        assert jobs == []


def test_hn_hiring_source_fetch_success() -> None:
    source = HNHiringSource()

    mock_search_thread_resp = {
        "hits": [
            {
                "objectID": "39999999",
                "title": "Ask HN: Who is hiring? (November 2026)",
            }
        ]
    }

    mock_comments_resp = {
        "nbPages": 1,
        "hits": [
            {
                "objectID": "40000001",
                "parent_id": 39999999,
                "author": "techfounder",
                "created_at_i": 1700000500,
                "comment_text": (
                    "<p>Acme Corp | Senior Distributed Systems Engineer | Remote (US/EU) | Full-time</p>"
                    "<p>We are building an agentic platform using Python, Rust, and PostgreSQL.</p>"
                ),
            },
            {
                "objectID": "40000002",
                "parent_id": 40000001,  # Sub-comment, not top level
                "author": "inquirer",
                "comment_text": "<p>Do you sponsor visas?</p>",
            },
        ],
    }

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()

        def mock_get(url, params=None):
            resp = MagicMock()
            if "query=Ask" in str(params) or (
                params and "story,author_whoishiring" in str(params.get("tags"))
            ):
                resp.json.return_value = mock_search_thread_resp
            else:
                resp.json.return_value = mock_comments_resp
            resp.raise_for_status.return_value = None
            return resp

        mock_client.get.side_effect = mock_get
        mock_client_cls.return_value.__enter__.return_value = mock_client

        jobs = list(source.fetch())
        assert len(jobs) == 1
        job = jobs[0]
        assert job.source == "hn_hiring"
        assert job.source_id == "40000001"
        assert "Acme Corp" in job.company
        assert "Senior Distributed Systems Engineer" in job.title
        assert "Remote" in job.location
