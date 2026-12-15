# CS-003: Hardware and rendering benchmark

Status: measured on 14–15 Dec 2026. Every number in the result tables comes
from a real run. Numbers marked *derived* are arithmetic on measured values
and were not measured directly. Statements marked *inference* are explanations
that no test has confirmed.

Scripts: [`scripts/benchmarks/`](../../scripts/benchmarks/README.md). Raw
results (`results.json`, `summary.md`, per-run logs) are stored outside the
repository in `~/CreatorStudio/workspace/exports/benchmarks/<run-id>/`.

| Run ID | Used for |
|---|---|
| `20261215T034255Z` | Render, audio and Remotion results (full run: 6 configurations × 3 runs) |
| `20261215T050649Z` | Local AI results (`--skip-renders --skip-remotion`) |
| `20261214T213039Z` | Excluded from the tables: heavy background load (a process at 223 % CPU), with up to 2.2× spread between repeat runs. Used only to confirm the Remotion failure and as an extra AI data point. |

## 1. Summary

- **FFmpeg rendering works locally and is reliable.** All 18 renders passed
  every FFprobe check, and the three runs of each configuration produced
  byte-identical files. The machine renders slower than real time: a 30 s
  720p video takes about 43 s, and a 30 s 1080p video about 102 s.
- **Audio ducking works.** Under narration the music drops by at least
  8.1 dB, and it recovers fully between lines. There is no clipping (true
  peak −3.8 dBTP).
- **Small local AI models are usable for light tasks.** whisper.cpp
  `tiny.en` transcribed the narration 3–7× faster than real time, using
  175 MB, with no real recognition errors. Qwen2.5 0.5B generates 5–7.6
  tokens/s when the CPU is not throttled. When the machine is hot and
  swapping, that falls to 0.36 tokens/s.
- **Remotion does not run on this Mac.** Its bundled Chrome Headless Shell
  needs a macOS 13+ system function. With the installed Google Chrome 150
  instead, the render hung.
- **This Mac throttles itself hard.** macOS cut the CPU to 31–48 % of full
  speed within seconds of sustained load, and 7.2–7.5 GB of the 8 GB swap
  was in use throughout. The timings below are what this machine delivers in
  daily use, not best-case figures.
- **Docker limits were not measured.** Docker is deferred: Colima needs QEMU,
  which needs an LLVM source build on macOS 12. The detection code for
  container limits is written and tested, but it has not run inside a
  container.

## 2. Host hardware (detected by `system_info.py`)

| Item | Value |
|---|---|
| OS | macOS 12.7.6 (Monterey) |
| CPU | Intel Core i5-5350U @ 1.80 GHz, 2 physical cores, 4 logical CPUs, x86_64 |
| CPU features | AVX, AVX2, FMA, SSE4.2 |
| RAM | 8 GB |
| GPU | Intel HD Graphics 6000, 1536 MB shared memory, no CUDA |
| Disk (workspace volume) | 250.7 GB total, 76.3 GB free |
| Docker | CLI installed, no daemon running, so no CPU or memory limits to report |
| FFmpeg | 9.1 (Homebrew), built with `--enable-gpl --enable-version3`; libx264, h264_videotoolbox, aac, zoompan, xfade, sidechaincompress, alimiter, ebur128 |

### Machine condition during the tests

| Moment | Load (1 min) | Swap used | macOS CPU speed limit |
|---|---|---|---|
| Before render run | 3.7 | not recorded | not recorded (recording was added afterwards) |
| End of render run | – | 7.5 GB | **41 %** |
| Idle, between runs | 11.3 | 7.5 GB | **34 %** |
| AI run: wait ended | – | 7.3 GB | 93 % |
| AI run: start | 2.6 | 7.2 GB | **48 %** |
| AI run: end | 15.7 | 7.4 GB | **31 %** |

Load during the renders (1-minute load average before each run) ranged from
3.7 to 53. Background processes included System Information (45–85 % of one
core), Spotlight indexing, iCloud sync and VS Code. A CPU speed limit below
100 means macOS is slowing the processor down because of heat.

