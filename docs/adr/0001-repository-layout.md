# ADR-0001: Repository layout and Python service images

- Status: Accepted. Docker parts superseded by [ADR-0005](0005-local-runtime.md)
- Date: 2026-12-14
- Task: CS-002

## Context

AGENTS.md requires a modular monolith. ADD §11 proposes `apps/`, `packages/`,
`skills/`, `tests/`, `docs/` and `infra/`, but does not place the background
worker. The API and worker share configuration, logging and (later) domain code.
The target machine is an Intel Mac with 8 GB RAM, so image count and size matter.

## Decision

- Follow ADD §11. Add `apps/worker/` for the worker.
- Shared Python code lives in installable packages under `packages/`
  (`packages/core` now: settings, JSON logging, workspace paths). Apps depend on
  packages; packages never import apps.
- ~~The API and worker run from one Python image (`infra/docker/python.Dockerfile`).
  Dockerfiles live in `infra/docker/`.~~ Removed by ADR-0005: the API and worker
  run as local processes from one virtual environment.
- Third-party Python dependencies are pinned with hashes in `requirements/*.lock`,
  generated with uv by `make lock-python`. The web app uses `package-lock.json`.
- Python unit tests live in `tests/unit/`; frontend tests sit next to their source
  (Vitest convention); the end-to-end script is `tests/e2e/smoke.sh` (ADR-0005).

## Consequences

- One image to build and store for two services; shared code has one home.
- The worker image includes FastAPI, which it doesn't use (a few MB). Split the
  image later if the worker gains heavy dependencies (e.g. FFmpeg).
- Runtime dependencies are listed in both `pyproject.toml` files and
  `requirements/runtime.in`; these must be kept in sync by hand.
