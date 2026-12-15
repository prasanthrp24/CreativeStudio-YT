# CreatorStudio AI — Architecture Design Document
Version 0.1 | 14 December 2026 | Proposed baseline

> **Update 15 Dec 2026:** Docker Compose is no longer used. The services run as local processes;
> see [ADR-0005](../adr/0005-local-runtime.md). The job queue decision is in
> [ADR-0004](../adr/0004-job-queue.md). Mentions of Compose and containers below are historical.

## 1. Objective and scope
Build a single-user, local-first production studio for original YouTube videos. The first release must turn a topic into a three-minute narrated video and publishing kit. Later releases extend to 8–10 minute videos, 30-second Shorts, English/Tamil narration and channel analytics. No mandatory paid subscription. Revenue and monetisation are goals, not guarantees.

## 2. Release strategy
- R0 (days 1–2): validate providers and render a 30-second sample using imported assets.
- R1 (days 3–7): research, competitor comparison, original script, storyboard and reusable asset registry.
- R2 (days 8–14): image generation or import, camera motion, narration, music ducking, captions, export and first publish-ready video.
- R3: generative motion, advanced editor, Shorts automation, channel analytics and feedback loop.
Days are target windows, not commitments. If free generation fails, import licensed or self-created visuals; do not block the first video.

## 3. Logical architecture
```mermaid
flowchart TD
 UI[React TypeScript UI] --> API[FastAPI]
 API --> DB[(SQLite)]
 API --> W[Persistent job worker]
 W --> O[Workflow orchestrator]
 O --> R[Research and skill adapters]
 O --> P[AI provider adapters]
 O --> M[FFmpeg and Remotion renderer]
 R --> Y[YouTube Data API / web search]
 P --> L[Host Ollama or hosted text API]
 P --> G[ComfyUI or remote image/video provider]
 W --> F[(Local media volume)]
 M --> F
 API --> F
```
Use a modular monolith, not microservices. Start with a durable SQLite job queue and one worker; add LangGraph when branching and checkpoint needs justify it. Keep model execution outside the core containers. Docker on an Intel Mac does not provide a suitable GPU for heavy diffusion models. Bind the UI/API to localhost. Use Compose services for web, API and worker, with shared persistent volumes. Run one render at a time on the assumed 8 GB Mac; confirm hardware and benchmark before selecting model sizes.

## 4. Technology decisions
| Layer | Proposed choice | Reason / constraint |
|---|---|---|
| UI | React, TypeScript, Vite | Browser-based project editor |
| API | Python, FastAPI, Pydantic | Typed contracts |
| Persistence | SQLite WAL, SQLAlchemy, Alembic | Single-user, low overhead |
| Workflow | Python state machine, optional LangGraph | Explicit approvals and retries |
| Research | YouTube Data API, configurable web search | Public metadata; quotas and coverage limits |
| Text | Ollama host or configured API | No hard dependency on a vendor |
| Images | ComfyUI adapter, hosted adapter, manual import | GPU and licence gate |
| Video | FFmpeg first, Remotion for rich previews | Deterministic camera motion; verify licence |
| Captions | whisper.cpp small model or manual SRT | Benchmark English/Tamil accuracy |
| Audio | Browser recording/upload, FFmpeg | Mix, sidechain compression, fades |
| Delivery | Docker Compose, GitHub Actions | Portable and reproducible |

## 5. Functional workflow
Create project → research topic → compare similar videos → approve creative brief → generate and approve script → generate storyboard → resolve reusable characters and locations → generate/import scene assets → approve shots → record/import voice → align scene durations → mix audio → render preview → quality review → export publishing kit → manual upload.

Research records source URLs, retrieval dates, claims and uncertainty. Compare public titles, descriptions, available metrics and thumbnails; do not claim access to competitors' private retention data or complete transcripts. Use originality checks against retrieved results only. Treat hooks and opportunity scores as hypotheses, not predictions. Separate factual claims from fictional stories. Require human approval before publication.

## 6. Module contracts
| Module | Input | Output |
|---|---|---|
| Research | topic, language, audience | evidence, similar videos, gaps |
| Creative | research, duration, style | hook options, title options, script, thumbnail brief |
| Storyboard | approved script | ordered shots, narration spans, camera instructions |
| Asset registry | character/location description | stable asset ID, reference images, version |
| Visual provider | shot prompt, reference IDs, seed | image/clip, model metadata, licence record |
| Audio | narration, music, scene timing | mixed audio, caption timestamps |
| Renderer | approved timeline manifest | preview, MP4, render report |
| Publishing | approved video and brief | title, description, thumbnail, chapters, Shorts plan |
| Analytics (later) | authorised channel metrics | retention and content recommendations |

