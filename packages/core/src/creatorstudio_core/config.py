"""Environment-based configuration shared by the API and the worker.

Every setting is read from an environment variable with the ``CS_`` prefix
(for example ``CS_LOG_LEVEL``). Nothing here should hold secrets by default.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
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

    # Path *inside* the container (or process) where the persistent workspace
    # is mounted. The host location is configured separately in Compose.
    workspace_dir: Path = Path("/workspace")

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

    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{self.workspace_dir / 'db' / 'creatorstudio.sqlite3'}"


@lru_cache
def get_settings() -> Settings:
    """Return process-wide settings, loaded once from the environment."""
    return Settings()
