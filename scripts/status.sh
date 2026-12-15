#!/usr/bin/env bash
# Show whether the local API, worker and web UI are up.   (make status)
set -uo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib/load-env.sh
. scripts/lib/load-env.sh
load_env .env

VENV="${VENV:-$HOME/.venvs/creatorstudio}"
export CS_WORKSPACE_DIR="${CS_WORKSPACE_DIR:-$HOME/CreatorStudio/workspace}"
API="http://127.0.0.1:${CS_API_PORT:-8000}"
WEB="http://127.0.0.1:${CS_WEB_PORT:-3100}"
ok=0

if body=$(curl -s --max-time 5 "$API/health"); then
  echo "api     $body"
  case "$body" in *'"status":"ok"'*) ;; *) ok=1 ;; esac
else
  echo "api     not reachable at $API"; ok=1
fi

if "$VENV/bin/python" -m creatorstudio_worker.healthcheck >/dev/null 2>&1; then
  echo "worker  healthy (recent heartbeat)"
else
  echo "worker  not running (no recent heartbeat in $CS_WORKSPACE_DIR/.runtime)"; ok=1
fi

if curl -s --max-time 5 -o /dev/null "$WEB/"; then
  echo "web     up at $WEB"
else
  echo "web     not reachable at $WEB"; ok=1
fi
exit $ok
