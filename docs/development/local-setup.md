# Local development setup

How to run CreatorStudio AI on your machine. Everything runs in Docker; you
don't need Python or Node installed on the host.

Target machine: Intel Mac, 8 GB RAM, macOS 12 Monterey or later.

## 1. Prerequisites

| Tool | Why | Install |
|---|---|---|
| Docker CLI + Compose plugin | Build and run the containers | `brew install docker docker-compose` |
| Colima | Free, open-source Docker runtime (Docker Desktop no longer supports macOS 12) | `brew install colima` |
| make, curl | Shortcuts and smoke test | Included with macOS / Xcode CLT |

Tell the Docker CLI where the Compose plugin is (once):

```sh
mkdir -p ~/.docker/cli-plugins
ln -sfn "$(brew --prefix)/opt/docker-compose/bin/docker-compose" ~/.docker/cli-plugins/docker-compose
docker compose version
```

If you previously had Docker Desktop, remove `"credsStore": "desktop"` and
`"currentContext": "desktop-linux"` from `~/.docker/config.json`.

### Start Colima

Give the VM about 3 GB so macOS keeps enough memory:

```sh
colima start --cpu 2 --memory 3 --disk 30
docker info --format '{{.Name}} {{.NCPU}} CPUs {{.MemTotal}} bytes'
```

Colima mounts your home folder into the VM, so the default workspace
(`~/CreatorStudio/workspace`) works without extra settings. Stop the VM when
you're done with `colima stop` to free memory.

## 2. Configure

```sh
cp .env.example .env     # optional; defaults work without it
```

| Variable | Default | Meaning |
|---|---|---|
| `CS_ENVIRONMENT` | `development` | `development`, `test` or `production` |
| `CS_LOG_LEVEL` | `INFO` | Log level for API and worker |
| `CS_HOST_WORKSPACE_DIR` | `~/CreatorStudio/workspace` | Host folder for projects and media. Keep it outside iCloud Drive. |
| `CS_HOST_WEB_PORT` | `3000` | Web UI port on 127.0.0.1 |
| `CS_HOST_API_PORT` | `8000` | API port on 127.0.0.1 |
| `CS_WORKER_HEARTBEAT_INTERVAL_SECONDS` | `10` | How often the worker writes its heartbeat |
| `CS_WORKER_HEARTBEAT_MAX_AGE_SECONDS` | `30` | Worker is unhealthy if its heartbeat is older |

Never put API keys in `.env.example`. `.env` is git-ignored.

## 3. Start

```sh
docker compose up --build        # or: make up   (runs in the background)
```

The first build downloads base images and dependencies and can take several
minutes on an older Mac. Later builds are cached.

| What | URL |
|---|---|
| Web UI | http://localhost:3000 |
| API | http://localhost:8000 |
| API docs (Swagger UI) | http://localhost:8000/docs |
| API health | http://localhost:8000/health |

The landing page shows **Backend connected** when the UI can reach the API.

Useful commands:

```sh
docker compose ps                # status and health of each service
docker compose logs -f api       # JSON logs (api, worker or web)
docker compose restart           # restart containers, keep workspace
docker compose down              # remove containers, keep workspace
```

## 4. Test

```sh
make test      # Python: ruff + pytest. Web: tsc + eslint + prettier + vitest. All in containers.
make smoke     # Acceptance checks against the running stack (health, docs, proxy, persistence)
```

`make smoke` restarts and recreates the containers to prove workspace files
survive.

## 5. Frontend hot reload (optional)

```sh
make dev       # docker compose -f compose.yaml -f compose.dev.yaml up --build
```

Runs the Vite dev server on port 3000 instead of nginx. It uses about 300 MB
more memory. Edits under `apps/web/src` reload in the browser within about a second.

## 6. Running without Docker (fallback)

If Docker isn't available, you can run the checks and services directly. You need
Python 3.12+ and Node 22+. Keep the virtual environment outside iCloud Drive.

