#!/usr/bin/env bash
# Start CreatorStudio locally: database migration, then API, worker and web UI.
# Ctrl+C stops all three. Logs go to $CS_WORKSPACE_DIR/logs/{api,worker,web}.log.
#
#   scripts/dev.sh            (or: make dev)
#
# Settings come from the environment or .env: CS_WORKSPACE_DIR, CS_API_PORT,
# CS_WEB_PORT, and VENV (the Python virtual environment).
set -euo pipefail
cd "$(dirname "$0")/.."

# shellcheck source=scripts/lib/load-env.sh
. scripts/lib/load-env.sh
load_env .env

VENV="${VENV:-$HOME/.venvs/creatorstudio}"
PY="$VENV/bin/python"
export CS_WORKSPACE_DIR="${CS_WORKSPACE_DIR:-$HOME/CreatorStudio/workspace}"
export CS_API_HOST="${CS_API_HOST:-127.0.0.1}"
export CS_API_PORT="${CS_API_PORT:-8000}"
WEB_PORT="${CS_WEB_PORT:-3100}"
LOGS="$CS_WORKSPACE_DIR/logs"

fail() { echo "ERROR: $*" >&2; exit 1; }

# --- checks -----------------------------------------------------------------
[ -x "$PY" ] || fail "Python environment not found at $VENV. Run: make setup"
[ -x apps/web/node_modules/.bin/vite ] || fail "Web packages missing. Run: make setup"
command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null ||
  echo "WARNING: ffmpeg/ffprobe not on PATH; render jobs will fail (brew install ffmpeg)."

for port in "$CS_API_PORT" "$WEB_PORT"; do
  if pid=$(lsof -nP -iTCP:"$port" -sTCP:LISTEN -t 2>/dev/null | head -1) && [ -n "$pid" ]; then
    fail "port $port is in use by '$(ps -o comm= -p "$pid")' (PID $pid). Stop it, or set CS_API_PORT / CS_WEB_PORT."
  fi
done

mkdir -p "$LOGS"
"$PY" -m creatorstudio_core.db upgrade

# --- start ------------------------------------------------------------------
PIDS=()
cleanup() {
  trap - EXIT
  echo
  echo "Stopping..."
  kill -TERM "${PIDS[@]}" 2>/dev/null || true
  wait 2>/dev/null || true
  echo "Stopped."
}
trap cleanup EXIT        # always stop the services, keeping the exit status
trap 'exit 0' INT TERM   # Ctrl+C is a normal stop

stamp() { echo "===== $(date '+%Y-%m-%d %H:%M:%S') start =====" >>"$LOGS/$1.log"; }

stamp api
"$PY" -m creatorstudio_api >>"$LOGS/api.log" 2>&1 &
PIDS+=($!); API_PID=$!

stamp worker
"$PY" -m creatorstudio_worker >>"$LOGS/worker.log" 2>&1 &
PIDS+=($!); WORKER_PID=$!

stamp web
(
  cd apps/web
  DEV_PORT="$WEB_PORT" DEV_API_PROXY_TARGET="http://127.0.0.1:$CS_API_PORT" \
    exec ./node_modules/.bin/vite
) >>"$LOGS/web.log" 2>&1 &
PIDS+=($!); WEB_PID=$!

alive() { kill -0 "$1" 2>/dev/null; }
died() { echo "ERROR: $1 stopped. Last lines of $LOGS/$1.log:" >&2; tail -n 15 "$LOGS/$1.log" >&2; exit 1; }

echo "Waiting for the API..."
for _ in $(seq 1 60); do
  curl -sf "http://127.0.0.1:$CS_API_PORT/health" >/dev/null && break
  alive "$API_PID" || died api
  sleep 1
done
curl -sf "http://127.0.0.1:$CS_API_PORT/health" >/dev/null || died api

cat <<EOF

CreatorStudio is running.
  Web UI    http://localhost:$WEB_PORT
  API       http://localhost:$CS_API_PORT   (docs: /docs)
  Workspace $CS_WORKSPACE_DIR
  Logs      $LOGS/{api,worker,web}.log

Press Ctrl+C to stop.
EOF

tail -n 0 -F "$LOGS/api.log" "$LOGS/worker.log" "$LOGS/web.log" &
PIDS+=($!)

while true; do
  alive "$API_PID" || died api
  alive "$WORKER_PID" || died worker
  alive "$WEB_PID" || died web
  sleep 2
done
