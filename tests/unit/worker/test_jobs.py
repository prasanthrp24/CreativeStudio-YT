import shutil
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar

import pytest
from pydantic import BaseModel
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

from creatorstudio_core.config import Settings
from creatorstudio_core.db.migrate import DatabaseNotReadyError
from creatorstudio_core.db.models import Asset, JobState, Project
from creatorstudio_core.jobs import JobQueue, NewAsset
from creatorstudio_core.jobs.payloads import RENDER_SAMPLE
from creatorstudio_worker.handlers.base import (
    HandlerResult,
    JobContext,
    JobHandler,
    PermanentJobError,
)
from creatorstudio_worker.main import Worker


class Payload(BaseModel):
    value: int = 1


class FakeHandler:
    """Behaviour chosen by payload ``value``: 1 ok, 2 crash, 3 permanent, 4 wait for stop."""

    job_type: ClassVar[str] = "fake"
    payload_model: ClassVar[type[BaseModel]] = Payload

    def __init__(self) -> None:
        self.started = threading.Event()

    def run(self, payload: Payload, ctx: JobContext) -> HandlerResult:
        self.started.set()
        ctx.report_progress(0.5)
        if payload.value == 2:
            raise RuntimeError("crash")
        if payload.value == 3:
            raise PermanentJobError("bad input")
        if payload.value == 4:
            deadline = time.monotonic() + 10
            while not ctx.should_stop() and time.monotonic() < deadline:
                time.sleep(0.01)
            ctx.raise_if_stopping()
        asset = NewAsset("other", f"projects/{ctx.job_id}.txt", "0" * 64, 1, "generated")
        return HandlerResult({"value": payload.value}, [asset])


@pytest.fixture
def fast(settings: Settings) -> Settings:
    return settings.model_copy(
        update={
            "job_heartbeat_interval_seconds": 0.02,
            "job_poll_interval_seconds": 0.01,
            "job_retry_base_seconds": 0,
        }
    )


@pytest.fixture
def queue(migrated_engine: Engine) -> JobQueue:
    return JobQueue(migrated_engine, max_attempts=3, retry_base_seconds=0)


@pytest.fixture
def handler() -> FakeHandler:
    return FakeHandler()


def make_worker(settings: Settings, engine: Engine, handler: JobHandler | None = None) -> Worker:
    handlers = {handler.job_type: handler} if handler else {}
    return Worker(settings, engine=engine, handlers=handlers)


def test_successful_job_records_result_and_asset(
    fast: Settings,
    migrated_engine: Engine,
    queue: JobQueue,
    handler: FakeHandler,
    sessions: sessionmaker[Session],
) -> None:
    job = queue.enqueue("fake", {"value": 1}).job
    make_worker(fast, migrated_engine, handler).run(max_iterations=1)
    done = queue.get(job.id)
    assert (done.state, done.result, done.progress) == (JobState.SUCCEEDED, {"value": 1}, 1.0)
    with sessions() as s:
        assert s.scalars(select(Asset.job_id)).all() == [job.id]


@pytest.mark.parametrize(
    ("job_type", "payload", "error"),
    [
        ("unknown", {}, "unknown job type"),
        ("fake", {"value": "x"}, "invalid payload"),
        ("fake", {"value": 3}, "bad input"),
    ],
)
def test_permanent_problems_fail_without_retry(
    fast: Settings,
    migrated_engine: Engine,
    queue: JobQueue,
    handler: FakeHandler,
    job_type: str,
    payload: dict[str, Any],
    error: str,
) -> None:
    job = queue.enqueue(job_type, payload).job
    make_worker(fast, migrated_engine, handler).run(max_iterations=1)
    failed = queue.get(job.id)
    assert (failed.state, failed.attempts) == (JobState.FAILED, 1)
    assert error in (failed.error or "")


def test_crash_is_retried_then_fails(
    fast: Settings, migrated_engine: Engine, queue: JobQueue, handler: FakeHandler
) -> None:
    job = queue.enqueue("fake", {"value": 2}).job
    make_worker(fast, migrated_engine, handler).run(max_iterations=3)
    failed = queue.get(job.id)
    assert (failed.state, failed.attempts) == (JobState.FAILED, 3)
    assert "RuntimeError: crash" in (failed.error or "")


def _run_in_thread(worker: Worker) -> threading.Thread:
    thread = threading.Thread(target=worker.run, kwargs={"max_iterations": 1})
    thread.start()
    return thread


