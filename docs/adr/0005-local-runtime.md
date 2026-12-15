# ADR-0005: Run locally only, without Docker

- Status: Accepted
- Date: 2026-12-15
- Task: CS-005
- Supersedes: [ADR-0002](0002-frontend-serving.md); the Docker parts of
  [ADR-0001](0001-repository-layout.md), [ADR-0003](0003-local-workspace-storage.md)
  and [ADR-0004](0004-job-queue.md)

## Context

`AGENTS.md` §3 and the architecture document (ADD §3, §4) planned Docker Compose
for running the web UI, API and worker. On the development Mac (Intel, macOS 12,
8 GB RAM):

- Docker Desktop no longer supports macOS 12. Colima needs QEMU, which Homebrew
  must build from source together with LLVM, so no Docker runtime was ever
  started (CS-002, CS-003).
- Every service has run and been tested directly on macOS since CS-002. That
  includes FFmpeg rendering, whisper.cpp and llama.cpp (CS-003) and the job
  queue with real FFmpeg renders (CS-004).
- The Compose files and Dockerfiles were therefore a second setup that was never
  tested. A Linux container also can't use VideoToolbox, the fastest 720p encoder
  measured in CS-003.

The user decided on 2026-12-15: "let us not have docker in picture, if
everything can run in local."

## Decision

- Run the API, worker and web UI as local processes. `make dev`
  (`scripts/dev.sh`):
  - runs the database migration;
  - starts all three on 127.0.0.1;
  - writes logs to `<workspace>/logs/`;
  - stops all three on Ctrl+C or when one of them crashes.
- Python runs from a virtual environment outside iCloud
  (`~/.venvs/creatorstudio`), installed from the hashed lock files
  (`make setup`). FFmpeg comes from Homebrew.
- The web UI is served by the Vite dev server on port 3100. It proxies `/api` to
  the API, so there is still one origin and no CORS. There is no nginx and no
  production build serving for now.
- `make status` replaces container health checks. `make smoke` runs the
  end-to-end checks against the local services. `make test` runs lint and tests
  directly.
- The workspace defaults to `~/CreatorStudio/workspace` (setting
  `CS_WORKSPACE_DIR`) rather than a container path.
- Removed: `compose.yaml`, `compose.dev.yaml`, `infra/docker/`, `infra/nginx/`,
  `.dockerignore` files, `tests/e2e/compose_smoke.sh`. They remain in git
  history (commit `40349a2` and earlier) if containers are needed later.

## Consequences

- One setup to maintain and test, which matches what was actually verified.
- No process isolation or per-service memory limits. The worker already runs
  one job at a time, the safe level from CS-003.
- Setup depends on the host: Python 3.12+, Node 22+ and FFmpeg must be installed
  (`make setup` checks and explains). Other machines need the same.
- The SQLite-on-bind-mount risk noted in ADR-0004 no longer applies.
- `AGENTS.md` §3 and §9 were updated. ADD §3, §4 and §11 still mention Compose
  and carry a note pointing here.
- Revisit if the app must run on a server or on several machines, or if
  untrusted tools need sandboxing.
