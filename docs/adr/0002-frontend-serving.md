# ADR-0002: Serve the web UI with nginx and proxy the API

- Status: Superseded by [ADR-0005](0005-local-runtime.md) (no Docker; the Vite dev server serves the UI)
- Date: 2026-12-14
- Task: CS-002

## Context

The web UI must be reachable at http://localhost:3000 and talk to the API at
http://localhost:8000. Options: run the Vite dev server in the container, or
serve a production build. Memory on the target Mac is tight (8 GB).

## Decision

- By default, the `web` container serves the Vite production build with
  `nginx-unprivileged` on port 3000 (about 10 MB of RAM).
- nginx proxies `/api/*` to `http://api:8000/*`. The browser calls `/api/health`,
  so the UI and API share one origin and **no CORS configuration** is needed.
- The API is still published directly on port 8000 for `/docs` and tools.
- `compose.dev.yaml` is an opt-in override that runs the Vite dev server with hot
  reload (and the same `/api` proxy). File watching uses polling because change
  events don't cross the macOS-to-VM mount.

## Consequences

- UI code changes need `docker compose up --build web` (or the dev override).
- If the API is later reached from another origin, CORS must be added then.
