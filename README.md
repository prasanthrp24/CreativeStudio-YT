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
- **Docker-first:** Enable consistent and portable application deployment.
- **Provider-independent:** Support interchangeable AI models and service providers.
- **Skill-based:** Integrate reusable AI agent skills

## Getting Started

> Status: foundation (CS-002 to CS-004). Projects, a durable job queue and a sample render job work; studio
> features (research, script, storyboard, timeline) are not implemented yet. The services have been tested
> running directly on macOS; the Docker Compose setup is written but **not yet tested**. To run without Docker,
> see [local-setup.md §6](docs/development/local-setup.md#6-running-without-docker-fallback).

Requires Docker with the Compose plugin (on macOS 12, use Colima). Full instructions: [docs/development/local-setup.md](docs/development/local-setup.md).

```sh
cp .env.example .env          # optional
docker compose up --build
```

| Service | URL | Role |
|---|---|---|
| web | http://localhost:3000 | React UI (nginx), proxies `/api` to the API |
| api | http://localhost:8000 (docs: `/docs`) | FastAPI backend |
| worker | — | Runs background jobs one at a time (needs FFmpeg) |

Persistent data lives in `~/CreatorStudio/workspace` by default (`CS_HOST_WORKSPACE_DIR`), including the
SQLite database in `db/`. Apply migrations with `python -m creatorstudio_core.db upgrade` (Compose runs this
in its `migrate` service).

API so far (details at `/docs`):

| Endpoint | Purpose |
|---|---|
| `GET /health` | Status of the API, workspace and database |
| `POST /projects`, `GET /projects`, `GET /projects/{id}` | Create and list projects |
| `POST /projects/{id}/render` | Queue a render (202 + job). Only the `sample-720p` test clip for now |
| `GET /jobs/{id}` | Job state, progress, attempts, error and result |
| `POST /jobs/{id}/cancel` | Cancel a queued or running job |

Background jobs: [ADR-0004](docs/adr/0004-job-queue.md).

Run tests with `make test` and the acceptance check with `make smoke`.

## Repository Structure

```
apps/web/            React + TypeScript + Vite UI
apps/api/            FastAPI application
apps/worker/         Background worker: job loop and handlers (FFmpeg helpers for now)
packages/core/       Shared settings, logging, workspace, database (SQLAlchemy, Alembic) and job queue
packages/providers/  AI and research provider adapters (planned)
packages/media/      FFmpeg and timeline rendering (planned)
skills/              Reviewed agent skill manifests (planned)
infra/               Dockerfiles and nginx config
requirements/        Pinned Python dependencies
tests/               Python unit tests and Compose smoke test
docs/                Architecture (ADD), ADRs, development guides
compose.yaml         Local stack
```
