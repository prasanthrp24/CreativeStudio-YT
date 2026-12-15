"""Run the full CS-003 benchmark and write results.json + summary.md.

Usage (from the repository root):
    scripts/benchmarks/run_all.sh [--runs 3] [--quick] [--skip-ai] [--skip-remotion]
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import traceback
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from benchmarks import ai, render, system_info, validate
from benchmarks.assets import NARRATION_LINES, Assets, generate
from benchmarks.remotion_bench import remotion_benchmark
from benchmarks.tools import measured_run, sha256_file


def default_workspace() -> Path:
    return Path(os.environ.get("CS_WORKSPACE_DIR", Path.home() / "CreatorStudio" / "workspace"))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--workspace", type=Path, default=default_workspace())
    p.add_argument("--runs", type=int, default=3, help="repetitions per render (median reported)")
    p.add_argument("--quick", action="store_true", help="1 run, 720p veryfast only")
    p.add_argument("--no-videotoolbox", action="store_true")
    p.add_argument("--skip-ai", action="store_true")
    p.add_argument(
        "--skip-renders", action="store_true", help="skip FFmpeg renders and audio checks"
    )
    p.add_argument("--skip-remotion", action="store_true")
    return p.parse_args(argv)


def summarise_runs(runs: list[dict[str, Any]]) -> dict[str, Any]:
    keys = ("wall_seconds", "cpu_percent_of_one_core", "cpu_percent_of_machine", "max_rss_mb")
    summary = {f"median_{k}": round(statistics.median(r[k] for r in runs), 2) for k in keys}
    summary["peak_max_rss_mb"] = max(r["max_rss_mb"] for r in runs)
    summary["min_wall_seconds"] = round(min(r["wall_seconds"] for r in runs), 2)
    summary["max_wall_seconds"] = round(max(r["wall_seconds"] for r in runs), 2)
    summary["size_bytes"] = runs[-1]["size_bytes"]
    summary["identical_output_across_runs"] = (
        len({r["sha256"] for r in runs}) == 1 if len(runs) > 1 else None
    )
    summary["realtime_factor"] = round(render.total_duration() / summary["median_wall_seconds"], 2)
    return summary


def run_renders(
    specs: list[render.RenderSpec], assets: Assets, out_dir: Path, runs: int, logical_cpus: int
) -> list[dict[str, Any]]:
    results = []
    for spec in specs:
        output = out_dir / f"{spec.name}.mp4"
        cmd = render.build_command(spec, assets.images, assets.narration, assets.music, output)
        entry: dict[str, Any] = {"spec": asdict(spec), "command": cmd, "runs": []}
        try:
            for i in range(1, runs + 1):
                print(f"  render {spec.name} run {i}/{runs} ...", flush=True)
                load_before = round(os.getloadavg()[0], 2)
                m = measured_run(cmd, out_dir / "logs" / f"{spec.name}-run{i}.log")
                entry["runs"].append(
                    {
                        **m.to_dict(logical_cpus),
                        "load_avg_1m_before": load_before,
                        "size_bytes": output.stat().st_size,
                        "sha256": sha256_file(output),
                    }
                )
            entry["summary"] = summarise_runs(entry["runs"])
            checks = validate.check_streams(validate.probe(output), spec.width, spec.height)
            entry["validation"] = [asdict(c) for c in checks]
            entry["output"] = str(output)
        except Exception as exc:  # report and continue with the next spec
            entry["error"] = f"{type(exc).__name__}: {exc}"
            print(f"    FAILED: {entry['error']}", flush=True)
        results.append(entry)
    return results


def _safe(label: str, fn: Any, *args: Any) -> dict[str, Any]:
    print(f"- {label} ...", flush=True)
    try:
        return fn(*args)
    except Exception as exc:
        print(f"    FAILED: {exc}", flush=True)
        return {"error": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc()}


def _renders_and_audio(
    args: argparse.Namespace,
    system: dict[str, Any],
    assets: Assets,
    out_dir: Path,
    logical: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    use_vt = (
        not args.no_videotoolbox
        and platform.system() == "Darwin"
        and system["ffmpeg"].get("encoders", {}).get("h264_videotoolbox", False)
    )
    specs = render.default_matrix(include_videotoolbox=use_vt)
    runs = args.runs
    if args.quick:
        specs, runs = specs[:1], 1
    print(f"- rendering {len(specs)} configurations x {runs} runs", flush=True)
    renders = run_renders(specs, assets, out_dir, runs, logical)

    stem = out_dir / "ducked-music.wav"
    audio = _safe(
        "ducking and loudness",
        lambda: {
            "ducking_settings": render.DUCKING,
            "limiter_dbfs": -2.0,
            "stem_render": measured_run(
                render.build_stem_command(assets.narration, assets.music, stem),
                out_dir / "logs" / "stem.log",
            ).to_dict(logical),
            "ducking": validate.ducking_report(Path(assets.music), stem, assets.segments),
            "loudness": validate.loudness_report(
                next(Path(r["output"]) for r in renders if "output" in r)
            ),
        },
    )

    return renders, audio


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out_dir = args.workspace / "exports" / "benchmarks" / run_id
    (out_dir / "logs").mkdir(parents=True, exist_ok=True)
    print(f"CS-003 benchmark → {out_dir}", flush=True)

    print("- system info", flush=True)
    system = system_info.collect(args.workspace)
    logical = int(system.get("logical_cpus") or os.cpu_count() or 1)

    print("- generating test assets", flush=True)
    assets = generate(out_dir / "assets")

    host_states = {"start": system_info.host_state()}
    renders: list[dict[str, Any]] = []
    audio: dict[str, Any] = {}
    if not args.skip_renders:
        renders, audio = _renders_and_audio(args, system, assets, out_dir, logical)
        host_states["after_renders"] = system_info.host_state()

    results: dict[str, Any] = {
        "run_id": run_id,
        "system": system,
        "host_state": host_states,
        "assets": json.loads(assets.to_json()),
        "renders": renders,
        "audio": audio,
    }
    model_dir = args.workspace / "cache" / "models"
    threads = max(1, logical)
    if not args.skip_ai:
        reference = " ".join(text for _, text in NARRATION_LINES)
        results["ai"] = {
            "tools": ai.tool_versions(),
            "whisper": _safe(
                "whisper.cpp",
                ai.whisper_benchmark,
                Path(assets.narration),
                reference,
                model_dir,
                out_dir,
                threads,
            ),
            "llama": _safe("llama.cpp", ai.llama_benchmark, model_dir, out_dir, threads),
        }
        host_states["after_ai"] = system_info.host_state()
    if not args.skip_remotion:
        results["remotion"] = _safe(
            "remotion",
            remotion_benchmark,
            assets,
            out_dir,
            logical,
            args.workspace / "cache" / "remotion-bench",
        )

    host_states["end"] = system_info.host_state()
    (out_dir / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    (out_dir / "summary.md").write_text(summary_markdown(results), encoding="utf-8")
    print(f"\nDone. Results: {out_dir / 'results.json'}\nSummary: {out_dir / 'summary.md'}")
    return 0


def _fmt_identical(value: bool | None) -> str:
    return "n/a (1 run)" if value is None else str(value)


def summary_markdown(results: dict[str, Any]) -> str:
    lines = [f"# CS-003 benchmark {results['run_id']}"]
    if results.get("renders"):
        lines += [
            "",
            "## Renders",
            "",
            "| Config | Median time (s) | Min-max (s) | x real-time | CPU % (1 core = 100) "
            "| Peak RSS (MB) | Size (MB) "
            "| Identical runs | Checks |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
    for r in results.get("renders", []):
        if "error" in r:
            lines.append(f"| {r['spec']['name']} | error: {r['error']} | | | | | | | |")
            continue
        s = r["summary"]
        ok = sum(c["passed"] for c in r["validation"])
        lines.append(
            f"| {r['spec']['name']} | {s['median_wall_seconds']} "
            f"| {s['min_wall_seconds']}-{s['max_wall_seconds']} | {s['realtime_factor']} "
            f"| {s['median_cpu_percent_of_one_core']} | {s['peak_max_rss_mb']} "
            f"| {s['size_bytes'] / 1_048_576:.2f} "
            f"| {_fmt_identical(s['identical_output_across_runs'])} "
            f"| {ok}/{len(r['validation'])} |"
        )
    audio = results.get("audio", {})
    if "ducking" in audio:
        lines += ["", "## Audio", ""]
        for check in audio["ducking"]["checks"] + audio["loudness"]["checks"]:
            lines.append(
                f"- {'PASS' if check['passed'] else 'FAIL'}: {check['name']} ({check['detail']})"
            )
        lines.append(f"- Integrated loudness: {audio['loudness']['integrated_lufs']} LUFS")
    lines += _ai_markdown(results.get("ai")) + _remotion_markdown(results.get("remotion"))
    lines += _host_state_markdown(results.get("host_state"))
    return "\n".join(lines) + "\n"


def _ai_markdown(ai_results: dict[str, Any] | None) -> list[str]:
    if not ai_results:
        return []
    lines = ["", "## Local AI", ""]
    w = ai_results.get("whisper", {})
    if "error" in w:
        lines.append(f"- whisper.cpp: error: {w['error']}")
    elif w:
        lines.append(
            f"- whisper.cpp {w['model']}: {w['realtime_factor']}x real-time, "
            f"word accuracy {w['word_accuracy']} "
            f"(normalised {w.get('word_accuracy_normalised')}), "
            f"peak RSS {w['measurement']['max_rss_mb']} MB"
        )
    ll = ai_results.get("llama", {})
    if "error" in ll:
        lines.append(f"- llama.cpp: error: {ll['error']}")
    elif ll:
        lines.append(
            f"- llama.cpp {ll['model']}: prompt {ll['prompt_tokens_per_s']} tok/s, "
            f"generation {ll['generation_tokens_per_s']} tok/s, "
            f"peak RSS {ll['measurement']['max_rss_mb']} MB"
        )
    return lines


def _remotion_markdown(rem: dict[str, Any] | None) -> list[str]:
    if not rem:
        return []
    if "error" in rem:
        return ["", "## Remotion", "", f"- error: {rem['error'].splitlines()[0]}"]
    return [
        "",
        "## Remotion",
        "",
        f"- {rem['remotion_version']}: {rem['realtime_factor']}x real-time, "
        f"{sum(c['passed'] for c in rem['validation'])}/{len(rem['validation'])} checks",
    ]


def _host_state_markdown(states: dict[str, Any] | None) -> list[str]:
    if not states:
        return []
    lines = [
        "",
        "## Host state (background load, swap, thermal throttling)",
        "",
        "| When | Load 1/5/15 min | Swap used (MB) | CPU speed limit % | Busiest process |",
        "|---|---|---|---|---|",
    ]
    for when, st in states.items():
        top = st.get("top_processes") or [{}]
        busiest = f"{top[0].get('name', '')} ({top[0].get('cpu_percent', '')}%)"
        load = "/".join(str(x) for x in st.get("load_avg", []))
        lines.append(
            f"| {when} | {load} | {st.get('swap_used_mb')} "
            f"| {st.get('cpu_speed_limit_pct')} | {busiest} |"
        )
    return lines


if __name__ == "__main__":
    raise SystemExit(main())
