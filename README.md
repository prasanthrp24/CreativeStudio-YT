# CreativeStudio-YT

**Research. Create. Produce. Grow.**

CreatorStudio AI is a local-first, AI-powered content intelligence and video production platform designed to simplify the end-to-end YouTube content creation lifecycle.

The platform combines agentic AI, content research, storytelling, character generation, cinematic visuals, animation and video editing into a unified application.

## Product Vision

Enable independent content creators to produce high-quality, original and engaging videos with minimal manual effort and production cost.

## Product Objectives

- Reduce content research and video production time.
- Identify content opportunities through evidence-based research.
- Improve audience engagement and retention.
- Generate consistent and reusable characters and visual assets.
- Enable full-length video production without professional editing expertise.
- Support channel growth and monetisation readiness.
- Minimise dependency on paid tools and subscriptions.

## Core Capabilities

| Module | Capabilities |
|---|---|
| Content Intelligence | Topic research, trend analysis, competitor analysis and content gap identification |
| Creative Strategy | Hooks, titles, thumbnail recommendations and audience retention strategies |
| Story Studio | Original stories, narration, dialogues and script generation |
| Character Studio | Character generation, reference management and reuse |
| Asset Library | Characters, locations, images, music and sound effects |
| AI Director | Storyboards, camera angles, lighting and scene composition |
| Video Studio | Image generation, animation, transitions and video assembly |
| Audio Studio | Voice-over, background music, sound effects and automatic audio ducking |
| Video Editor | Timeline editing, scene regeneration, subtitles and preview |
| Publishing Studio | Thumbnails, descriptions, chapters, Shorts and SEO recommendations |
| Growth Intelligence | Channel analytics, performance insights and monetisation tracking |

## End-to-End Workflow

```mermaid
flowchart TD
    A[Topic Discovery] --> B[Content Research]
    B --> C[Competitor and Similarity Analysis]
    C --> D[Creative Strategy]
    D --> E[Story and Script Generation]
    E --> F{Script Approval}
    F -->|Revise| E
    F -->|Approve| G[Character and Asset Selection]
    G --> H[Storyboard Generation]
    H --> I[Scene Image Generation]
    I --> J[Animation and Video Assembly]
    J --> K[Voice-over and Audio Mixing]
    K --> L[Preview and Editing]
    L --> M{Final Approval}
    M -->|Revise| L
    M -->|Approve| N[Video Export and Publishing Kit]
    N --> O[Channel Performance Analysis]
    O --> A
```

## Architecture Principles

- **Local-first:** Store projects, generated content and media assets locally by default.
- **Local processes:** Run the web UI, API and worker directly on the machine with one command (`make dev`); no Docker (ADR-0005).
- **Provider-independent:** Support interchangeable AI models and service providers.
- **Skill-based:** Integrate reusable AI agent skills

## Getting Started

> Status: CS-002 to CS-007. Projects, a durable job queue, a sample render job, research/text AI providers and
> YouTube topic research with local AI insights work; other studio
> features (script, storyboard, timeline) are not implemented yet. Everything runs locally, without
> Docker ([ADR-0005](docs/adr/0005-local-runtime.md)).

Requires Python 3.12+, Node 22+ and FFmpeg (`brew install python@3.13 node@22 ffmpeg`). Full instructions:
[docs/development/local-setup.md](docs/development/local-setup.md).

```sh
make setup     # once: Python environment (~/.venvs/creatorstudio) and web packages
make dev       # database migration, then API, worker and web UI; Ctrl+C stops all
```

| Service | URL | Role |
|---|---|---|
| web | http://localhost:3100 | React UI (Vite), proxies `/api` to the API |
| api | http://localhost:8000 (docs: `/docs`) | FastAPI backend |
| worker | — | Runs background jobs one at a time (needs FFmpeg) |

Data lives in `~/CreatorStudio/workspace` by default (`CS_WORKSPACE_DIR`), including the SQLite database in
`db/` and logs in `logs/`.

Run tests with `make test`, check the services with `make status`, and run the end-to-end check with
`make smoke`.

API so far (details at `/docs`):

| Endpoint | Purpose |
|---|---|
| `GET /health` | Status of the API, workspace and database |
| `POST /projects`, `GET /projects`, `GET /projects/{id}` | Create and list projects |
| `POST /projects/{id}/render` | Queue a render (202 + job). Only the `sample-720p` test clip for now |
| `GET /jobs/{id}` | Job state, progress, attempts, error and result |
| `POST /jobs/{id}/cancel` | Cancel a queued or running job |
| `GET /research/status` | Is YouTube research set up; quota used today |
| `POST /projects/{id}/research`, `GET /projects/{id}/research` | Research a topic (background job) and list results |
| `POST /research/{id}/insights` | Regenerate AI insights for a run (no YouTube quota) |

Background jobs: [ADR-0004](docs/adr/0004-job-queue.md).

Providers ([ADR-0006](docs/adr/0006-providers.md)): YouTube Data API (public metadata, with quota tracking and
cache) and any OpenAI-compatible text AI, by default a local `llama-server` (`make text-model`, `make text-server`).
Calls that leave the machine are off until `CS_ALLOW_EXTERNAL_PROVIDERS=true`. Check them with
`make providers-check`.

## Repository Structure

```
apps/web/            React + TypeScript + Vite UI
apps/api/            FastAPI application
apps/worker/         Background worker: job loop and handlers (FFmpeg helpers for now)
packages/core/       Shared settings, logging, workspace, database (SQLAlchemy, Alembic) and job queue
packages/providers/  Research (YouTube) and text AI provider adapters
packages/media/      FFmpeg and timeline rendering (planned)
skills/              Reviewed agent skill manifests (planned)
requirements/        Pinned Python dependencies
tests/               Python unit tests and the local smoke test (tests/e2e/smoke.sh)
docs/                Architecture (ADD), ADRs, development guides
scripts/             dev.sh (run everything), status.sh, text-model.sh, text-server.sh, lock-python.sh, benchmarks/
Makefile             setup, dev, status, test, smoke, text-server, providers-check
```
