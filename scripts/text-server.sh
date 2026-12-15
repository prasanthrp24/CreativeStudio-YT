#!/usr/bin/env bash
# Run the local text AI server (llama.cpp llama-server, OpenAI-compatible API)
# on 127.0.0.1 only. Ctrl+C stops it.
#
#   scripts/text-server.sh [qwen2.5-1.5b|qwen2.5-0.5b]   (or: make text-server)
#
# Settings (environment or .env):
#   CS_TEXT_SERVER_MODEL    model name (default qwen2.5-1.5b)
#   CS_TEXT_SERVER_PORT     default 8088; CS_TEXT_BASE_URL must use the same port
#   CS_TEXT_SERVER_CONTEXT  context window in tokens (default 4096)
#   CS_TEXT_SERVER_THREADS  CPU threads (default: llama.cpp picks)
#   CS_LLAMA_SERVER         path to llama-server (default ~/CreatorStudio/tools/bin)
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib/load-env.sh
. scripts/lib/load-env.sh
load_env .env

NAME="${1:-${CS_TEXT_SERVER_MODEL:-qwen2.5-1.5b}}"
PORT="${CS_TEXT_SERVER_PORT:-8088}"
CONTEXT="${CS_TEXT_SERVER_CONTEXT:-4096}"
SERVER="${CS_LLAMA_SERVER:-$HOME/CreatorStudio/tools/bin/llama-server}"
DIR="${CS_WORKSPACE_DIR:-$HOME/CreatorStudio/workspace}/cache/models"

case "$NAME" in
  qwen2.5-1.5b) FILE=qwen2.5-1.5b-instruct-q4_k_m.gguf ;;
  qwen2.5-0.5b) FILE=qwen2.5-0.5b-instruct-q4_k_m.gguf ;;
  *) echo "Unknown model '$NAME'. Choose: qwen2.5-1.5b, qwen2.5-0.5b" >&2; exit 2 ;;
esac

[ -x "$SERVER" ] || {
  echo "ERROR: llama-server not found at $SERVER." >&2
  echo "Build it: scripts/benchmarks/build_ai_tools.sh (see docs/development/local-setup.md)" >&2
  exit 1
}
[ -f "$DIR/$FILE" ] || { echo "ERROR: model missing. Run: make text-model" >&2; exit 1; }
if pid=$(lsof -nP -iTCP:"$PORT" -sTCP:LISTEN -t 2>/dev/null | head -1) && [ -n "$pid" ]; then
  echo "ERROR: port $PORT is in use by '$(ps -o comm= -p "$pid")' (PID $pid)." >&2
  exit 1
fi

# --cors-origins localhost: web pages in the browser cannot call it; the app calls it
# directly from the worker, which CORS does not affect.
args=(-m "$DIR/$FILE" --alias "$NAME" --host 127.0.0.1 --port "$PORT" -c "$CONTEXT" --no-ui
  --cors-origins localhost)
[ -n "${CS_TEXT_SERVER_THREADS:-}" ] && args+=(-t "$CS_TEXT_SERVER_THREADS")

echo "Text server: $NAME on http://127.0.0.1:$PORT/v1 (Ctrl+C stops it)"
exec "$SERVER" "${args[@]}"