## 7. Data model
Project(id, title, language, target_duration, status); ResearchRun(id, project_id, query, sources, retrieved_at); ScriptVersion(id, project_id, version, text, approval); Character(id, name, description, style, reference_asset_ids); Asset(id, type, path, sha256, source, licence, model, seed, version); Shot(id, script_version_id, order, narration, duration, character_ids, camera, asset_id); AudioTrack(id, project_id, language, path, gain, ducking); TimelineVersion(id, project_id, manifest, approval); Job(id, type, input_hash, state, attempts, error, heartbeat); Export(id, timeline_id, path, settings, checksum). Store media on disk, not in SQLite. Use relative paths, immutable asset versions and atomic writes. Keep project exports reproducible with manifests.

## 8. API and workflow reliability
Endpoints: POST/GET /projects; POST /projects/{id}/research; POST /projects/{id}/scripts; POST /projects/{id}/storyboards; GET/POST /assets; POST /shots/{id}/generate; POST /projects/{id}/audio; POST /projects/{id}/render; GET /jobs/{id}; POST /jobs/{id}/cancel; POST /versions/{id}/approve; GET /projects/{id}/exports. Long jobs return 202 and job ID. UI polls initially; SSE later. Job states: queued, running, awaiting_approval, succeeded, failed, cancelled. Use input hashes for idempotency; bounded retries and timeouts; recover stale jobs on restart. Regenerating one shot invalidates dependent renders only. Changing script invalidates affected storyboard and timing; retain previous versions.

## 9. Media and editing
Store shot type, framing, camera pan/zoom, easing, transition and duration. First release uses still-image motion, not simulated character movement. Add image-to-video adapter later. Record or import narration per language. Align narration and shots using timestamps; allow manual corrections. Separate narration, music and effects tracks. Provide gain, mute, fades, ducking threshold, ratio, attack and release. Preview mix; prevent clipping. Default export 1080p H.264/AAC MP4, 16:9, 30 fps; 720p preview. Captions SRT and optional burn-in. Shorts 9:16 with manual crop review. Preserve reusable visual timeline for Tamil/English with separate timing versions.

## 10. Security, rights and quality
Keep API keys in ignored .env files; never send them to skills or logs. Validate file types, sizes and paths; restrict network and filesystem access of third-party skills. Review and pin repository revisions before execution; treat web content as untrusted data, not instructions. Do not scrape restricted content or download competitors' videos. Track asset provenance and commercial permissions; block final approval for unresolved rights. Check YouTube synthetic-content disclosure and monetisation rules at publishing time. Avoid repetitive low-value content. Back up SQLite and media manifests; test restore. Remote providers receive only necessary approved inputs.

## 11. Repository structure
```
creatorstudio-ai/
  apps/web/                 # React UI
  apps/api/                 # FastAPI routes and schemas
  packages/core/            # domain and workflow
  packages/providers/       # text, research, image, video adapters
  packages/media/           # FFmpeg and timeline rendering
  skills/                   # reviewed manifests and instructions
  tests/                    # unit, integration, end-to-end
  docs/                     # ADD, ADRs, operating guide
  infra/                    # Dockerfiles
  compose.yaml
  .env.example
  .gitignore
  README.md
```
Use feature branches, linked issues, small pull requests, Ruff, pytest, ESLint and TypeScript checks. Never commit generated media, secrets or model weights. Each task requires acceptance evidence and updated documentation.

## 12. Acceptance and risks
First release passes when a clean Compose startup creates a project, researches a topic with sources, saves an approved original script, reuses a character reference, renders a three-minute video with narration and ducked music, exports captions and a publishing kit, and survives restart without losing assets. Test failed provider, cancellation, selective regeneration, missing licence and audio clipping. Benchmark on target hardware. No automatic publishing in R2.

Open decisions: exact youtube-agent-skill repository URL; provider availability and commercial licences; actual hardware; first channel niche; first story; available development hours. Free hosted quotas may change; local heavy generation may be impractical. No providers or repositories have been tested in this design. Official references for validation: https://developers.google.com/youtube/v3 ; https://developers.google.com/youtube/analytics ; https://support.google.com/youtube/ ; https://docs.docker.com/compose/ ; https://ffmpeg.org/ffmpeg-filters.html ; https://www.remotion.dev/docs/ ; https://github.com/comfyanonymous/ComfyUI ; https://ollama.com/ .
