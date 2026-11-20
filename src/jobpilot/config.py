"""JobPilot configuration settings using pydantic-settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment and .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    environment: Literal["development", "testing", "production"] = "development"
    log_level: str = "INFO"

    # Database
    database_url: str = Field(
        default="postgresql+psycopg://jobpilot:jobpilot@localhost:5432/jobpilot",
        description="SQLAlchemy database connection string",
    )
    test_database_url: str = Field(
        default="postgresql+psycopg://jobpilot:jobpilot@localhost:5432/jobpilot_test",
        description="Database connection string for automated tests",
    )

    # Embeddings
    embedding_model_name: str = "BAAI/bge-small-en-v1.5"
    embedding_dim: int = 384

    # Reranker
    reranker_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # LLM (Anthropic)
    anthropic_api_key: str = Field(default="", description="Anthropic API key")
    llm_model: str = "claude-3-5-sonnet-20241022"
    llm_cheap_model: str = "claude-3-5-haiku-20241022"

    # Ingestion
    ingestion_expiry_days: int = 30
    remoteok_api_url: str = "https://remoteok.com/api"
    hn_algolia_api_url: str = "https://hn.algolia.com/api/v1"

    # Personalization Weights
    personalization_weight_skills: float = 0.15
    personalization_weight_title: float = 0.10
    personalization_weight_feedback: float = 0.10


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