```sh
python3.13 -m venv ~/.venvs/creatorstudio
# Pinned third-party packages first, then the project's own packages
~/.venvs/creatorstudio/bin/pip install --require-hashes -r requirements/runtime.lock -r requirements/dev.lock
~/.venvs/creatorstudio/bin/pip install --no-deps -e packages/core -e apps/api -e apps/worker
~/.venvs/creatorstudio/bin/ruff check . && ~/.venvs/creatorstudio/bin/pytest
(cd apps/web && npm ci && npm run check)

# Database: create or update it (needed once, and after every pull that adds a migration)
CS_WORKSPACE_DIR=~/CreatorStudio/workspace ~/.venvs/creatorstudio/bin/python -m creatorstudio_core.db upgrade

# Services (three terminals); the workspace path is up to you
CS_WORKSPACE_DIR=~/CreatorStudio/workspace ~/.venvs/creatorstudio/bin/python -m creatorstudio_api
CS_WORKSPACE_DIR=~/CreatorStudio/workspace ~/.venvs/creatorstudio/bin/python -m creatorstudio_worker
(cd apps/web && npm run dev)     # http://localhost:3000, proxies /api to :8000
```

The API and worker refuse to start if the database is not migrated, and say so
in their log (`database_not_ready`). Check with
`python -m creatorstudio_core.db check`. The worker needs `ffmpeg` and
`ffprobe` on `PATH` (`brew install ffmpeg`) or set `CS_FFMPEG_PATH` /
`CS_FFPROBE_PATH`.

### Try the job queue

```sh
P=$(curl -s -X POST localhost:8000/projects -H 'content-type: application/json' \
      -d '{"title": "First project"}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
J=$(curl -s -X POST localhost:8000/projects/$P/render -H 'content-type: application/json' \
      -d '{"duration_seconds": 5}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
curl -s localhost:8000/jobs/$J          # queued -> running (progress) -> succeeded
curl -s -X POST localhost:8000/jobs/$J/cancel   # cancel it instead
```

The clip is saved to `workspace/projects/<project>/exports/sample-<job>.mp4` and
recorded in the `assets` table. Interactive API docs: http://localhost:8000/docs

## 7. Updating dependencies

```sh
make lock-python   # after changing requirements/*.in (keep pyproject.toml files in sync)
                   # uses uv from PATH if present (pip install uv), else a container;
                   # UPGRADE=1 make lock-python moves every pin to the latest
make lock-web      # after changing apps/web/package.json
```

## 8. Workspace

The API and worker mount `CS_HOST_WORKSPACE_DIR` at `/workspace`:

```
projects/  assets/  exports/  cache/  db/  logs/  .runtime/
```

`db/creatorstudio.sqlite3` is the SQLite database (WAL mode, so you'll also see
`-wal` and `-shm` files). Stop the API and worker before copying it for a backup.

Deleting containers or images never removes it. See
[ADR-0003](../adr/0003-local-workspace-storage.md).

## 9. Troubleshooting

| Symptom | Fix |
|---|---|
| `docker: unknown command: docker compose` | Re-create the plugin link in section 1. |
| `Cannot connect to the Docker daemon` | `colima start` |
| `error getting credentials` / `docker-credential-desktop` not found | Remove `credsStore` from `~/.docker/config.json`. |
| Port 3000 or 8000 already in use (e.g. another Vite app) | Set `CS_HOST_WEB_PORT` / `CS_HOST_API_PORT` in `.env`, or stop the other app. Check with `lsof -nP -iTCP:3000 -sTCP:LISTEN`. |
| UI shows "Backend unreachable" | `docker compose ps`; check `docker compose logs api`. |
| UI shows "Backend degraded" | The API can't write to the workspace. Check the folder exists and Colima mounts it writable. |
| Builds are very slow or the Mac swaps | `colima stop`, then `colima start --memory 3`; close other apps; build one service at a time (`docker compose build api`). |

## Known limitations

- **The Docker setup has not been tested yet.** `compose.yaml` and the Dockerfiles are written, but no
  Docker runtime was available on the development Mac (macOS 12; Colima needs QEMU, which Homebrew
  must build from source). For now, run the services directly (section 6). Before relying on Docker,
  run `docker compose up --build` and `make smoke`.
- No database, job queue, AI models or business features yet (later tasks).
- The worker only writes a heartbeat; it processes no jobs.
- Not tested on Apple Silicon, Linux or Windows.
- The repository itself is in iCloud Drive. Generated files (`node_modules`,
  caches) are created only inside containers, but consider moving the repository
  out of iCloud too.
