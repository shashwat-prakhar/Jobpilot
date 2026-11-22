"""Unit tests for structured LLM extraction with retry and fallback."""

from unittest.mock import MagicMock

import pytest

from jobpilot.ingestion.extract import extract_with_llm
from jobpilot.schemas.job import RawJob


def test_extract_with_llm_valid_json() -> None:
    raw = RawJob(
        source="remoteok",
        source_id="101",
        url="https://remoteok.com/l/101",
        title="Senior Python Architect",
        company="Acme Cloud",
        location="Remote",
        description="Design distributed microservices with Python, Kafka, and Kubernetes.",
    )

    mock_client = MagicMock()
    mock_block = MagicMock()
    mock_block.text = """{
        "title": "Senior Python Architect",
        "company": "Acme Cloud",
        "seniority": "senior",
        "skills": ["python", "kafka", "kubernetes"],
        "must_haves": ["7+ years experience"],
        "nice_to_haves": ["AWS"],
        "salary_min": 150000,
        "salary_max": 200000,
        "salary_currency": "USD",
        "is_remote": true,
        "country": "Global"
    }"""
    mock_response = MagicMock()
    mock_response.content = [mock_block]
    mock_response.usage.input_tokens = 120
    mock_response.usage.output_tokens = 80
    mock_client.messages.create.return_value = mock_response

    extraction, tokens = extract_with_llm(raw, client=mock_client)
    assert extraction.title == "Senior Python Architect"
    assert extraction.seniority == "senior"
    assert "kafka" in extraction.skills
    assert extraction.salary_min == 150000
    assert tokens == 200
    assert mock_client.messages.create.call_count == 1


def test_extract_with_llm_invalid_json_retries_once_and_succeeds(
    capsys: pytest.CaptureFixture,
) -> None:
    """Invalid JSON on first attempt is retried once; succeeding on attempt 2."""
    raw = RawJob(
        source="remoteok",
        source_id="102",
        url="https://remoteok.com/l/102",
        title="Mid Backend Developer",
        company="PySoft",
        location="Remote",
        description="Write FastAPI services.",
    )

    mock_client = MagicMock()

    # Attempt 1 returns broken non-JSON; Attempt 2 returns valid JSON
    bad_block = MagicMock()
    bad_block.text = "This is not JSON: {invalid json content"

    good_block = MagicMock()
    good_block.text = """{
        "title": "Mid Backend Developer",
        "company": "PySoft",
        "seniority": "mid",
        "skills": ["python", "fastapi"],
        "must_haves": ["FastAPI experience"],
        "nice_to_haves": [],
        "salary_min": null,
        "salary_max": null,
        "salary_currency": null,
        "is_remote": true,
        "country": "Global"
    }"""

    resp1 = MagicMock()
    resp1.content = [bad_block]
    resp1.usage.input_tokens = 50
    resp1.usage.output_tokens = 10

    resp2 = MagicMock()
    resp2.content = [good_block]
    resp2.usage.input_tokens = 50
    resp2.usage.output_tokens = 40

    mock_client.messages.create.side_effect = [resp1, resp2]

    extraction, tokens = extract_with_llm(raw, client=mock_client)
    assert mock_client.messages.create.call_count == 2
    assert extraction.seniority == "mid"
    assert "fastapi" in extraction.skills
    assert tokens == 150

    out = capsys.readouterr().out
    assert "llm_extraction_failed_retrying_once" in out


def test_extract_with_llm_invalid_json_exhausted_falls_back_to_unknown(
    capsys: pytest.CaptureFixture,
) -> None:
    """If both attempts return invalid JSON, log a warning and fall back to seniority='unknown'."""
    raw = RawJob(
        source="remoteok",
        source_id="103",
        url="https://remoteok.com/l/103",
        title="Senior Python Architect",  # Notice title says Senior
        company="Acme Cloud",
        location="Remote",
        description="Write Python code.",
    )

    mock_client = MagicMock()
    bad_block = MagicMock()
    bad_block.text = "Broken response that cannot be parsed"
    bad_resp = MagicMock()
    bad_resp.content = [bad_block]
    bad_resp.usage.input_tokens = 40
    bad_resp.usage.output_tokens = 5

    # Both attempts fail
    mock_client.messages.create.side_effect = [bad_resp, bad_resp]

    extraction, tokens = extract_with_llm(raw, client=mock_client)
    assert mock_client.messages.create.call_count == 2
    # Fallback must enforce seniority='unknown'
    assert extraction.seniority == "unknown"

    out = capsys.readouterr().out
    assert "llm_extraction_failed_falling_back_to_unknown" in out
