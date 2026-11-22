"""Pydantic schemas for Job data structures."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

SeniorityLevel = Literal["intern", "junior", "mid", "senior", "staff", "lead", "unknown"]
JobStatus = Literal["active", "expired"]


class RawJob(BaseModel):
    """Raw job posting straight from ingestion source."""

    source: str
    source_id: str
    url: str
    title: str
    company: str
    location: str = ""
    description: str
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str | None = None
    posted_at: datetime | None = None
    raw_payload: dict[str, object] = Field(default_factory=dict)

    @field_validator("salary_min", "salary_max", mode="before")
    @classmethod
    def sanitize_salary_zero_to_none(cls, v: object) -> int | None:
        if v is None:
            return None
        if isinstance(v, (int, float)):
            return int(v) if v > 0 else None
        return None


class JobExtraction(BaseModel):
    """Structured extraction parsed from raw job posting."""

    title: str
    company: str
    seniority: SeniorityLevel = "unknown"
    skills: list[str] = Field(default_factory=list)
    must_haves: list[str] = Field(default_factory=list)
    nice_to_haves: list[str] = Field(default_factory=list)
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str | None = None
    is_remote: bool = False
    country: str | None = None

    @field_validator("salary_min", "salary_max", mode="before")
    @classmethod
    def sanitize_salary_zero_to_none(cls, v: object) -> int | None:
        if v is None:
            return None
        if isinstance(v, (int, float)):
            return int(v) if v > 0 else None
        return None


class JobBase(BaseModel):
    """Common job attributes."""

    source: str
    source_id: str
    url: str
    title: str
    company: str
    location: str = ""
    is_remote: bool = False
    country: str | None = None
    seniority: SeniorityLevel = "unknown"
    skills: list[str] = Field(default_factory=list)
    must_haves: list[str] = Field(default_factory=list)
    nice_to_haves: list[str] = Field(default_factory=list)
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str | None = None
    description: str
    status: JobStatus = "active"
    posted_at: datetime

    @field_validator("salary_min", "salary_max", mode="before")
    @classmethod
    def sanitize_salary_zero_to_none(cls, v: object) -> int | None:
        if v is None:
            return None
        if isinstance(v, (int, float)):
            return int(v) if v > 0 else None
        return None


class JobCreate(JobBase):
    """Schema for creating a job record."""

    content_hash: str
    embedding: list[float] | None = None


class JobRead(JobBase):
    """Schema for reading a job record."""

    id: UUID
    content_hash: str
    first_seen_at: datetime
    last_seen_at: datetime
    expired_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class RankedJob(JobRead):
    """Job enriched with search ranking and breakdown scores."""

    rank: int
    fit_score: float
    bm25_rank: int | None = None
    vec_rank: int | None = None
    rerank_score: float | None = None
    personal_delta: float | None = None
    reasons: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
