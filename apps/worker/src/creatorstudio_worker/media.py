"""FFmpeg helpers: run with progress and cancellation, probe outputs.

Commands are argument lists (never a shell string). FFmpeg runs in its own
process group so that stopping it also stops any child processes.
"""

import hashlib
import json
import logging
import os
import signal
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from creatorstudio_worker import children
from creatorstudio_worker.handlers.base import JobContext, PermanentJobError

logger = logging.getLogger(__name__)


def parse_progress_line(line: str, duration_seconds: float) -> float | None:
    """Fraction done from an ``ffmpeg -progress`` line, or None."""
    key, _, value = line.strip().partition("=")
    if key not in ("out_time_us", "out_time_ms") or not value.isdigit():
        return None  # both keys are microseconds in FFmpeg's output
    return min(int(value) / 1_000_000 / duration_seconds, 1.0)


def run_ffmpeg(ffmpeg: str, args: list[str], duration_seconds: float, ctx: JobContext) -> None:
    """Run FFmpeg, reporting progress; stop it if the job is cancelled.

    Raises JobCancelledError / WorkerShutdownError when stopped,
    PermanentJobError if FFmpeg is missing, RuntimeError if it fails.
    """
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-nostats"]
    cmd += ["-progress", "pipe:1", *args]
    with tempfile.TemporaryFile(mode="w+") as stderr:
        try:
            proc = subprocess.Popen(  # noqa: S603  (argument list, no shell)
                cmd, stdout=subprocess.PIPE, stderr=stderr, text=True, start_new_session=True
            )
        except FileNotFoundError as exc:
            raise PermanentJobError(f"FFmpeg not found: {ffmpeg}") from exc
        record = children.register(ctx.workspace, proc.pid, ffmpeg, ctx.job_id)
        if proc.stdout is None:  # cannot happen with stdout=PIPE; keeps type checkers happy
            raise RuntimeError("FFmpeg stdout not captured")
        read_to_end = False
        try:
            for line in proc.stdout:
                fraction = parse_progress_line(line, duration_seconds)
                if fraction is not None:
                    ctx.report_progress(fraction)
                if ctx.should_stop():
                    break
            else:
                read_to_end = True
        finally:
            # Kill only when stopping early or on an error; after a normal end
            # FFmpeg may still be finishing its file and must not be killed.
            if not read_to_end and proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            children.unregister(record)
        if ctx.should_stop():
            ctx.raise_if_stopping()
        if proc.returncode != 0:
            stderr.seek(0)
            raise RuntimeError(f"FFmpeg exited with {proc.returncode}: {stderr.read()[-2000:]}")


def probe(ffprobe: str, path: Path) -> dict[str, Any]:
    try:
        out = subprocess.run(  # noqa: S603
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,codec_name,width,height:format=duration",
                "-of",
                "json",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
    except FileNotFoundError as exc:
        raise PermanentJobError(f"FFprobe not found: {ffprobe}") from exc
    data: dict[str, Any] = json.loads(out.stdout)
    return data


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()
