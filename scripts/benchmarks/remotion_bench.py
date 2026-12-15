"""Remotion compatibility test: render the minimal composition in ./remotion.

Remotion is source-available (not OSI open source); free for individuals and
companies of up to 3 people. See docs/development/CS-003-benchmark.md.

The project is copied to a work folder under the workspace cache, so that
``node_modules`` and the downloaded Chrome Headless Shell (about 500 MB in
total) stay out of the repository and out of iCloud.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from benchmarks import validate
from benchmarks.assets import Assets
from benchmarks.tools import measured_run, require, run

PROJECT = Path(__file__).resolve().parent / "remotion"
PROJECT_FILES = ("package.json", "package-lock.json", "tsconfig.json", "src")
DURATION_SECONDS = 10.0
RENDER_TIMEOUT_SECONDS = 600
# Optional: path to an existing Chrome/Chromium to use instead of the bundled shell.
BROWSER_ENV = "CS_REMOTION_BROWSER"


def prepare_workdir(workdir: Path) -> None:
    """Copy the Remotion project sources into ``workdir`` (refreshing them each run)."""
    workdir.mkdir(parents=True, exist_ok=True)
    for name in PROJECT_FILES:
        src, dst = PROJECT / name, workdir / name
        if src.is_dir():
            shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)


def remotion_benchmark(
    assets: Assets, out_dir: Path, logical_cpus: int, workdir: Path
) -> dict[str, Any]:
    require("node")
    require("npm")
    prepare_workdir(workdir)
    lock = (workdir / "package-lock.json").read_bytes()
    stamp = workdir / "node_modules" / ".lock-copy"
    if not stamp.exists() or stamp.read_bytes() != lock:
        run(["npm", "ci", "--no-audit", "--no-fund"], cwd=workdir, timeout=1800)
        stamp.write_bytes(lock)
    public = workdir / "public"
    public.mkdir(exist_ok=True)
    for image in assets.images:
        shutil.copy2(image, public / Path(image).name)

    result: dict[str, Any] = {
        "host_os": f"{platform.system()} {platform.mac_ver()[0] or platform.release()}",
        "workdir": str(workdir),
    }
    cli = str(workdir / "node_modules" / ".bin" / "remotion")
    result["remotion_version"] = json.loads(
        (workdir / "node_modules" / "remotion" / "package.json").read_text()
    )["version"]

    browser = os.environ.get(BROWSER_ENV)
    extra: list[str] = []
    if browser:
        extra.append(f"--browser-executable={browser}")
        result["browser"] = browser
    else:
        started = time.perf_counter()
        run([cli, "browser", "ensure"], cwd=workdir, timeout=1800)
        result["browser"] = "bundled Chrome Headless Shell"
        result["browser_ensure_seconds"] = round(time.perf_counter() - started, 1)

    output = out_dir / "remotion-720p-10s.mp4"
    cmd = [
        cli,
        "render",
        "src/index.ts",
        "Benchmark",
        str(output),
        "--codec=h264",
        f"--concurrency={logical_cpus}",
        "--log=error",
        *extra,
    ]
    try:
        m = measured_run(
            cmd, out_dir / "logs" / "remotion.log", cwd=workdir, timeout=RENDER_TIMEOUT_SECONDS
        )
    except subprocess.TimeoutExpired:
        result["error"] = f"render did not finish within {RENDER_TIMEOUT_SECONDS} s"
        return result
    checks = validate.check_streams(
        validate.probe(output), 1280, 720, DURATION_SECONDS, expect_audio=False
    )
    result.update(
        {
            "measurement": m.to_dict(logical_cpus),
            "realtime_factor": round(DURATION_SECONDS / m.wall_seconds, 3),
            "seconds_per_output_second": round(m.wall_seconds / DURATION_SECONDS, 2),
            "size_bytes": output.stat().st_size,
            "validation": [c.__dict__ for c in checks],
            "output": str(output),
            "note": "Peak RSS covers the Node process only; Chrome child processes may use more.",
        }
    )
    return result
