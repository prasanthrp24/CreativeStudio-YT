import os
from pathlib import Path

import pytest

from creatorstudio_core.config import Settings, get_settings


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests independent of the developer's shell and .env file."""
    for key in list(os.environ):
        if key.startswith("CS_"):
            monkeypatch.delenv(key)
    monkeypatch.chdir(Path(__file__).parent)  # no .env here
    get_settings.cache_clear()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        log_level="DEBUG",
        workspace_dir=tmp_path / "workspace",
        worker_heartbeat_interval_seconds=0.01,
        worker_heartbeat_max_age_seconds=5,
    )
