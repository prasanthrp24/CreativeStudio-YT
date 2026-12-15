"""Track media child processes so a crashed worker's leftovers can be stopped.

FFmpeg runs in its own process group (so cancelling stops it and its
children). If the worker itself is killed (kill -9, crash, power loss on the
laptop), macOS does not stop those processes: they keep rendering. Each child
is recorded in ``.runtime/children/`` while it runs; on start-up the worker
stops any recorded process group that is still running the same program.
"""

import json
import logging
import os
import signal
import subprocess
from pathlib import Path

from creatorstudio_core.workspace import runtime_dir

logger = logging.getLogger(__name__)


def children_dir(workspace: Path) -> Path:
    path = runtime_dir(workspace) / "children"
    path.mkdir(parents=True, exist_ok=True)
    return path


def register(workspace: Path, pid: int, program: str, job_id: str) -> Path:
    record = children_dir(workspace) / f"{pid}.json"
    tmp = record.with_suffix(".tmp")
    tmp.write_text(json.dumps({"pid": pid, "program": Path(program).name, "job_id": job_id}))
    os.replace(tmp, record)
    return record


def unregister(record: Path) -> None:
    record.unlink(missing_ok=True)


def _running_program(pid: int) -> str | None:
    """Name of the program running as ``pid``, or None if no such process."""
    proc_comm = Path(f"/proc/{pid}/comm")  # Linux (slim images may lack ps)
    if Path("/proc/self/comm").exists():
        try:
            return proc_comm.read_text().strip() or None
        except OSError:
            return None
    try:
        out = subprocess.run(  # noqa: S603
            ["/bin/ps", "-o", "comm=", "-p", str(pid)],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    name = out.stdout.strip()
    return Path(name).name if name else None


def reap_orphans(workspace: Path) -> list[int]:
    """Stop child process groups left by a previous worker. Returns stopped PIDs."""
    stopped: list[int] = []
    for record in sorted(children_dir(workspace).glob("*.json")):
        try:
            data = json.loads(record.read_text())
            pid, program = int(data["pid"]), str(data["program"])
        except (OSError, ValueError, KeyError, TypeError):
            unregister(record)
            continue
        # Only stop it if the PID still runs the same program (PIDs get reused).
        if _running_program(pid) == program:
            try:
                os.killpg(pid, signal.SIGKILL)  # pid == pgid: started with a new session
                stopped.append(pid)
            except ProcessLookupError:
                pass
            except PermissionError:
                logger.warning("orphan_not_stopped", extra={"pid": pid})
        unregister(record)
    if stopped:
        logger.warning("orphan_processes_stopped", extra={"pids": stopped})
    return stopped
