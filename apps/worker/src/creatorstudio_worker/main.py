"""Worker main loop."""

import logging
import signal
import threading
import time
from collections.abc import Callable
from types import FrameType

from creatorstudio_core import __version__
from creatorstudio_core.config import Settings
from creatorstudio_core.workspace import ensure_workspace
from creatorstudio_worker.heartbeat import heartbeat_path, write_heartbeat

logger = logging.getLogger(__name__)


class Worker:
    """Long-running process that writes heartbeats until asked to stop."""

    def __init__(self, settings: Settings, clock: Callable[[], float] = time.time) -> None:
        self._settings = settings
        self._clock = clock
        self._stop = threading.Event()

    def request_stop(self, signum: int | None = None, _frame: FrameType | None = None) -> None:
        logger.info("worker_stop_requested", extra={"signal": signum})
        self._stop.set()

    def install_signal_handlers(self) -> None:
        signal.signal(signal.SIGTERM, self.request_stop)
        signal.signal(signal.SIGINT, self.request_stop)

    def run(self, max_iterations: int | None = None) -> None:
        workspace = self._settings.workspace_dir
        ensure_workspace(workspace)
        path = heartbeat_path(workspace)
        interval = self._settings.worker_heartbeat_interval_seconds
        logger.info(
            "worker_started",
            extra={
                "version": __version__,
                "environment": self._settings.environment,
                "workspace_dir": str(workspace),
                "heartbeat_interval_seconds": interval,
            },
        )

        iterations = 0
        while not self._stop.is_set():
            try:
                write_heartbeat(path, self._clock())
            except OSError:
                logger.exception("heartbeat_write_failed", extra={"path": str(path)})
            iterations += 1
            if max_iterations is not None and iterations >= max_iterations:
                break
            self._stop.wait(interval)

        logger.info("worker_stopped", extra={"iterations": iterations})
