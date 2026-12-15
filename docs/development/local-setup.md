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
| `CS_ALLOW_EXTERNAL_PROVIDERS` | `false` | Allow calls that leave this machine (section 5) |
| `CS_YOUTUBE_*`, `CS_RESEARCH_CACHE_HOURS` | see `.env.example` | YouTube key, daily quota, cache |
| `CS_TEXT_*` | local llama-server | Text AI server, model, timeouts |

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

## 5. Research and text AI providers

Design: [ADR-0006](../adr/0006-providers.md). Nothing leaves this machine until
you set `CS_ALLOW_EXTERNAL_PROVIDERS=true` in `.env`.

### Local text AI (free, offline)

```sh
make text-model      # once: downloads Qwen2.5 1.5B (1.1 GB, SHA-256 checked)
make text-server     # runs llama-server on 127.0.0.1:8088; Ctrl+C stops it
make providers-check # in another terminal
```

`llama-server` comes from `scripts/benchmarks/build_ai_tools.sh` (built into
`~/CreatorStudio/tools/bin`). The smaller model: `MODEL=qwen2.5-0.5b make
text-model text-server`. The server uses about 1.5 GB of memory with the 1.5B
model, so it is not started by `make dev`; run it only when you need it.

To use Ollama instead, set `CS_TEXT_BASE_URL=http://127.0.0.1:11434/v1` and
`CS_TEXT_MODEL` to an Ollama model name. A hosted service also works (its URL
plus `CS_TEXT_API_KEY`), but needs `CS_ALLOW_EXTERNAL_PROVIDERS=true`.

### YouTube Data API key (free)

1. Sign in at <https://console.cloud.google.com/> and create a project
   (for example "CreatorStudio").
2. **APIs & Services → Library** → search "YouTube Data API v3" → **Enable**.
3. **APIs & Services → Credentials → Create credentials → API key**.
4. Click the new key → **API restrictions → Restrict key** → choose only
   "YouTube Data API v3" → **Save**.
5. Put it in `.env` (never in `.env.example`, chat or commits):

   ```sh
   CS_YOUTUBE_API_KEY=<your key>
   CS_ALLOW_EXTERNAL_PROVIDERS=true
   ```

6. `make providers-check` (costs 1 of the 10,000 free daily units).

The app counts units in the `provider_usage` table and refuses a call that would
pass `CS_YOUTUBE_DAILY_QUOTA`. A search costs 100 units (about 100 searches a
day); video details cost 1. Identical requests within `CS_RESEARCH_CACHE_HOURS`
come from the cache and cost nothing. Only public video metadata is read.

### Research a topic (CS-007)

1. `make text-server` in one terminal (optional: without it you still get the
   videos, just no AI insights), `make dev` in another.
2. Open http://localhost:3100, create a project, type a topic and click
   **Research**.
3. After about 20 s the videos appear; AI insights follow 1–2 minutes later.
   **Regenerate** asks the model again without using YouTube quota.

Each run costs about 101 of the 10,000 daily units; the same search again within
a day is free. Results are saved with the project. See
[ADR-0007](../adr/0007-research.md).

### Compare local models

```sh
PYTHONPATH=scripts ~/.venvs/creatorstudio/bin/python -m benchmarks.text_quality
```

Runs both Qwen models through the app's provider (a short script and
structured video ideas) and writes a report with speeds and the full texts to
`<workspace>/exports/benchmarks/text-quality-<time>.md`.

## 6. Test

```sh
make test      # Python: ruff + pytest. Web: tsc + eslint + prettier + vitest.
make smoke     # End-to-end checks against the running services (start make dev first)
```

`make smoke` creates a project called "Smoke test <time>" and renders a 2-second
clip in your workspace (there is no delete endpoint yet). To keep your real
workspace clean, run both with a scratch workspace:
`CS_WORKSPACE_DIR=/tmp/cs-smoke make dev`, then the same for `make smoke`.

## 7. Updating dependencies

```sh
make lock-python   # after changing requirements/*.in (keep pyproject.toml files in sync)
                   # needs uv: ~/.venvs/creatorstudio/bin/pip install uv
                   # UPGRADE=1 make lock-python moves every pin to the latest
make lock-web      # after changing apps/web/package.json
make setup         # install the new versions
```

## 8. Workspace

```
projects/  assets/  exports/  cache/  db/  logs/  .runtime/
```

- `db/creatorstudio.sqlite3` is the SQLite database (WAL mode, so you'll also
  see `-wal` and `-shm` files). Stop the services before copying it for a backup.
- `logs/` has the service logs from `make dev`.
- `.runtime/` has the worker heartbeat and the list of running FFmpeg processes.

See [ADR-0003](../adr/0003-local-workspace-storage.md).

## 9. Troubleshooting

| Symptom | Fix |
|---|---|
| `port 8000 is in use by ...` | Another program holds the port. Stop it, or set `CS_API_PORT` / `CS_WEB_PORT` in `.env`. |
| `Python environment not found` / `Web packages missing` | `make setup` |
| UI shows "Backend unreachable" | Is `make dev` running? Check `make status` and `<workspace>/logs/api.log`. |
| UI shows "Backend degraded" | `/health` says why: the workspace isn't writable, or the database isn't migrated (`make migrate`). |
| Render job fails with "FFmpeg not found" | `brew install ffmpeg`, or set `CS_FFMPEG_PATH`. |
| `providers-check`: text "cannot connect" | Start `make text-server` (and check `CS_TEXT_BASE_URL` uses its port). |
| `providers-check`: "disabled" | Set `CS_ALLOW_EXTERNAL_PROVIDERS=true` in `.env` if you approve external calls. |
| YouTube "API key not valid" or "quota" | Check the key and its API restriction; quota resets at midnight Pacific. |
| The Mac gets slow during renders | Expected on this hardware (CS-003). Renders run one at a time; close other apps. |

## Known limitations

- Tested only on an Intel Mac with macOS 12. Not tested on Apple Silicon, Linux
  or Windows.
- The web UI runs on the Vite dev server; there is no production build serving.
- No studio features yet (research, script, storyboard, timeline): later tasks.
  Research works (CS-007); its AI insights from the 1.5B local model are
  generic and need checking.
- The repository itself is in iCloud Drive. The Python environment and workspace
  are outside it, but `apps/web/node_modules` is inside. Consider moving the
  repository out of iCloud.
