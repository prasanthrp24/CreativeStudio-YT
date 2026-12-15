import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from creatorstudio_core.config import Settings, get_settings
from creatorstudio_core.db import migrate
from creatorstudio_core.db.engine import engine_from_settings, make_session_factory


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests independent of the developer's shell and .env file."""
    for key in list(os.environ):
        if key.startswith("CS_"):
            monkeypatch.delenv(key)
    monkeypatch.chdir(Path(__file__).parent)  # no .env here
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unit tests never reach a real server; use httpx.MockTransport instead."""

    def refuse(self: httpx.HTTPTransport, request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"real network call attempted: {request.method} {request.url.host}")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        log_level="DEBUG",
        workspace_dir=tmp_path / "workspace",
        worker_heartbeat_interval_seconds=0.01,
        worker_heartbeat_max_age_seconds=5,
    )


@pytest.fixture
def migrated_engine(settings: Settings) -> Iterator[Engine]:
    """A fresh SQLite database in the test workspace, migrated to head."""
    engine = engine_from_settings(settings)
    migrate.upgrade(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def sessions(migrated_engine: Engine) -> sessionmaker[Session]:
    return make_session_factory(migrated_engine)


class FakeClock:
    """Controllable UTC clock for queue tests."""

    def __init__(self) -> None:
        self.now = datetime(2026, 1, 1, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()