## 3. Rendering results (run `20261215T034255Z`)

Test video: three locally generated 1920×1080 images (gradient grid,
Mandelbrot, test pattern), 30.0 s at 30 fps. It has zoom-in, pan and zoom-out
motion, and fade and slide transitions. The audio is `say` narration mixed
over a generated chord track with sidechain ducking and a −2 dBFS limiter.
The output is H.264 High / AAC-LC 192 kb/s / 48 kHz stereo / yuv420p with
faststart.

| Configuration | Median time | Range (3 runs) | Speed (× real time) | CPU (100 % = 1 core) | Peak memory | File size | Identical runs | FFprobe checks |
|---|---|---|---|---|---|---|---|---|
| 720p x264 veryfast, CRF 23 | 43.3 s | 41.6–47.2 s | 0.69 | 260 % | 217 MB | 2.81 MB | yes | 7/7 |
| 720p x264 medium, CRF 23 | 97.4 s | 90.6–113.3 s | 0.31 | 260 % | 300 MB | 3.45 MB | yes | 7/7 |
| 1080p x264 veryfast, CRF 23 | 101.9 s | 101.5–101.9 s | 0.29 | 259 % | 423 MB | 4.52 MB | yes | 7/7 |
| 1080p x264 medium, CRF 23 | 195.1 s | 191.0–200.3 s | 0.15 | 266 % | 598 MB | 5.60 MB | yes | 7/7 |
| 720p VideoToolbox, 4 Mb/s | 37.6 s | 37.4–38.6 s | 0.80 | 152 % | 115 MB | 15.49 MB | yes | 7/7 |
| 1080p VideoToolbox, 8 Mb/s | 105.6 s | 95.3–149.2 s | 0.28 | 137 % | 174 MB | 30.99 MB | yes | 7/7 |

The FFprobe checks are H.264, the resolution, 30 fps, duration 30.0 s ±
0.1 s, yuv420p, AAC, and 48 kHz stereo.

The audio-only ducking stem rendered in 1.1 s with 13 MB peak memory.

**Observations**

- The medium preset takes about twice as long as veryfast. Its files are
  about 19 % smaller; put the other way, veryfast files are 23–24 % larger.
  At this length, veryfast is the better trade.
- VideoToolbox uses 42–47 % less CPU and half the memory or less, compared
  with x264 veryfast. At 720p it is 13 % faster. At the fixed bitrates used, its files
  are 5.5–7× larger.
- At 1080p, VideoToolbox is no faster than x264 veryfast, and it still used
  137 % CPU. *Inference:* the limit is the pan and zoom filtering (scaling
  each image up 2× and running `zoompan` per frame), not the encoder. This
  was not measured separately.
- *Derived* times for a 10-minute video, assuming linear scaling: 720p x264
  veryfast takes about 14.5 min, and 1080p x264 veryfast about 34.5 min.

### Reproducibility

The first full run showed different files across repeat runs. The video
streams were identical; only the last 0.18 s of audio differed (peak
difference −36.5 dBFS). The cause was the compressor and limiter flushing at
end-of-stream, which varied with thread timing. In 8 audio-only test runs the
old filter graph produced 4 different outputs. Padding the audio one second
past the timeline and trimming after the limiter produced 8 identical
outputs, matching the old graph's most common output. With that fix, all 18
renders in the reported run were byte-identical per configuration.

## 4. Audio mixing and ducking

| Check | Threshold | Result |
|---|---|---|
| Music lowered under narration | ≥ 6 dB | **Pass**: at least 8.09 dB |
| Music recovers between lines | within 2 dB of dry music | **Pass**: 0.0 dB difference |
| No clipping | true peak ≤ −1 dBTP | **Pass**: −3.8 dBTP |
| Integrated loudness | reported only | −16.8 LUFS |

