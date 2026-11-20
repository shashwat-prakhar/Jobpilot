"""Abstract base class for job ingestion sources."""

from abc import ABC, abstractmethod
from collections.abc import Iterable

from jobpilot.schemas.job import RawJob


class Source(ABC):
    """Abstract interface for external job sources."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique identifier name for this source."""
        pass

    @abstractmethod
    def fetch(self, limit: int | None = None) -> Iterable[RawJob]:
        """Fetch raw job postings from the upstream source."""
        pass
