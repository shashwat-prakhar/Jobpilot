"""Global pytest fixtures and test environment setup.

Ensures unit tests run in isolation without depending on a local .env file.
"""

import os

import pytest

# Ensure required environment variables exist for unit tests
os.environ["DATABASE_URL"] = "postgresql+psycopg://jobpilot:jobpilot@localhost:5432/jobpilot_test"
os.environ["ENV"] = "testing"
os.environ["EMBEDDER_MODE"] = "mock"

from jobpilot.config import get_settings  # noqa: E402

# Clear lru_cache to pick up test environment variables
get_settings.cache_clear()


@pytest.fixture(autouse=True)
def reset_settings_env():
    """Ensure settings cache is refreshed for tests."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
