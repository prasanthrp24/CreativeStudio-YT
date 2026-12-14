#!/usr/bin/env bash
# Acceptance smoke test for CS-002. Run from anywhere: ./tests/e2e/compose_smoke.sh
# Starts the stack if needed (without rebuilding), then checks health, docs,
# web -> api connectivity, and that workspace files survive a container
# restart and a full down/up.
set -euo pipefail
cd "$(dirname "$0")/../.."

WEB="http://localhost:${CS_HOST_WEB_PORT:-3000}"
API="http://localhost:${CS_HOST_API_PORT:-8000}"
WAIT_TIMEOUT="${SMOKE_WAIT_TIMEOUT:-240}"
failures=0

pass() { printf '  \033[32mPASS\033[0m %s\n' "$1"; }
fail() { printf '  \033[31mFAIL\033[0m %s\n' "$1"; failures=$((failures + 1)); }
check() { # check <description> <command...>
  local desc=$1; shift
  if "$@" >/dev/null 2>&1; then pass "$desc"; else fail "$desc"; fi
}
http_ok() { curl -fsS --max-time 10 "$1"; }
body_has() { curl -fsS --max-time 10 "$1" | grep -q "$2"; }
up_and_wait() { docker compose up -d --wait --wait-timeout "$WAIT_TIMEOUT"; }
all_healthy() {
  for svc in api worker web; do
    [ "$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q "$svc")")" = healthy ] || return 1
  done
}

echo "Starting stack (waiting up to ${WAIT_TIMEOUT}s for health checks)..."
up_and_wait

echo "Health and endpoints"
check "api, worker and web report healthy" all_healthy
check "API /health returns status ok" body_has "$API/health" '"status":"ok"'
check "API docs at /docs" body_has "$API/docs" 'swagger'
check "OpenAPI schema lists /health" body_has "$API/openapi.json" '"/health"'
check "Web UI at $WEB" body_has "$WEB/" 'CreatorStudio AI'
check "Web -> API proxy at /api/health" body_has "$WEB/api/health" '"status":"ok"'
check "API port bound to localhost only" sh -c "docker compose port api 8000 | grep -q '^127.0.0.1:'"
check "Web port bound to localhost only" sh -c "docker compose port web 3000 | grep -q '^127.0.0.1:'"

echo "Workspace persistence"
marker="smoke-$(date +%s)-$$"
marker_path="/workspace/projects/.smoke-marker"
docker compose exec -T api sh -c "echo $marker > $marker_path"
check "worker sees file written by api (shared workspace)" \
  sh -c "docker compose exec -T worker cat $marker_path | grep -q $marker"

docker compose restart >/dev/null
up_and_wait >/dev/null
check "file survives docker compose restart" \
  sh -c "docker compose exec -T api cat $marker_path | grep -q $marker"

docker compose down >/dev/null
up_and_wait >/dev/null
check "file survives docker compose down/up (new containers)" \
  sh -c "docker compose exec -T api cat $marker_path | grep -q $marker"
check "all services healthy again after recreate" all_healthy
docker compose exec -T api rm -f "$marker_path"

echo
if [ "$failures" -eq 0 ]; then
  echo "All smoke checks passed."
else
  echo "$failures smoke check(s) failed. See: docker compose ps; docker compose logs"
  exit 1
fi
