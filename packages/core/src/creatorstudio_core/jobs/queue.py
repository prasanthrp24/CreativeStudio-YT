"""Durable job queue on SQLite (ADR-0004).

Life cycle: queued -> running -> succeeded | failed | cancelled.

- ``claim`` takes the oldest runnable job in one UPDATE ... RETURNING
  statement, so two workers can never take the same job.
- The running worker sends heartbeats. A job whose heartbeat is older than
  ``stale_after`` is treated as lost (worker crashed) by ``recover_stale``.
- ``fail`` retries with exponential back-off until ``max_attempts``.
- Cancelling a queued job is immediate; a running job gets a flag that the
  worker sees on its next heartbeat.
- Identical requests (same type, project and payload) while a job is still
  active return that job instead of creating another.
"""

import hashlib
import json
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Engine, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from creatorstudio_core.db.engine import make_session_factory, write_session_factory
from creatorstudio_core.db.models import (
    ACTIVE_JOB_STATES,
    TERMINAL_JOB_STATES,
    Asset,
    Job,
    JobState,
    utcnow,
)

logger = logging.getLogger(__name__)

MAX_ERROR_CHARS = 4000
MAX_RETRY_DELAY = timedelta(hours=1)


class JobNotFoundError(LookupError):
    pass


class JobFinishedError(RuntimeError):
    """The job already succeeded, failed or was cancelled."""


@dataclass(frozen=True)
class NewAsset:
    """A file a job produced, recorded when the job succeeds."""

    type: str
    path: str  # relative to the workspace
    sha256: str
    size_bytes: int
    source: str
    licence: str | None = None
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EnqueueResult:
    job: Job
    created: bool


