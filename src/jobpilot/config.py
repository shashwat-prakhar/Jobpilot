"""JobPilot configuration settings using pydantic-settings."""

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment and .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    env: Literal["development", "testing", "production", "prod"] = Field(
        default="development",
        validation_alias=AliasChoices("ENV", "ENVIRONMENT", "env", "environment"),
    )
    log_level: str = "INFO"

    # Database: PostgreSQL 16 + pgvector is required; no SQLite runtime fallback
    database_url: str = Field(
        ...,
        validation_alias=AliasChoices("DATABASE_URL", "database_url"),
        description="SQLAlchemy PostgreSQL database connection string",
    )
    test_database_url: str = Field(
        default="postgresql+psycopg://jobpilot:jobpilot@localhost:5432/jobpilot_test",
        validation_alias=AliasChoices("TEST_DATABASE_URL", "test_database_url"),
        description="Database connection string for automated tests",
    )

    # Embeddings
    embedder_mode: Literal["real", "mock"] = Field(
        default="real",
        validation_alias=AliasChoices("EMBEDDER_MODE", "embedder_mode"),
        description="Embedding model mode: 'real' (BAAI/bge-small-en-v1.5) or 'mock' (tests only)",
    )
    embedding_model_name: str = "BAAI/bge-small-en-v1.5"
    embedding_dim: int = 384

    # Reranker
    reranker_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # LLM (Anthropic)
    anthropic_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("ANTHROPIC_API_KEY", "anthropic_api_key"),
        description="Anthropic API key",
    )
    anthropic_model: str = Field(
        default="claude-3-5-sonnet-20241022",
        validation_alias=AliasChoices(
            "ANTHROPIC_MODEL", "LLM_MODEL", "anthropic_model", "llm_model"
        ),
    )
    llm_cheap_model: str = "claude-3-5-haiku-20241022"

    # Ingestion
    ingestion_expiry_days: int = 30
    remoteok_api_url: str = "https://remoteok.com/api"
    hn_algolia_api_url: str = "https://hn.algolia.com/api/v1"

    # Personalization Weights
    personalization_weight_skills: float = 0.15
    personalization_weight_title: float = 0.10
    personalization_weight_feedback: float = 0.10

    @property
    def environment(self) -> str:
        """Normalized environment name."""
        return "production" if self.env in ("production", "prod") else self.env

    @property
    def is_production(self) -> bool:
        """Check if running in production."""
        return self.env in ("production", "prod")

    @model_validator(mode="after")
    def validate_database_url(self) -> "Settings":
        """Enforce PostgreSQL runtime engine."""
        url = self.database_url.lower()
        if not (url.startswith("postgresql://") or url.startswith("postgresql+")):
            raise ValueError(
                f"Postgres 16 + pgvector is the only supported database runtime. "
                f"SQLite is not allowed as a runtime engine. Invalid DATABASE_URL: {self.database_url}"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
