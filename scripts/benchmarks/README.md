# CS-003 benchmarks

Reproducible hardware and rendering benchmark for CreatorStudio AI. Results
and analysis: [docs/development/CS-003-benchmark.md](../../docs/development/CS-003-benchmark.md).

## Requirements

| Tool | macOS install | Needed for |
|---|---|---|
| Python 3.11+ | `brew install python@3.13` (or the project venv) | all scripts (standard library only) |
| FFmpeg + FFprobe | `brew install ffmpeg` | rendering and validation |
| `say` | built into macOS | narration (falls back to a synthetic tone elsewhere) |
| whisper.cpp, llama.cpp | `scripts/benchmarks/build_ai_tools.sh` (pinned source build; needs cmake) | AI feasibility (optional) |
| Node 22+ | `brew install node@22` | Remotion test (optional; does not run on macOS 12, see the report) |

## Run

```sh
export PATH="$HOME/CreatorStudio/tools/bin:$PATH"   # whisper-cli, llama-bench from build_ai_tools.sh
scripts/benchmarks/run_all.sh                 # full run: 3 repetitions per render
scripts/benchmarks/run_all.sh --quick         # smoke run: one 720p render
scripts/benchmarks/run_all.sh --skip-ai --skip-remotion
scripts/benchmarks/run_all.sh --skip-renders --skip-remotion   # AI tests only
```

Close other apps first; the Mac should be idle while measuring. Each run records
the host state (load, swap, macOS `CPU_Speed_Limit`, busiest processes) at the
start, after the renders, after the AI tests and at the end, because thermal
throttling and swapping change the timings a lot on small machines.

Remotion is installed into `$CS_WORKSPACE_DIR/cache/remotion-bench/` (about
500 MB with Chrome Headless Shell), not into the repository. Set
`CS_REMOTION_BROWSER=/path/to/chrome` to use an existing browser instead of the
bundled one. The render times out after 10 minutes.

Output goes to `$CS_WORKSPACE_DIR/exports/benchmarks/<run-id>/` (default
`~/CreatorStudio/workspace/...`), outside the repository:

```
assets/          scene1-3.png, narration.wav, music.wav, assets.json
*.mp4            one file per render configuration
ducked-music.wav ducked music stem used for the ducking check
logs/            full command lines and tool output per run
results.json     every measurement and check
summary.md       short table
```

AI models are downloaded once into `$CS_WORKSPACE_DIR/cache/models/` and
verified against pinned SHA-256 hashes (`ai.py`).

## What is measured

| Item | How |
|---|---|
| Hardware | `sysctl`, `system_profiler` (macOS); `/proc`, cgroup v2 limits (Linux/Docker) |
| Render time, CPU, memory | each command runs under `/usr/bin/time -l` (macOS) or `-v` (Linux): wall time, user+sys CPU, peak RSS |
| Output | FFprobe: H.264/AAC, resolution, 30 fps, 30 s ± 0.1, yuv420p, 48 kHz stereo |
| Ducking | ducked music stem vs dry music, RMS per window: ≥ 6 dB lower under narration, ≤ 2 dB between lines |
| Clipping | `ebur128` true peak ≤ -1 dBTP; integrated loudness reported |
| Reproducibility | SHA-256 of each run's output, compared across runs |
| Host state | load average, swap used, `pmset -g therm` CPU speed limit, top processes |
| Local AI | whisper.cpp `tiny.en` (78 MB): speed and word accuracy on the narration; llama.cpp Qwen2.5 0.5B Q4_K_M (491 MB): `llama-bench` tokens/s. Word accuracy is reported strict and normalised (number words = digits, "creator studio" = "CreatorStudio") |
| Remotion | `remotion render` of a 10 s 720p composition (`remotion/`) |

CPU % is relative to one core: 100% = one core busy; this Mac has 4 logical
CPUs, so 400% is the maximum.

## Tests

Logic that does not need FFmpeg (filter graphs, parsers, windows) is covered by
`tests/unit/benchmarks/` and runs with the normal `pytest`.
