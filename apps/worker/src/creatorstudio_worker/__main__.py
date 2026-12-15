"""Run the worker: ``python -m creatorstudio_worker``."""

import logging

from creatorstudio_core.config import get_settings
from creatorstudio_core.db.migrate import DatabaseNotReadyError
from creatorstudio_core.structured_logging import configure_logging
from creatorstudio_worker.main import Worker

logger = logging.getLogger(__name__)


def main() -> int:
    settings = get_settings()
    configure_logging("worker", settings.log_level)
    worker = Worker(settings)
    worker.install_signal_handlers()
    try:
        worker.run()
    except DatabaseNotReadyError as exc:
        logger.error("database_not_ready", extra={"detail": str(exc)})
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
