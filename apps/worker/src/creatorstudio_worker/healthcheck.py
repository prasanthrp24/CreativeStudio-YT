"""Container health probe: ``python -m creatorstudio_worker.healthcheck``.

Exits 0 when the heartbeat is fresh, otherwise 1.
"""

import sys
import time

from creatorstudio_core.config import get_settings
from creatorstudio_worker.heartbeat import heartbeat_age, heartbeat_path


def is_healthy(age: float | None, max_age: float) -> bool:
    return age is not None and 0 <= age <= max_age


def main() -> int:
    settings = get_settings()
    age = heartbeat_age(heartbeat_path(settings.workspace_dir), time.time())
    return 0 if is_healthy(age, settings.worker_heartbeat_max_age_seconds) else 1


if __name__ == "__main__":
    sys.exit(main())
