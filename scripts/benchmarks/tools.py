"""Process helpers: run commands and measure their resource use."""

from __future__ import annotations

import hashlib
import os
import platform
import re
import shutil
import signal
import subprocess
import time
from dataclasses import asdict, dataclass
from pathlib import Path


class ToolMissingError(RuntimeError):
    pass


def require(tool: str) -> str:
    path = shutil.which(tool)
    if path is None:
        raise ToolMissingError(f"'{tool}' not found on PATH")
    return path


def run(
    cmd: list[str], timeout: float | None = None, cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Run a command, raising with its stderr on failure."""
    result = subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout, check=False, cwd=cwd
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed ({result.returncode}): {' '.join(cmd)}\n{result.stderr[-2000:]}"
        )
    return result


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass
class Measurement:
    wall_seconds: float
    user_seconds: float
    sys_seconds: float
    max_rss_bytes: int

    @property
    def cpu_seconds(self) -> float:
        return self.user_seconds + self.sys_seconds

    def cpu_percent(self) -> float:
        """Average CPU use as % of one core (200% = two cores fully busy)."""
        return 100.0 * self.cpu_seconds / self.wall_seconds if self.wall_seconds else 0.0

    def to_dict(self, logical_cpus: int) -> dict[str, float | int]:
        data: dict[str, float | int] = asdict(self)
        data["cpu_percent_of_one_core"] = round(self.cpu_percent(), 1)
        data["cpu_percent_of_machine"] = round(self.cpu_percent() / max(logical_cpus, 1), 1)
        data["max_rss_mb"] = round(self.max_rss_bytes / 1_048_576, 1)
        return data


_MAC_TIMES = re.compile(r"([\d.]+)\s+real\s+([\d.]+)\s+user\s+([\d.]+)\s+sys")
_MAC_RSS = re.compile(r"(\d+)\s+maximum resident set size")
_GNU_FIELDS = {
    "user": re.compile(r"User time \(seconds\):\s*([\d.]+)"),
    "sys": re.compile(r"System time \(seconds\):\s*([\d.]+)"),
    "rss_kb": re.compile(r"Maximum resident set size \(kbytes\):\s*(\d+)"),
}


def parse_time_output(text: str, wall_seconds: float) -> Measurement:
    """Parse ``/usr/bin/time -l`` (macOS/BSD) or ``-v`` (GNU) output."""
    mac = _MAC_TIMES.search(text)
    if mac:
        rss = _MAC_RSS.search(text)
        return Measurement(
            wall_seconds=wall_seconds,
            user_seconds=float(mac.group(2)),
            sys_seconds=float(mac.group(3)),
            max_rss_bytes=int(rss.group(1)) if rss else 0,  # bytes on macOS
        )
    found = {key: rx.search(text) for key, rx in _GNU_FIELDS.items()}
    if all(found.values()):
        return Measurement(
            wall_seconds=wall_seconds,
            user_seconds=float(found["user"].group(1)),  # type: ignore[union-attr]
            sys_seconds=float(found["sys"].group(1)),  # type: ignore[union-attr]
            max_rss_bytes=int(found["rss_kb"].group(1)) * 1024,  # type: ignore[union-attr]
        )
    raise ValueError("Unrecognised /usr/bin/time output")


def time_flag() -> str:
    return "-l" if platform.system() == "Darwin" else "-v"


def measured_run(
    cmd: list[str],
    log_path: Path | None = None,
    *,
    cwd: Path | None = None,
    timeout: float | None = None,
) -> Measurement:
    """Run ``cmd`` under /usr/bin/time and return wall/CPU time and peak memory.

    Raises ``subprocess.TimeoutExpired`` if ``timeout`` seconds pass first.
    """
    full = ["/usr/bin/time", time_flag(), *cmd]
    started = time.perf_counter()
    # Own process group, so a timeout also stops children (e.g. Node -> Chrome).
    proc = subprocess.Popen(
        full,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=cwd,
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        stdout, stderr = proc.communicate()
        _write_log(log_path, cmd, stdout, stderr + f"\n[timed out after {timeout} s]")
        raise
    wall = time.perf_counter() - started
    _write_log(log_path, cmd, stdout, stderr)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}); see {log_path}")
    return parse_time_output(stderr, wall)


def _write_log(log_path: Path | None, cmd: list[str], stdout: str, stderr: str) -> None:
    if log_path is not None:
        log_path.write_text(
            f"$ {' '.join(cmd)}\n\n--- stdout ---\n{stdout}\n--- stderr ---\n{stderr}",
            encoding="utf-8",
        )
