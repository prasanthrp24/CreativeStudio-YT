"""Worker main loop: claim one job at a time from the queue and run it.

One job at a time is deliberate: a single 1080p render already uses most of
the CPU on the target Mac (CS-003).
"""

import logging
import os
import signal
import socket
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from datetime import timedelta
from types import FrameType

from pydantic import ValidationError
from sqlalchemy import Engine

from creatorstudio_core import __version__
from creatorstudio_core.config import Settings
from creatorstudio_core.db import migrate
from creatorstudio_core.db.engine import engine_from_settings
from creatorstudio_core.db.models import Job
from creatorstudio_core.jobs import JobQueue
from creatorstudio_core.workspace import ensure_workspace
from creatorstudio_worker import children
from creatorstudio_worker.handlers import default_handlers
from creatorstudio_worker.handlers.base import (
    JobCancelledError,
    JobContext,
    JobHandler,
    PermanentJobError,
    WorkerShutdownError,
)
from creatorstudio_worker.heartbeat import heartbeat_path, write_heartbeat

logger = logging.getLogger(__name__)


def make_worker_id() -> str:
    return f"{socket.gethostname()[:32]}-{os.getpid()}-{uuid.uuid4().hex[:8]}"


class _JobMonitor(threading.Thread):
    """While a job runs: keep the worker heartbeat file fresh, send job
    heartbeats with progress, and pass on cancel requests."""

    def __init__(self, worker: "Worker", job: Job, ctx: JobContext) -> None:
        super().__init__(name=f"job-monitor-{job.id[:8]}", daemon=True)
        self._worker, self._job, self._ctx = worker, job, ctx
        self._done = threading.Event()

    def run(self) -> None:
        interval = self._worker.settings.job_heartbeat_interval_seconds
        while not self._done.wait(interval):
            self._worker.write_file_heartbeat()
            try:
                keep_going = self._worker.queue.heartbeat(
                    self._job.id, self._worker.worker_id, progress=self._ctx.progress
                )
            except Exception:
                logger.exception("job_heartbeat_failed", extra={"job_id": self._job.id})
                continue
            if not keep_going:
                self._ctx.mark_cancelled()

    def stop(self) -> None:
        self._done.set()
        self.join(timeout=5)


class Worker:
    """Long-running process: heartbeat file plus the job loop."""

    def __init__(
        self,
        settings: Settings,
        clock: Callable[[], float] = time.time,
        *,
        engine: Engine | None = None,
        handlers: Mapping[str, JobHandler] | None = None,
    ) -> None:
        self.settings = settings
        self._clock = clock
        self._stop = threading.Event()
        self._engine = engine
        self._handlers = dict(default_handlers() if handlers is None else handlers)
        self.worker_id = make_worker_id()
        self.queue: JobQueue  # set in run(), once the database is checked

    def request_stop(self, signum: int | None = None, _frame: FrameType | None = None) -> None:
        logger.info("worker_stop_requested", extra={"signal": signum})
        self._stop.set()

    def install_signal_handlers(self) -> None:
        signal.signal(signal.SIGTERM, self.request_stop)
        signal.signal(signal.SIGINT, self.request_stop)

    def write_file_heartbeat(self) -> None:
        try:
            write_heartbeat(heartbeat_path(self.settings.workspace_dir), self._clock())
        except OSError:
            logger.exception("heartbeat_write_failed")

    def run(self, max_iterations: int | None = None) -> None:
        """Process jobs until stopped. Raises DatabaseNotReadyError if not migrated."""
        settings = self.settings
        ensure_workspace(settings.workspace_dir)
        engine = self._engine or engine_from_settings(settings)
        migrate.ensure_up_to_date(engine)
        self.queue = JobQueue(
            engine,
            max_attempts=settings.job_max_attempts,
            retry_base_seconds=settings.job_retry_base_seconds,
        )
        stale_after = timedelta(seconds=settings.job_stale_after_seconds)
        # A previous worker that was killed may have left FFmpeg running.
        children.reap_orphans(settings.workspace_dir)
        logger.info(
            "worker_started",
            extra={
                "version": __version__,
                "worker_id": self.worker_id,
                "environment": settings.environment,
                "workspace_dir": str(settings.workspace_dir),
                "job_types": sorted(self._handlers),
            },
        )
        idle_wait = min(
            settings.job_poll_interval_seconds, settings.worker_heartbeat_interval_seconds
        )
        last_recovery = float("-inf")
        iterations = 0
        try:
            while not self._stop.is_set():
                self.write_file_heartbeat()
                now = time.monotonic()
                if now - last_recovery >= stale_after.total_seconds() / 2:
                    self._safely(self.queue.recover_stale, stale_after)
                    last_recovery = now
                job = self._safely(self.queue.claim, self.worker_id)
                if job is not None:
                    self._safely(self._execute, job)
                iterations += 1
                if max_iterations is not None and iterations >= max_iterations:
                    break
                if job is None:
                    self._stop.wait(idle_wait)
        finally:
            if self._engine is None:
                engine.dispose()
            logger.info("worker_stopped", extra={"iterations": iterations})

    def _execute(self, job: Job) -> None:
        handler = self._handlers.get(job.type)
        if handler is None:
            self.queue.fail(
                job.id, self.worker_id, f"unknown job type: {job.type}", retryable=False
            )
            return
        try:
            payload = handler.payload_model.model_validate(job.payload)
        except ValidationError as exc:
            self.queue.fail(job.id, self.worker_id, f"invalid payload: {exc}", retryable=False)
            return

        ctx = JobContext(
            job_id=job.id,
            project_id=job.project_id,
            settings=self.settings,
            shutdown=self._stop,
            attempt=job.attempts,
        )
        monitor = _JobMonitor(self, job, ctx)
        monitor.start()
        log = {"job_id": job.id, "job_type": job.type, "attempt": job.attempts}
        logger.info("job_started", extra=log)
        try:
            result = handler.run(payload, ctx)
        except JobCancelledError:
            self.queue.mark_cancelled(job.id, self.worker_id)
        except WorkerShutdownError:
            self.queue.release(job.id, self.worker_id, "worker shut down during the job")
        except PermanentJobError as exc:
            self.queue.fail(job.id, self.worker_id, str(exc), retryable=False)
        except Exception as exc:
            logger.exception("job_error", extra=log)
            self.queue.fail(job.id, self.worker_id, f"{type(exc).__name__}: {exc}")
        else:
            self.queue.complete(job.id, self.worker_id, result.data, result.assets)
        finally:
            monitor.stop()

    @staticmethod
    def _safely[**P, T](fn: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T | None:
        """Queue calls in the loop must not kill the worker (e.g. a locked database)."""
        try:
            return fn(*args, **kwargs)
        except Exception:
            logger.exception("queue_call_failed", extra={"call": fn.__name__})
            return None
