import threading
from datetime import timedelta

import pytest
from conftest import FakeClock
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

from creatorstudio_core.db.models import Asset, JobState, Project
from creatorstudio_core.jobs import JobFinishedError, JobNotFoundError, JobQueue, NewAsset
from creatorstudio_core.jobs.queue import input_hash, retry_delay

W = "worker-1"


@pytest.fixture
def queue(migrated_engine: Engine, clock: FakeClock) -> JobQueue:
    return JobQueue(migrated_engine, max_attempts=3, retry_base_seconds=10, clock=clock)


@pytest.fixture
def project_id(sessions: sessionmaker[Session]) -> str:
    with sessions.begin() as s:
        project = Project(title="Demo")
        s.add(project)
    return project.id


def test_enqueue_and_get(queue: JobQueue, project_id: str) -> None:
    result = queue.enqueue("render.sample", {"seconds": 5}, project_id=project_id)
    assert result.created
    job = queue.get(result.job.id)
    assert job.state == JobState.QUEUED
    assert (job.attempts, job.max_attempts, job.progress) == (0, 3, 0.0)
    assert job.input_hash == input_hash("render.sample", project_id, {"seconds": 5})


def test_get_missing_raises(queue: JobQueue) -> None:
    with pytest.raises(JobNotFoundError):
        queue.get("nope")


def test_identical_active_request_returns_existing_job(queue: JobQueue) -> None:
    first = queue.enqueue("t", {"a": 1, "b": 2})
    second = queue.enqueue("t", {"b": 2, "a": 1})  # same payload, other key order
    assert not second.created
    assert second.job.id == first.job.id
    assert queue.enqueue("t", {"a": 2}).created  # different input -> new job


def test_identical_request_after_finish_creates_new_job(queue: JobQueue) -> None:
    first = queue.enqueue("t", {})
    queue.claim(W)
    queue.complete(first.job.id, W, {})
    assert queue.enqueue("t", {}).created


def test_claim_order_and_empty_queue(queue: JobQueue, clock: FakeClock) -> None:
    assert queue.claim(W) is None
    a = queue.enqueue("t", {"n": 1}).job
    clock.advance(1)
    b = queue.enqueue("t", {"n": 2}).job
    claimed = queue.claim(W)
    assert claimed is not None
    assert claimed.id == a.id
    assert claimed.state == JobState.RUNNING
    assert (claimed.attempts, claimed.worker_id) == (1, W)
    claimed_b = queue.claim(W)
    assert claimed_b is not None
    assert claimed_b.id == b.id
    assert queue.claim(W) is None


