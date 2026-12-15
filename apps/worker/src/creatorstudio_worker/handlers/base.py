"""Contract between the worker and job handlers.

A handler validates its payload with a Pydantic model, does the work, reports
progress, and returns a result plus any files it produced. Handlers never touch
the database: the worker records the result and assets.
"""

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar, Protocol

from pydantic import BaseModel

from creatorstudio_core.config import Settings
from creatorstudio_core.jobs import NewAsset


class JobCancelledError(Exception):
    """Cancellation was requested; the handler stopped early."""


class WorkerShutdownError(Exception):
    """The worker is shutting down; the job should be retried later."""


class PermanentJobError(Exception):
    """Retrying will not help (bad input, missing tool, invalid output)."""


@dataclass
class HandlerResult:
    data: dict[str, Any]
    assets: list[NewAsset] = field(default_factory=list)


class JobContext:
    """What a running handler may use: identifiers, workspace, progress, stop checks."""

    def __init__(
        self,
        *,
        job_id: str,
        project_id: str | None,
        settings: Settings,
        shutdown: threading.Event,
        attempt: int = 1,
    ) -> None:
        self.job_id = job_id
        self.attempt = attempt
        self.project_id = project_id
        self.settings = settings
        self.workspace: Path = settings.workspace_dir
        self._shutdown = shutdown
        self._cancelled = threading.Event()
        self._progress = 0.0
        self._lock = threading.Lock()

    # Set by the heartbeat monitor when the queue reports a cancel.
    def mark_cancelled(self) -> None:
        self._cancelled.set()

    @property
    def cancelled(self) -> bool:
        return self._cancelled.is_set()

    @property
    def progress(self) -> float:
        with self._lock:
            return self._progress

    def report_progress(self, fraction: float) -> None:
        """Record progress (0-1). The heartbeat monitor saves it to the queue."""
        with self._lock:
            self._progress = min(max(fraction, 0.0), 1.0)

    def should_stop(self) -> bool:
        return self._cancelled.is_set() or self._shutdown.is_set()

    def raise_if_stopping(self) -> None:
        if self._cancelled.is_set():
            raise JobCancelledError
        if self._shutdown.is_set():
            raise WorkerShutdownError


class JobHandler(Protocol):
    job_type: ClassVar[str]
    payload_model: ClassVar[type[BaseModel]]

    def run(self, payload: Any, ctx: JobContext) -> HandlerResult: ...
