"""SQLAlchemy 2.0 database models for JobPilot."""

import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import JSON, TypeDecorator

# ---------------------------------------------------------------------------
# Test-only shims: TypeDecorators and DDL compilers providing SQLite
# compatibility for fast in-memory unit tests of non-vector logic.
# Postgres 16 + pgvector is the ONLY supported runtime/production database.
# ---------------------------------------------------------------------------


@compiles(Computed, "sqlite")
def _compile_computed_sqlite(element: Computed, compiler: Any, **kw: Any) -> str:
    """Omit Postgres-specific GENERATED ALWAYS AS expressions in SQLite unit tests."""
    return ""


class CompatibleStringList(TypeDecorator[list[str]]):
    """Stores lists of strings as Postgres ARRAY or JSON on other dialects (test-only shim)."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(ARRAY(String))
        return dialect.type_descriptor(JSON)


class CompatibleTSVector(TypeDecorator[Any]):
    """Stores tsvector on Postgres or Text on other dialects (test-only shim)."""

    impl = Text
    cache_ok = True

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(TSVECTOR)
        return dialect.type_descriptor(Text)


class CompatibleJSON(TypeDecorator[Any]):
    """Stores JSONB on Postgres or JSON on other dialects (test-only shim)."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB)
        return dialect.type_descriptor(JSON)


class Base(DeclarativeBase):
    """Base declarative class."""

    pass


class Job(Base):
    """Job posting table with full-text search and vector embedding support."""

    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    source_id: Mapped[str] = mapped_column(String(255), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    company: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[str] = mapped_column(String(255), default="")
    is_remote: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    seniority: Mapped[str] = mapped_column(String(50), default="unknown", nullable=False)
    skills: Mapped[list[str]] = mapped_column(CompatibleStringList, default=list, nullable=False)
    must_haves: Mapped[list[str]] = mapped_column(
        CompatibleStringList, default=list, nullable=False
    )
    nice_to_haves: Mapped[list[str]] = mapped_column(
        CompatibleStringList, default=list, nullable=False
    )
    salary_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    salary_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    salary_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    fts: Mapped[Any | None] = mapped_column(
        CompatibleTSVector,
        Computed(
            "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
            "setweight(to_tsvector('english', coalesce(description, '')), 'C')",
            persisted=True,
        ),
        nullable=True,
    )
    embedding: Mapped[list[float] | None] = mapped_column(Vector(384), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=func.now(), onupdate=func.now(), nullable=False
    )
    expired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("source", "source_id", name="uq_jobs_source_source_id"),
        Index("ix_jobs_status", "status"),
        Index("ix_jobs_is_remote", "is_remote"),
        Index("ix_jobs_seniority", "seniority"),
        Index("ix_jobs_fts", "fts", postgresql_using="gin"),
        Index(
            "ix_jobs_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )


class Profile(Base):
    """User profile table storing durable preferences and skills."""

    __tablename__ = "profiles"

    user_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    skills: Mapped[list[str]] = mapped_column(CompatibleStringList, default=list, nullable=False)
    years_experience: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    target_titles: Mapped[list[str]] = mapped_column(
        CompatibleStringList, default=list, nullable=False
    )
    locations: Mapped[list[str]] = mapped_column(CompatibleStringList, default=list, nullable=False)
    remote_pref: Mapped[str] = mapped_column(String(20), default="any", nullable=False)
    min_salary: Mapped[int | None] = mapped_column(Integer, nullable=True)
    industries_liked: Mapped[list[str]] = mapped_column(
        CompatibleStringList, default=list, nullable=False
    )
    industries_disliked: Mapped[list[str]] = mapped_column(
        CompatibleStringList, default=list, nullable=False
    )
    must_not_have: Mapped[list[str]] = mapped_column(
        CompatibleStringList, default=list, nullable=False
    )
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=func.now(), onupdate=func.now(), nullable=False
    )


class Conversation(Base):
    """Conversation session for the chat agent."""

    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    rolling_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )

    messages: Mapped[list["Message"]] = relationship(
        "Message", back_populates="conversation", cascade="all, delete-orphan"
    )


class Message(Base):
    """Individual message within a conversation."""

    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tool_calls: Mapped[Any | None] = mapped_column(CompatibleJSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )

    conversation: Mapped["Conversation"] = relationship("Conversation", back_populates="messages")


class Feedback(Base):
    """Explicit feedback signal on a job posting."""

    __tablename__ = "feedback"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"), nullable=False, index=True)
    signal: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # like, dislike, applied, hidden
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )


class LLMUsage(Base):
    """Usage log tracking latency, tokens, and cost per LLM invocation."""

    __tablename__ = "llm_usage"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    request_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(50), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )


class IngestionRun(Base):
    """Audit log for ingestion runs."""

    __tablename__ = "ingestion_runs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    jobs_new: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    jobs_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    jobs_unchanged: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    jobs_expired: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    jobs_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="running", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