def input_hash(job_type: str, project_id: str | None, payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        {"type": job_type, "project_id": project_id, "payload": payload},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def retry_delay(attempt: int, base_seconds: float) -> timedelta:
    """Delay before retry number ``attempt`` (1-based): base * 2^(attempt-1), max 1 h."""
    seconds = base_seconds * 2 ** max(attempt - 1, 0)
    return min(timedelta(seconds=seconds), MAX_RETRY_DELAY)


class JobQueue:
    def __init__(
        self,
        engine: Engine,
        *,
        max_attempts: int = 3,
        retry_base_seconds: float = 10.0,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self._read = make_session_factory(engine)
        # Every queue write reads state first, so it takes the lock up front.
        self._sessions = write_session_factory(engine)
        self._max_attempts = max_attempts
        self._retry_base_seconds = retry_base_seconds
        self._clock = clock

    # --- producers (API) -------------------------------------------------

    def enqueue(
        self,
        job_type: str,
        payload: dict[str, Any],
        *,
        project_id: str | None = None,
        max_attempts: int | None = None,
    ) -> EnqueueResult:
        digest = input_hash(job_type, project_id, payload)
        existing = self._active_with_hash(digest)
        if existing is not None:
            return EnqueueResult(existing, created=False)
        now = self._clock()
        job = Job(
            type=job_type,
            project_id=project_id,
            payload=payload,
            input_hash=digest,
            state=JobState.QUEUED,
            max_attempts=max_attempts or self._max_attempts,
            run_after=now,
            created_at=now,
            updated_at=now,
        )
        try:
            with self._sessions.begin() as session:
                session.add(job)
        except IntegrityError:
            # Another request inserted the same job between our check and insert.
            existing = self._active_with_hash(digest)
            if existing is None:
                raise
            return EnqueueResult(existing, created=False)
        logger.info("job_enqueued", extra={"job_id": job.id, "job_type": job_type})
        return EnqueueResult(job, created=True)

    def get(self, job_id: str) -> Job:
        with self._read() as session:
            job = session.get(Job, job_id)
        if job is None:
            raise JobNotFoundError(job_id)
        return job

    def request_cancel(self, job_id: str) -> Job:
        """Cancel a queued job now, or flag a running one. Raises if already finished."""
        now = self._clock()
        with self._sessions.begin() as session:
            job = session.get(Job, job_id)
            if job is None:
                raise JobNotFoundError(job_id)
            if job.state in TERMINAL_JOB_STATES:
                raise JobFinishedError(f"job {job_id} is already {job.state}")
            if job.state == JobState.QUEUED:
                job.state = JobState.CANCELLED
                job.finished_at = now
            job.cancel_requested = True
            job.updated_at = now
        logger.info("job_cancel_requested", extra={"job_id": job_id, "state": job.state})
        return job

    # --- consumers (worker) ----------------------------------------------

    def claim(self, worker_id: str) -> Job | None:
        """Atomically take the next runnable job, or return None."""
        now = self._clock()
        next_id = (
            select(Job.id)
            .where(Job.state == JobState.QUEUED, Job.run_after <= now)
            .order_by(Job.run_after, Job.created_at)
            .limit(1)
            .scalar_subquery()
        )
        stmt = (
            update(Job)
            .where(Job.id == next_id, Job.state == JobState.QUEUED)
            .values(
                state=JobState.RUNNING,
                attempts=Job.attempts + 1,
                progress=0.0,
                worker_id=worker_id,
                started_at=now,
                heartbeat_at=now,
                updated_at=now,
            )
            .returning(Job.id)
            .execution_options(synchronize_session=False)
        )
        with self._sessions.begin() as session:
            job_id = session.execute(stmt).scalar_one_or_none()
            job = session.get(Job, job_id) if job_id else None
        if job is not None:
            logger.info(
                "job_claimed",
                extra={"job_id": job.id, "job_type": job.type, "attempt": job.attempts},
            )
        return job

    def heartbeat(self, job_id: str, worker_id: str, progress: float | None = None) -> bool:
        """Record liveness (and progress). Returns False if the worker should stop:
        the job was cancelled, or it is no longer this worker's job."""
        values: dict[str, Any] = {"heartbeat_at": self._clock(), "updated_at": self._clock()}
        if progress is not None:
            values["progress"] = min(max(progress, 0.0), 1.0)
        stmt = (
            update(Job)
            .where(Job.id == job_id, Job.state == JobState.RUNNING, Job.worker_id == worker_id)
            .values(**values)
            .returning(Job.cancel_requested)
            .execution_options(synchronize_session=False)
        )
        with self._sessions.begin() as session:
            cancel_requested = session.execute(stmt).scalar_one_or_none()
        return cancel_requested is False

    def complete(
        self,
        job_id: str,
        worker_id: str,
        result: dict[str, Any],
        assets: Sequence[NewAsset] = (),
    ) -> bool:
        """Mark success and record produced assets in one transaction."""
        now = self._clock()
        with self._sessions.begin() as session:
            job = self._owned_running(session, job_id, worker_id)
            if job is None:
                return False
            for asset in assets:
                session.add(
                    Asset(
                        project_id=job.project_id,
                        job_id=job.id,
                        type=asset.type,
                        path=asset.path,
                        sha256=asset.sha256,
                        size_bytes=asset.size_bytes,
                        source=asset.source,
                        licence=asset.licence,
                        details=asset.details,
                        created_at=now,
                    )
                )
            job.state = JobState.SUCCEEDED
            job.progress = 1.0
            job.result = result
            job.error = None
            job.finished_at = now
            job.updated_at = now
        logger.info("job_succeeded", extra={"job_id": job_id})
        return True

    def fail(self, job_id: str, worker_id: str, error: str, *, retryable: bool = True) -> str:
        """Retry later if attempts remain and ``retryable``; otherwise mark failed."""
        now = self._clock()
        with self._sessions.begin() as session:
            job = self._owned_running(session, job_id, worker_id)
            if job is None:
                return "not_owned"
            job.error = error[-MAX_ERROR_CHARS:]
            job.updated_at = now
            if retryable and job.attempts < job.max_attempts and not job.cancel_requested:
                job.state = JobState.QUEUED
                job.run_after = now + retry_delay(job.attempts, self._retry_base_seconds)
                job.worker_id = None
            else:
                job.state = JobState.FAILED
                job.finished_at = now
            state = job.state
        logger.warning(
            "job_failed", extra={"job_id": job_id, "next_state": state, "retryable": retryable}
        )
        return state

    def mark_cancelled(self, job_id: str, worker_id: str) -> bool:
        """The handler stopped because cancellation was requested."""
        now = self._clock()
        with self._sessions.begin() as session:
            job = self._owned_running(session, job_id, worker_id)
            if job is None:
                return False
            job.state = JobState.CANCELLED
            job.finished_at = now
            job.updated_at = now
        logger.info("job_cancelled", extra={"job_id": job_id})
        return True

    def release(self, job_id: str, worker_id: str, reason: str) -> bool:
        """Put a running job back in the queue without using up an attempt
        (the worker is shutting down; the job did not fail)."""
        now = self._clock()
        with self._sessions.begin() as session:
            job = self._owned_running(session, job_id, worker_id)
            if job is None:
                return False
            job.state = JobState.QUEUED
            job.attempts = max(job.attempts - 1, 0)
            job.run_after = now
            job.worker_id = None
            job.error = reason
            job.updated_at = now
        logger.info("job_released", extra={"job_id": job_id, "reason": reason})
        return True

    def recover_stale(self, stale_after: timedelta) -> list[str]:
        """Requeue (or fail) running jobs whose worker stopped sending heartbeats."""
        now = self._clock()
        recovered: list[str] = []
        with self._sessions.begin() as session:
            stale = session.scalars(
                select(Job).where(
                    Job.state == JobState.RUNNING, Job.heartbeat_at < now - stale_after
                )
            ).all()
            for job in stale:
                job.updated_at = now
                job.worker_id = None
                if job.cancel_requested:
                    job.state = JobState.CANCELLED
                    job.finished_at = now
                elif job.attempts < job.max_attempts:
                    job.state = JobState.QUEUED
                    job.run_after = now
                    job.error = "worker stopped responding; retrying"
                else:
                    job.state = JobState.FAILED
                    job.finished_at = now
                    job.error = "worker stopped responding; no attempts left"
                recovered.append(job.id)
        if recovered:
            logger.warning("jobs_recovered", extra={"job_ids": recovered})
        return recovered

    # --- helpers ---------------------------------------------------------

    def _active_with_hash(self, digest: str) -> Job | None:
        with self._read() as session:
            return session.scalars(
                select(Job).where(Job.input_hash == digest, Job.state.in_(ACTIVE_JOB_STATES))
            ).first()

    @staticmethod
    def _owned_running(session: Session, job_id: str, worker_id: str) -> Job | None:
        job = session.get(Job, job_id)
        if job is None or job.state != JobState.RUNNING or job.worker_id != worker_id:
            logger.warning("job_not_owned", extra={"job_id": job_id, "worker_id": worker_id})
            return None
        return job
