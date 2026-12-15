"""Environment-based configuration shared by the API and the worker.

Every setting is read from an environment variable with the ``CS_`` prefix
(for example ``CS_LOG_LEVEL``). Nothing here should hold secrets by default.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "test", "production"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Runtime settings. Defaults are safe for local, single-user use."""

    model_config = SettingsConfigDict(
        env_prefix="CS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Environment = "development"
    log_level: LogLevel = "INFO"

    # Projects, media, database and runtime files. Keep it outside iCloud Drive.
    workspace_dir: Path = Field(default_factory=lambda: Path.home() / "CreatorStudio" / "workspace")

    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)

    worker_heartbeat_interval_seconds: float = Field(default=10.0, gt=0)
    worker_heartbeat_max_age_seconds: float = Field(default=30.0, gt=0)

    # SQLAlchemy URL. Empty means SQLite at <workspace_dir>/db/creatorstudio.sqlite3.
    database_url: str = ""

    # Job queue (see docs/adr/0004-job-queue.md).
    job_poll_interval_seconds: float = Field(default=1.0, gt=0)
    job_heartbeat_interval_seconds: float = Field(default=5.0, gt=0)
    job_stale_after_seconds: float = Field(default=60.0, gt=0)
    job_max_attempts: int = Field(default=3, ge=1, le=20)
    job_retry_base_seconds: float = Field(default=10.0, ge=0)

    # Media tools, resolved on PATH unless set to an absolute path.
    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"

    # Providers (see docs/adr/0006-providers.md). Calls that leave this machine are
    # off until this is true. Local text servers on 127.0.0.1 are always allowed.
    allow_external_providers: bool = False

    # YouTube Data API v3: public metadata only. The key stays in .env.
    youtube_api_key: SecretStr | None = None
    youtube_daily_quota: int = Field(default=10_000, ge=1)
    research_cache_hours: float = Field(default=24.0, ge=0)

    # Text generation through any OpenAI-compatible server (llama-server, Ollama, hosted).
    text_base_url: str = "http://127.0.0.1:8088/v1"
    text_model: str = "local"
    text_api_key: SecretStr | None = None
    text_timeout_seconds: float = Field(default=300.0, gt=0)
    text_max_retries: int = Field(default=2, ge=0, le=5)

    @field_validator("youtube_api_key", "text_api_key", mode="before")
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{self.workspace_dir / 'db' / 'creatorstudio.sqlite3'}"


@lru_cache
def get_settings() -> Settings:
    """Return process-wide settings, loaded once from the environment."""
    return Settings()