Settings: `sidechaincompress` threshold 0.03, ratio 8, attack 20 ms,
release 400 ms; then `alimiter` at −2 dBFS. These are fixed in
`render.py` (`DUCKING`, `LIMIT_LINEAR`).

## 5. Local AI feasibility

Both tools were built from pinned source tags with `build_ai_tools.sh`
(llama.cpp v1.1.1, whisper.cpp v1.9.6, CPU only, `GGML_NATIVE=ON`). Homebrew
was not an option on macOS 12, where its dependencies need LLVM and Rust
source builds. The models are pinned by SHA-256 and stored in
`~/CreatorStudio/workspace/cache/models/`.

| Model | Size | Licence | Task | Result (run `20261215T050649Z`) | Peak memory |
|---|---|---|---|---|---|
| whisper.cpp `ggml-tiny.en` | 74 MB | MIT | Transcribe the 30 s narration, 4 threads | 4.3 s, **7.0× real time**; word accuracy 0.875 strict, 1.0 normalised | 176 MB |
| Qwen2.5 0.5B Instruct Q4_K_M | 469 MB | Apache-2.0 | `llama-bench` p128 / n64, 3 repetitions, 4 threads | prompt **22.3 tokens/s**, generation **5.0 tokens/s** | 488 MB |

The strict and normalised accuracy scores differ only in formatting: Whisper
writes "1" for "one" and "creator studio" for "CreatorStudio". The normalised
score treats those as matches.

The same tests in all three runs, showing how much machine condition matters:

| Run | Condition | Whisper speed | Qwen prompt | Qwen generation |
|---|---|---|---|---|
| `20261214T213039Z` | Busy machine, throttling not recorded | 2.9× | 44.5 tokens/s | 7.6 tokens/s |
| `20261215T034255Z` | Right after 18 renders; CPU limit 41 %, swap 7.5 GB | 3.2× | 13.5 tokens/s | **0.36 tokens/s** |
| `20261215T050649Z` | CPU limit 48 % → 31 %, swap 7.2 GB | 7.0× | 22.3 tokens/s | 5.0 tokens/s |

Generation speed depends on memory speed, so it collapses when the model
gets swapped out (*inference* from the swap figures).

**Not tested:** larger models (excluded by the brief), image or video
generation models, text-to-speech quality, and Apple Metal acceleration.
Metal was turned off in the build; the HD 6000 GPU is old and shares system
memory.

## 6. Remotion

### Compatibility (measured)

| Attempt | Result |
|---|---|
| Remotion 4.0.550, bundled Chrome Headless Shell 158 (mac-x64) | Fails to start: `dyld: Symbol not found: _kVTCompressionPropertyKey_ReferenceBufferCount ... VideoToolbox.framework`. That function is not in macOS 12. |
| Same, with `--browser-executable` set to the installed Google Chrome 150 | Remotion warns "Your macOS version is older than macOS 15 (Sequoia). Some features such as rendering may not work." The render then produced no output for more than 30 minutes and was stopped. |

Remotion cannot render on this host. A Linux container would avoid the macOS
problem, but Docker is not set up here, so this was not tested.

### Licensing (from remotion.dev/license and the licence FAQ, checked Dec 2026)

- Remotion uses its own source-available licence, not an OSI open-source
  licence.
- Free for individuals (commercial use included), for companies of up to 3
  people, and for non-profits.
- Companies of 4 or more people need a paid Company License: Creators
  $25/month per person; Automators $0.01 per render with a $100/month
  minimum; Enterprise from $500/month.
- The licence does not cover H.264/AAC codec patents.
- Client-side telemetry cannot be turned off.

## 7. Recommendations

