# Local development setup

How to run CreatorStudio AI on your Mac. Everything runs as local processes;
there is no Docker ([ADR-0005](../adr/0005-local-runtime.md)).

Tested on: Intel Mac, 8 GB RAM, macOS 12 Monterey.

## 1. Prerequisites

| Tool | Why | Install |
|---|---|---|
| Python 3.12+ (3.13 used) | API and worker | `brew install python@3.13` |
| Node 22+ | Web UI (Vite) | `brew install node@22` |
| FFmpeg + FFprobe | Render jobs | `brew install ffmpeg` |
| make, curl, lsof | Commands and checks | Included with macOS / Xcode Command Line Tools |

On macOS 12, Homebrew builds many packages from source, so FFmpeg can take
several hours to install the first time.

## 2. Install (once)

```sh
make setup
```

This:

- creates the Python environment at `~/.venvs/creatorstudio`, outside iCloud
  Drive (override with `VENV=...`);
- installs the pinned, hash-checked packages from `requirements/*.lock`, then the
  project's own packages in editable mode;
- runs `npm ci` in `apps/web`.

## 3. Configure (optional)

```sh
cp .env.example .env
```

| Variable | Default | Meaning |
|---|---|---|
| `CS_WORKSPACE_DIR` | `~/CreatorStudio/workspace` | Projects, media, database and logs. Keep it outside iCloud Drive. |
| `CS_API_PORT` | `8000` | API port (127.0.0.1 only) |
| `CS_WEB_PORT` | `3100` | Web UI port (127.0.0.1 only) |
| `CS_LOG_LEVEL` | `INFO` | Log level for API and worker |
| `CS_JOB_*` | see `.env.example` | Job queue timing, retries |
| `CS_FFMPEG_PATH`, `CS_FFPROBE_PATH` | `ffmpeg`, `ffprobe` | Media tools |

Never put API keys in `.env.example`. `.env` is git-ignored.

## 4. Run

```sh
make dev
```

`make dev` runs `scripts/dev.sh`, which:

1. checks that the Python environment, web packages and FFmpeg are there, and
   that the ports are free. If another app holds a port, it tells you which one
   and stops; it never closes other apps;
2. creates or updates the database (`python -m creatorstudio_core.db upgrade`);
3. starts the API, worker and web UI, and waits until the API is healthy;
4. shows their logs, which are also saved to `<workspace>/logs/{api,worker,web}.log`;
5. stops all three when you press **Ctrl+C**, or when one of them crashes,
   showing that one's last log lines.

| What | URL |
|---|---|
| Web UI | http://localhost:3100 |
| API | http://localhost:8000 |
| API docs (Swagger UI) | http://localhost:8000/docs |
| API health | http://localhost:8000/health |

The landing page shows **Backend connected** when the UI can reach the API.

From another terminal:

```sh
make status    # is the API, worker and web UI up?
```

Running one service on its own (for debugging):

```sh
make migrate
~/.venvs/creatorstudio/bin/python -m creatorstudio_api       # API
~/.venvs/creatorstudio/bin/python -m creatorstudio_worker    # worker
(cd apps/web && npm run dev)                                  # web UI on 3100
```

The API and worker refuse to start if the database isn't migrated. They log
`database_not_ready`; fix it with `make migrate`.

### Try the job queue

```sh
P=$(curl -s -X POST localhost:8000/projects -H 'content-type: application/json' \
      -d '{"title": "First project"}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
J=$(curl -s -X POST localhost:8000/projects/$P/render -H 'content-type: application/json' \
      -d '{"duration_seconds": 5}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
curl -s localhost:8000/jobs/$J                   # queued -> running (progress) -> succeeded
curl -s -X POST localhost:8000/jobs/$J/cancel    # cancel it instead
```

The clip is saved to `<workspace>/projects/<project>/exports/sample-<job>.mp4`
and recorded in the `assets` table.

## 5. Test

```sh
make test      # Python: ruff + pytest. Web: tsc + eslint + prettier + vitest.
make smoke     # End-to-end checks against the running services (start make dev first)
```

`make smoke` creates a project called "Smoke test <time>" and renders a 2-second
clip in your workspace (there is no delete endpoint yet). To keep your real
workspace clean, run both with a scratch workspace:
`CS_WORKSPACE_DIR=/tmp/cs-smoke make dev`, then the same for `make smoke`.

## 6. Updating dependencies

```sh
make lock-python   # after changing requirements/*.in (keep pyproject.toml files in sync)
                   # needs uv: ~/.venvs/creatorstudio/bin/pip install uv
                   # UPGRADE=1 make lock-python moves every pin to the latest
make lock-web      # after changing apps/web/package.json
make setup         # install the new versions
```

## 7. Workspace

```
projects/  assets/  exports/  cache/  db/  logs/  .runtime/
```

- `db/creatorstudio.sqlite3` is the SQLite database (WAL mode, so you'll also
  see `-wal` and `-shm` files). Stop the services before copying it for a backup.
- `logs/` has the service logs from `make dev`.
- `.runtime/` has the worker heartbeat and the list of running FFmpeg processes.

See [ADR-0003](../adr/0003-local-workspace-storage.md).

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| `port 8000 is in use by ...` | Another program holds the port. Stop it, or set `CS_API_PORT` / `CS_WEB_PORT` in `.env`. |
| `Python environment not found` / `Web packages missing` | `make setup` |
| UI shows "Backend unreachable" | Is `make dev` running? Check `make status` and `<workspace>/logs/api.log`. |
| UI shows "Backend degraded" | `/health` says why: the workspace isn't writable, or the database isn't migrated (`make migrate`). |
| Render job fails with "FFmpeg not found" | `brew install ffmpeg`, or set `CS_FFMPEG_PATH`. |
| The Mac gets slow during renders | Expected on this hardware (CS-003). Renders run one at a time; close other apps. |

## Known limitations

- Tested only on an Intel Mac with macOS 12. Not tested on Apple Silicon, Linux
  or Windows.
- The web UI runs on the Vite dev server; there is no production build serving.
- No studio features yet (research, script, storyboard, timeline): later tasks.
- The repository itself is in iCloud Drive. The Python environment and workspace
  are outside it, but `apps/web/node_modules` is inside. Consider moving the
  repository out of iCloud.