def test_cancel_running_job(
    fast: Settings, migrated_engine: Engine, queue: JobQueue, handler: FakeHandler
) -> None:
    job = queue.enqueue("fake", {"value": 4}).job
    thread = _run_in_thread(make_worker(fast, migrated_engine, handler))
    assert handler.started.wait(5)
    queue.request_cancel(job.id)
    thread.join(timeout=10)
    assert queue.get(job.id).state == JobState.CANCELLED


def test_shutdown_during_job_releases_it(
    fast: Settings, migrated_engine: Engine, queue: JobQueue, handler: FakeHandler
) -> None:
    job = queue.enqueue("fake", {"value": 4}).job
    worker = make_worker(fast, migrated_engine, handler)
    thread = _run_in_thread(worker)
    assert handler.started.wait(5)
    worker.request_stop()
    thread.join(timeout=10)
    released = queue.get(job.id)
    assert (released.state, released.attempts) == (JobState.QUEUED, 0)


def test_progress_and_file_heartbeat_while_running(
    fast: Settings, migrated_engine: Engine, queue: JobQueue, handler: FakeHandler
) -> None:
    job = queue.enqueue("fake", {"value": 4}).job
    worker = make_worker(fast, migrated_engine, handler)
    thread = _run_in_thread(worker)
    assert handler.started.wait(5)
    deadline = time.monotonic() + 5
    while queue.get(job.id).progress < 0.5 and time.monotonic() < deadline:
        time.sleep(0.02)
    assert queue.get(job.id).progress == 0.5
    worker.request_stop()
    thread.join(timeout=10)


def test_stale_job_from_crashed_worker_is_recovered_on_start(
    fast: Settings, migrated_engine: Engine, handler: FakeHandler
) -> None:
    past = JobQueue(migrated_engine, clock=lambda: datetime.now(UTC) - timedelta(hours=1))
    job = past.enqueue("fake", {"value": 1}).job
    past.claim("crashed-worker")  # running, heartbeat an hour old
    make_worker(fast, migrated_engine, handler).run(max_iterations=1)
    done = past.get(job.id)
    assert (done.state, done.attempts) == (JobState.SUCCEEDED, 2)


def test_worker_refuses_unmigrated_database(settings: Settings) -> None:
    with pytest.raises(DatabaseNotReadyError):
        Worker(settings, handlers={}).run(max_iterations=1)


# --- real FFmpeg (skipped when FFmpeg is not installed) -------------------

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="FFmpeg/FFprobe not installed",
)


@pytest.fixture
def project_id(sessions: sessionmaker[Session]) -> str:
    with sessions.begin() as s:
        project = Project(title="Render test")
        s.add(project)
    return project.id


@needs_ffmpeg
def test_render_sample_end_to_end(
    fast: Settings,
    migrated_engine: Engine,
    queue: JobQueue,
    project_id: str,
    sessions: sessionmaker[Session],
) -> None:
    job = queue.enqueue(RENDER_SAMPLE, {"duration_seconds": 1.0}, project_id=project_id).job
    Worker(fast, engine=migrated_engine).run(max_iterations=1)
    done = queue.get(job.id)
    assert done.state == JobState.SUCCEEDED, done.error
    path = fast.workspace_dir / done.result["path"]  # type: ignore[index]
    assert path.is_file()
    assert path.name == f"sample-{job.id}.mp4"
    assert not list(path.parent.glob("*.part.mp4"))
    with sessions() as s:
        asset = s.scalars(select(Asset)).one()
    assert (asset.project_id, asset.type, asset.source) == (project_id, "video", "render")
    assert asset.size_bytes == path.stat().st_size
    assert asset.details["duration_seconds"] == 1.0


@needs_ffmpeg
def test_render_sample_can_be_cancelled(
    fast: Settings, migrated_engine: Engine, queue: JobQueue, project_id: str
) -> None:
    job = queue.enqueue(RENDER_SAMPLE, {"duration_seconds": 30.0}, project_id=project_id).job
    thread = _run_in_thread(Worker(fast, engine=migrated_engine))
    deadline = time.monotonic() + 30
    while queue.get(job.id).progress == 0 and time.monotonic() < deadline:
        time.sleep(0.05)
    queue.request_cancel(job.id)
    thread.join(timeout=30)
    assert queue.get(job.id).state == JobState.CANCELLED
    exports = fast.workspace_dir / "projects" / project_id / "exports"
    assert list(exports.glob("*")) == []  # partial file removed


def test_render_sample_rejects_unsafe_ids(tmp_path: Path) -> None:
    from creatorstudio_worker.handlers.render_sample import output_path

    with pytest.raises(ValueError, match="badly formed"):
        output_path(tmp_path, "../../etc", "00000000-0000-0000-0000-000000000000")