| Workload | Where | Why |
|---|---|---|
| Video assembly, motion and transitions (FFmpeg) | **Local**, background worker, one job at a time | Works and is reproducible. 720p renders at 0.69× real time; 1080p at 0.29×. One render already uses about 260 % of the 400 % CPU, so running jobs in parallel would not help. |
| Draft and preview renders | **Local**, 720p x264 veryfast (or VideoToolbox on the macOS host) | Fastest options. VideoToolbox is not available inside a Linux Docker container. |
| Final 1080p renders | **Local**, x264 veryfast, CRF 23, queued | About 34.5 min per 10-minute video (*derived*). The medium preset doubles the time for about 20 % smaller files. |
| Narration and music mixing, ducking, loudness checks | **Local** | About 1 s and 13 MB for 30 s of audio. |
| Transcription and captions | **Local**, whisper.cpp `tiny.en` | 3–7× real time, 176 MB, accurate on clear narration. |
| Short classification, tagging, keyword extraction | **Local**, optional, 0.5B model | 5–7.6 tokens/s when cool; unusable when hot or swapping. Keep outputs short. |
| Script writing, research summaries, longer text generation | **External** (free tier, with approval per AGENTS.md) | A 0.5B model is too weak and too slow; larger models are out of scope for this hardware. |
| Image and video generation | **External, or manual import** | No CUDA, an old shared-memory GPU, 8 GB RAM already in swap. Not benchmarked; the hardware rules it out. |
| Remotion composition | **Not now** | Does not run on macOS 12. Revisit only in a Linux container, or on a newer Mac. Changing the planned stack needs an ADR. |

### Settings applied

- Worker container `mem_limit` stays at **1 GB** (`compose.yaml`). The
  measured peak was 598 MB, for 1080p x264 medium on the macOS host.
- The worker image now installs FFmpeg (`infra/docker/python.Dockerfile`,
  `worker` target). Debian's FFmpeg is GPL-licensed with libx264. That is
  fine for local use; distributing the image brings GPL obligations.
- *Update (CS-005):* Docker was removed ([ADR-0005](../adr/0005-local-runtime.md)).
  The worker runs locally with Homebrew FFmpeg, which is also GPL-licensed, and
  has no memory limit; it runs one job at a time.

### Before relying on these numbers

1. Quit heavy apps, especially System Information, which used 45–85 % of one
   core throughout. Check why the Mac throttles to 30–50 % at moderate load,
   for example the fan or dust. Then rerun `scripts/benchmarks/run_all.sh`.
2. ~~When Docker is available, run the benchmark inside the worker container.~~
   Not needed: Docker was removed in CS-005 (ADR-0005).

## 8. Acceptance criteria

| Criterion | Status |
|---|---|
| Detect host CPU architecture, RAM, GPU and disk | Done (section 2) |
| Identify Docker CPU and memory limits | **Not done**: Docker is deferred. The cgroup v2 detection is implemented and unit-tested, but it has not run in a container. *Closed in CS-005: Docker removed (ADR-0005).* |
| Integrate FFmpeg into the media worker environment | Done on the host (Homebrew FFmpeg 9.1). Worker image updated, **but the Docker build is untested**. |
| Evaluate Remotion compatibility and licensing | Done: incompatible with macOS 12; licence summarised (section 6) |
| 30 s sample video from 3 generated images with pan, zoom and transitions | Done |
| Narration plus background track; validate ducking | Done (section 4) |
| 720p and 1080p H.264/AAC, validated with FFprobe | Done: 6 configurations, all 7/7 |
| Measure CPU, peak memory, render time, file size | Done (section 3) |
| Lightweight local AI feasibility without large models | Done (section 5) |
| Generated media not committed | Done: all output goes to `~/CreatorStudio/workspace/` |

## 9. Known limitations

- The timings come from a throttled, swapping machine with background load.
  They are what this Mac delivers in practice, not its best case. The render
  run did not yet record the CPU speed limit; later runs do.
- Peak memory is the maximum resident set size that `/usr/bin/time` reports
  for the measured command. For Remotion it would have covered only the Node
  process, not Chrome.
- The VideoToolbox runs used fixed bitrates, so their file sizes are not
  quality-matched against x264 CRF 23. Visual quality was not assessed.
- One content type only (still images with motion). Real footage or text
  overlays may render at different speeds. FFmpeg 9.1 from Homebrew has no
  `drawtext`.
