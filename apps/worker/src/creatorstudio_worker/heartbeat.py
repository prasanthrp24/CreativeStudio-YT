"""Heartbeat file written by the worker and read by its health check."""

import json
import os
from pathlib import Path

from creatorstudio_core.workspace import runtime_dir

HEARTBEAT_FILENAME = "worker-heartbeat.json"


def heartbeat_path(workspace_dir: Path) -> Path:
    return runtime_dir(workspace_dir) / HEARTBEAT_FILENAME


def write_heartbeat(path: Path, now: float) -> None:
    """Atomically write the heartbeat so readers never see a partial file."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"timestamp": now, "pid": os.getpid()}), encoding="utf-8")
    os.replace(tmp, path)


def heartbeat_age(path: Path, now: float) -> float | None:
    """Seconds since the last heartbeat, or None if missing or unreadable."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return now - float(data["timestamp"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
