"""Detect CPU, memory, GPU, disk, container limits and media tooling."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any


def _cmd(args: list[str]) -> str:
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return out.stdout.strip()


def _sysctl(name: str) -> str:
    return _cmd(["sysctl", "-n", name])


def _macos() -> dict[str, Any]:
    features = (
        _sysctl("machdep.cpu.features") + " " + _sysctl("machdep.cpu.leaf7_features")
    ).split()
    gpu: list[dict[str, str]] = []
    try:
        data = json.loads(_cmd(["system_profiler", "-json", "SPDisplaysDataType"]) or "{}")
        for item in data.get("SPDisplaysDataType", []):
            gpu.append(
                {
                    "model": item.get("sppci_model", ""),
                    "vram": item.get("spdisplays_vram_shared", item.get("spdisplays_vram", "")),
                    "metal": item.get("spdisplays_mtlgpufamilysupport", ""),
                }
            )
    except json.JSONDecodeError:
        pass
    return {
        "os": f"macOS {platform.mac_ver()[0]}",
        "cpu_model": _sysctl("machdep.cpu.brand_string"),
        "physical_cores": int(_sysctl("hw.physicalcpu") or 0),
        "logical_cpus": int(_sysctl("hw.logicalcpu") or 0),
        "ram_bytes": int(_sysctl("hw.memsize") or 0),
        "cpu_flags": sorted(
            {f for f in features if f in {"AVX1.0", "AVX2", "FMA", "AVX512F", "SSE4.2"}}
        ),
        "gpu": gpu,
        "cuda_available": False,
    }


def _read(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _linux() -> dict[str, Any]:
    cpuinfo = _read("/proc/cpuinfo")
    model = next(
        (ln.split(":", 1)[1].strip() for ln in cpuinfo.splitlines() if ln.startswith("model name")),
        "",
    )
    flags_line = next((ln for ln in cpuinfo.splitlines() if ln.startswith("flags")), "")
    flags = set(flags_line.split(":", 1)[1].split()) if flags_line else set()
    mem_kb = next(
        (
            int(ln.split()[1])
            for ln in _read("/proc/meminfo").splitlines()
            if ln.startswith("MemTotal")
        ),
        0,
    )
    return {
        "os": f"Linux {platform.release()}",
        "cpu_model": model,
        "physical_cores": None,
        "logical_cpus": os.cpu_count() or 0,
        "ram_bytes": mem_kb * 1024,
        "cpu_flags": sorted(f.upper() for f in flags & {"avx", "avx2", "fma", "avx512f", "sse4_2"}),
        "gpu": [],
        "cuda_available": shutil.which("nvidia-smi") is not None,
    }


def container_limits() -> dict[str, Any]:
    """cgroup v2 limits when running inside a container; None values mean unlimited/unknown."""
    if platform.system() != "Linux":
        return {"in_container": False}
    cpu_max = _read("/sys/fs/cgroup/cpu.max").split()
    mem_max = _read("/sys/fs/cgroup/memory.max")
    cpus = None
    if len(cpu_max) == 2 and cpu_max[0] != "max":
        cpus = int(cpu_max[0]) / int(cpu_max[1])
    return {
        "in_container": Path("/.dockerenv").exists(),
        "cpu_limit_cpus": cpus,
        "memory_limit_bytes": int(mem_max) if mem_max.isdigit() else None,
    }


def docker_info() -> dict[str, Any]:
    if shutil.which("docker") is None:
        return {"available": False, "reason": "docker CLI not installed"}
    out = _cmd(["docker", "info", "--format", "{{json .}}"])
    try:
        info = json.loads(out)
    except json.JSONDecodeError:
        return {"available": False, "reason": "Docker daemon not reachable"}
    if info.get("ServerErrors") or not info.get("NCPU"):
        # The CLI answers even with no daemon; it then reports errors and NCPU 0.
        return {"available": False, "reason": "Docker daemon not reachable"}
    return {"available": True, "ncpu": info.get("NCPU"), "mem_total_bytes": info.get("MemTotal")}


def ffmpeg_info() -> dict[str, Any]:
    if shutil.which("ffmpeg") is None:
        return {"available": False}
    version = _cmd(["ffmpeg", "-hide_banner", "-version"]).splitlines()
    encoders = _cmd(["ffmpeg", "-hide_banner", "-encoders"])
    filters = _cmd(["ffmpeg", "-hide_banner", "-filters"])
    return {
        "available": True,
        "version": version[0] if version else "",
        "encoders": {
            name: f" {name} " in encoders
            for name in ("libx264", "h264_videotoolbox", "aac", "libfdk_aac")
        },
        "filters": {
            name: f" {name} " in filters
            for name in ("zoompan", "xfade", "sidechaincompress", "alimiter", "ebur128", "drawtext")
        },
    }


def disk_info(path: Path) -> dict[str, Any]:
    path.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(path)
    return {"path": str(path), "total_bytes": usage.total, "free_bytes": usage.free}


def parse_swapusage(text: str) -> float | None:
    """Used swap in MB from ``sysctl vm.swapusage`` (macOS)."""
    match = re.search(r"used = ([\d.]+)M", text)
    return float(match.group(1)) if match else None


def parse_cpu_speed_limit(text: str) -> int | None:
    """``CPU_Speed_Limit`` from ``pmset -g therm``: 100 = full speed, lower = throttled."""
    match = re.search(r"CPU_Speed_Limit\s*=\s*(\d+)", text)
    return int(match.group(1)) if match else None


def host_state() -> dict[str, Any]:
    """Snapshot of conditions that skew timings: load, swap, throttling, busiest processes."""
    state: dict[str, Any] = {"load_avg": [round(x, 2) for x in os.getloadavg()]}
    if platform.system() == "Darwin":
        state["swap_used_mb"] = parse_swapusage(_cmd(["sysctl", "vm.swapusage"]))
        state["cpu_speed_limit_pct"] = parse_cpu_speed_limit(_cmd(["pmset", "-g", "therm"]))
    top = _cmd(["ps", "-Ao", "pcpu=,comm=", "-r"]).splitlines()[:4]
    state["top_processes"] = [
        {"cpu_percent": float(line.split(None, 1)[0]), "name": Path(line.split(None, 1)[1]).name}
        for line in top
        if len(line.split(None, 1)) == 2
    ]
    return state


def collect(workspace: Path) -> dict[str, Any]:
    base = _macos() if platform.system() == "Darwin" else _linux()
    base["architecture"] = platform.machine()
    base["python"] = platform.python_version()
    base["disk"] = disk_info(workspace)
    base["container"] = container_limits()
    base["docker"] = docker_info()
    base["ffmpeg"] = ffmpeg_info()
    return base


if __name__ == "__main__":
    print(json.dumps(collect(Path.home() / "CreatorStudio" / "workspace"), indent=2))
