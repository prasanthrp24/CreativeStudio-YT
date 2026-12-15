from pathlib import Path

import pytest
from pydantic import ValidationError

from creatorstudio_core.config import Settings, get_settings


def test_defaults() -> None:
    settings = Settings()
    assert settings.environment == "development"
    assert settings.log_level == "INFO"
    assert settings.workspace_dir == Path.home() / "CreatorStudio" / "workspace"
    assert settings.api_port == 8000


def test_reads_prefixed_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CS_ENVIRONMENT", "production")
    monkeypatch.setenv("CS_LOG_LEVEL", "WARNING")
    monkeypatch.setenv("CS_WORKSPACE_DIR", "/data/ws")
    monkeypatch.setenv("CS_API_PORT", "9000")
    settings = Settings()
    assert settings.environment == "production"
    assert settings.log_level == "WARNING"
    assert settings.workspace_dir == Path("/data/ws")
    assert settings.api_port == 9000


def test_ignores_unrelated_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CS_WEB_PORT", "3100")  # used by scripts/dev.sh, not by Python
    assert Settings().workspace_dir == Path.home() / "CreatorStudio" / "workspace"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("CS_ENVIRONMENT", "staging"),
        ("CS_LOG_LEVEL", "LOUD"),
        ("CS_API_PORT", "70000"),
        ("CS_WORKER_HEARTBEAT_INTERVAL_SECONDS", "0"),
    ],
)
def test_rejects_invalid_values(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        Settings()


def test_get_settings_is_cached() -> None:
    assert get_settings() is get_settings()
