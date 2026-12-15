import json
import threading
from pathlib import Path

import pytest

from creatorstudio_core.config import Settings
from creatorstudio_worker import healthcheck
from creatorstudio_worker.heartbeat import heartbeat_age, heartbeat_path, write_heartbeat
from creatorstudio_worker.main import Worker


def test_write_and_read_heartbeat(tmp_path: Path) -> None:
    path = tmp_path / "hb.json"
    write_heartbeat(path, now=100.0)
    assert json.loads(path.read_text())["timestamp"] == 100.0
    assert heartbeat_age(path, now=104.5) == 4.5
    assert not path.with_suffix(".tmp").exists()


@pytest.mark.parametrize("content", [None, "not json", "{}", '{"timestamp": "x"}'])
def test_heartbeat_age_missing_or_corrupt(tmp_path: Path, content: str | None) -> None:
    path = tmp_path / "hb.json"
    if content is not None:
        path.write_text(content)
    assert heartbeat_age(path, now=1.0) is None


@pytest.mark.parametrize(
    ("age", "expected"),
    [(None, False), (0.0, True), (30.0, True), (30.1, False), (-1.0, False)],
)
def test_is_healthy(age: float | None, expected: bool) -> None:
    assert healthcheck.is_healthy(age, max_age=30.0) is expected


@pytest.mark.usefixtures("migrated_engine")
def test_run_writes_heartbeat_and_creates_workspace(settings: Settings) -> None:
    Worker(settings, clock=lambda: 42.0).run(max_iterations=3)
    path = heartbeat_path(settings.workspace_dir)
    assert json.loads(path.read_text())["timestamp"] == 42.0
    assert (settings.workspace_dir / "exports").is_dir()


@pytest.mark.usefixtures("migrated_engine")
def test_request_stop_ends_loop(settings: Settings) -> None:
    worker = Worker(settings)
    thread = threading.Thread(target=worker.run)
    thread.start()
    worker.request_stop()
    thread.join(timeout=2)
    assert not thread.is_alive()


@pytest.mark.usefixtures("migrated_engine")
def test_healthcheck_main(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CS_WORKSPACE_DIR", str(settings.workspace_dir))
    assert healthcheck.main() == 1  # no heartbeat yet
    Worker(settings).run(max_iterations=1)
    assert healthcheck.main() == 0