def test_concurrent_claims_never_share_a_job(queue: JobQueue) -> None:
    ids = {queue.enqueue("t", {"n": n}).job.id for n in range(20)}
    claimed: list[str] = []
    lock = threading.Lock()

    def worker(name: str) -> None:
        while (job := queue.claim(name)) is not None:
            with lock:
                claimed.append(job.id)

    threads = [threading.Thread(target=worker, args=(f"w{i}",)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert sorted(claimed) == sorted(ids)  # every job exactly once


def test_complete_records_result_and_assets(
    queue: JobQueue, project_id: str, sessions: sessionmaker[Session]
) -> None:
    job = queue.enqueue("t", {}, project_id=project_id).job
    queue.claim(W)
    asset = NewAsset("video", "projects/x/a.mp4", "ab" * 32, 123, "render", "own")
    assert queue.complete(job.id, W, {"ok": True}, [asset])
    done = queue.get(job.id)
    assert (done.state, done.progress, done.result) == (JobState.SUCCEEDED, 1.0, {"ok": True})
    assert done.finished_at is not None
    with sessions() as s:
        stored = s.scalars(select(Asset)).one()
    assert (stored.job_id, stored.project_id, stored.path) == (job.id, project_id, asset.path)


def test_only_owning_worker_can_finish(queue: JobQueue) -> None:
    job = queue.enqueue("t", {}).job
    queue.claim(W)
    assert not queue.complete(job.id, "other", {})
    assert queue.fail(job.id, "other", "x") == "not_owned"
    assert not queue.heartbeat(job.id, "other")
    assert queue.get(job.id).state == JobState.RUNNING


def test_failure_retries_with_backoff_then_fails(queue: JobQueue, clock: FakeClock) -> None:
    job = queue.enqueue("t", {}).job
    for attempt, delay in ((1, 10), (2, 20)):
        claimed = queue.claim(W)
        assert claimed is not None
        assert claimed.attempts == attempt
        assert queue.fail(job.id, W, f"boom {attempt}") == JobState.QUEUED
        assert queue.claim(W) is None  # not before the back-off delay
        clock.advance(delay)
    queue.claim(W)
    assert queue.fail(job.id, W, "boom 3") == JobState.FAILED
    failed = queue.get(job.id)
    assert (failed.attempts, failed.error) == (3, "boom 3")
    assert failed.finished_at is not None


def test_non_retryable_failure_fails_at_once(queue: JobQueue) -> None:
    job = queue.enqueue("t", {}).job
    queue.claim(W)
    assert queue.fail(job.id, W, "bad input", retryable=False) == JobState.FAILED


def test_long_errors_are_truncated(queue: JobQueue) -> None:
    job = queue.enqueue("t", {}).job
    queue.claim(W)
    queue.fail(job.id, W, "x" * 10_000, retryable=False)
    assert len(queue.get(job.id).error or "") == 4000


def test_retry_delay_grows_and_is_capped() -> None:
    assert [retry_delay(n, 10).total_seconds() for n in (1, 2, 3)] == [10, 20, 40]
    assert retry_delay(30, 10) == timedelta(hours=1)


def test_cancel_queued_job_is_immediate(queue: JobQueue) -> None:
    job = queue.enqueue("t", {}).job
    cancelled = queue.request_cancel(job.id)
    assert cancelled.state == JobState.CANCELLED
    assert queue.claim(W) is None


def test_cancel_running_job_sets_flag(queue: JobQueue) -> None:
    job = queue.enqueue("t", {}).job
    queue.claim(W)
    assert queue.heartbeat(job.id, W, progress=0.5)
    assert queue.request_cancel(job.id).state == JobState.RUNNING
    assert not queue.heartbeat(job.id, W)  # worker is told to stop
    assert queue.mark_cancelled(job.id, W)
    assert queue.get(job.id).state == JobState.CANCELLED


def test_cancel_running_job_is_not_retried_on_failure(queue: JobQueue) -> None:
    job = queue.enqueue("t", {}).job
    queue.claim(W)
    queue.request_cancel(job.id)
    assert queue.fail(job.id, W, "killed") == JobState.FAILED


def test_cancel_finished_job_raises(queue: JobQueue) -> None:
    job = queue.enqueue("t", {}).job
    queue.claim(W)
    queue.complete(job.id, W, {})
    with pytest.raises(JobFinishedError):
        queue.request_cancel(job.id)
    with pytest.raises(JobNotFoundError):
        queue.request_cancel("nope")


def test_heartbeat_updates_progress_within_range(queue: JobQueue) -> None:
    job = queue.enqueue("t", {}).job
    queue.claim(W)
    queue.heartbeat(job.id, W, progress=1.7)
    assert queue.get(job.id).progress == 1.0


def test_stale_job_is_requeued_then_failed(queue: JobQueue, clock: FakeClock) -> None:
    job = queue.enqueue("t", {}, max_attempts=2).job
    stale = timedelta(seconds=60)
    queue.claim(W)
    clock.advance(30)
    assert queue.recover_stale(stale) == []  # still fresh
    clock.advance(31)
    assert queue.recover_stale(stale) == [job.id]
    requeued = queue.get(job.id)
    assert (requeued.state, requeued.worker_id) == (JobState.QUEUED, None)
    queue.claim("worker-2")
    clock.advance(61)
    queue.recover_stale(stale)
    failed = queue.get(job.id)
    assert failed.state == JobState.FAILED
    assert "no attempts left" in (failed.error or "")


def test_stale_cancelled_job_becomes_cancelled(queue: JobQueue, clock: FakeClock) -> None:
    job = queue.enqueue("t", {}).job
    queue.claim(W)
    queue.request_cancel(job.id)
    clock.advance(120)
    queue.recover_stale(timedelta(seconds=60))
    assert queue.get(job.id).state == JobState.CANCELLED


def test_release_returns_job_without_using_an_attempt(queue: JobQueue) -> None:
    job = queue.enqueue("t", {}).job
    queue.claim(W)
    assert queue.release(job.id, W, "worker shutting down")
    released = queue.get(job.id)
    assert (released.state, released.attempts) == (JobState.QUEUED, 0)
    claimed = queue.claim(W)
    assert claimed is not None
    assert claimed.attempts == 1
