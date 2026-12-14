"""Run the worker: ``python -m creatorstudio_worker``."""

from creatorstudio_core.config import get_settings
from creatorstudio_core.structured_logging import configure_logging
from creatorstudio_worker.main import Worker


def main() -> None:
    settings = get_settings()
    configure_logging("worker", settings.log_level)
    worker = Worker(settings)
    worker.install_signal_handlers()
    worker.run()


if __name__ == "__main__":
    main()
