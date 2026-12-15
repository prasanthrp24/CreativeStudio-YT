#!/usr/bin/env bash
# End-to-end check against the locally running services (start them with
# `make dev` first).   Run: make smoke
#
# Creates a project named "Smoke test <time>" and renders a 2-second sample
# clip in the configured workspace (there is no delete endpoint yet).
set -uo pipefail
cd "$(dirname "$0")/../.."
# shellcheck source=scripts/lib/load-env.sh
. scripts/lib/load-env.sh
load_env .env

API="http://127.0.0.1:${CS_API_PORT:-8000}"
WEB="http://127.0.0.1:${CS_WEB_PORT:-3100}"
WORKSPACE="${CS_WORKSPACE_DIR:-$HOME/CreatorStudio/workspace}"
failures=0

check() {
  local name=$1; shift
  if "$@"; then echo "PASS  $name"; else echo "FAIL  $name"; failures=$((failures + 1)); fi
}
body_has() { curl -s --max-time 10 "$1" | grep -q "$2"; }
json() { python3 -c "import json,sys; print(json.load(sys.stdin)$1)"; }

check "API /health is ok (workspace and database)" body_has "$API/health" '"status":"ok"'
check "API docs are served" body_has "$API/docs" "swagger"
check "Web UI is served" body_has "$WEB/" '<div id="root">'
check "Web -> API proxy at /api/health" body_has "$WEB/api/health" '"status":"ok"'

project=$(curl -s -X POST "$API/projects" -H 'content-type: application/json' \
  -d "{\"title\": \"Smoke test $(date '+%Y-%m-%d %H:%M:%S')\"}" | json '["id"]')
check "Create a project" test -n "$project"

job=$(curl -s -X POST "$API/projects/$project/render" -H 'content-type: application/json' \
  -d '{"duration_seconds": 2}' | json '["id"]')
check "Queue a sample render" test -n "$job"

state=""
for _ in $(seq 1 90); do
  state=$(curl -s "$API/jobs/$job" | json '["state"]')
  case "$state" in succeeded | failed | cancelled) break ;; esac
  sleep 1
done
check "Worker finishes the render (state: $state)" test "$state" = succeeded

path=$(curl -s "$API/jobs/$job" | python3 -c 'import json,sys; print((json.load(sys.stdin).get("result") or {}).get("path", ""))')
check "Rendered file exists in the workspace" test -s "$WORKSPACE/$path"

echo
if [ "$failures" -eq 0 ]; then echo "All checks passed."; else echo "$failures check(s) failed."; fi
exit "$failures"
