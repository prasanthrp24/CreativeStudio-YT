import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from creatorstudio_worker import children


@pytest.fixture
def sleeper() -> Iterator[subprocess.Popen[bytes]]:
    proc = subprocess.Popen(["/bin/sleep", "30"], start_new_session=True)
    yield proc
    proc.kill()
    proc.wait()


def test_orphan_from_crashed_worker_is_stopped(
    tmp_path: Path, sleeper: subprocess.Popen[bytes]
) -> None:
    children.register(tmp_path, sleeper.pid, "/bin/sleep", "job-1")
    assert children.reap_orphans(tmp_path) == [sleeper.pid]
    assert sleeper.wait(timeout=5) != 0  # killed
    assert list(children.children_dir(tmp_path).iterdir()) == []


def test_reused_pid_running_another_program_is_left_alone(
    tmp_path: Path, sleeper: subprocess.Popen[bytes]
) -> None:
    children.register(tmp_path, sleeper.pid, "ffmpeg", "job-1")  # PID now runs "sleep"
    assert children.reap_orphans(tmp_path) == []
    assert sleeper.poll() is None  # still running
    assert list(children.children_dir(tmp_path).iterdir()) == []


def test_finished_and_corrupt_records_are_cleaned_up(tmp_path: Path) -> None:
    done = subprocess.Popen(["/usr/bin/true"])
    done.wait()
    children.register(tmp_path, done.pid, "true", "job-1")
    (children.children_dir(tmp_path) / "bad.json").write_text("not json")
    assert children.reap_orphans(tmp_path) == []
    assert list(children.children_dir(tmp_path).iterdir()) == []


def test_unregister(tmp_path: Path) -> None:
    record = children.register(tmp_path, 123, "ffmpeg", "job-1")
    assert record.exists()
    children.unregister(record)
    assert not record.exists()
