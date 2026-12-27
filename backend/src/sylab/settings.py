"""Configuration from environment variables and the git-ignored ``.env`` at the repo root."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_ignore_empty=True,
        extra="ignore",
        populate_by_name=True,
    )

    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    # A plain API_KEY counts as OpenAI's. The first name wins if both are set.
    openai_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("OPENAI_API_KEY", "API_KEY")
    )
    anthropic_api_key: SecretStr | None = None
    openai_compat_base_url: str | None = None
    openai_compat_api_key: SecretStr | None = None
    ollama_base_url: str = "http://localhost:11434"

    # Google shows these only in the AI Studio dashboard; unset means a cautious guess.
    gemini_rpm: int | None = Field(default=None, ge=1)
    gemini_rpd: int | None = Field(default=None, ge=1)

    # A relative SQLite path is resolved against the repo root (see ``sylab.db.engine``).
    database_url: str = "sqlite:///data/echo.db"
    # Most attempts one experiment may ever send, retries included. 0 allows only the mock.
    max_calls_per_experiment: int = Field(default=0, ge=0)

    # The API. In demo mode anyone may read and nobody may do anything else.
    demo_mode: bool = False
    cors_allowed_origins: str = "http://localhost:5173"  # comma-separated
    api_requests_per_minute: int = Field(default=300, ge=1)  # per address
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    embedder: str = "ollama/embeddinggemma"

    @property
    def allowed_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_allowed_origins.split(",") if o.strip()]
