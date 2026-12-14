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


@lru_cache
def get_settings() -> Settings:
    """Return process-wide settings, loaded once from the environment."""
    return Settings()
