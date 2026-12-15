#!/usr/bin/env bash
# CS-003 benchmark runner. Usage: scripts/benchmarks/run_all.sh [--quick] [--runs N] [--skip-ai] [--skip-remotion]
# Output: $CS_WORKSPACE_DIR/exports/benchmarks/<run-id>/ (default ~/CreatorStudio/workspace)
set -euo pipefail
cd "$(dirname "$0")/.."   # scripts/, so `benchmarks` is importable

pick_python() {
  for candidate in "${PYTHON:-}" "$HOME/.venvs/creatorstudio/bin/python" python3.13 python3.12 python3; do
    [ -n "$candidate" ] || continue
    if command -v "$candidate" >/dev/null 2>&1 &&
       "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
      echo "$candidate"; return
    fi
  done
  echo "Python 3.11+ is required (set PYTHON=/path/to/python)" >&2; exit 1
}

for tool in ffmpeg ffprobe; do
  command -v "$tool" >/dev/null || { echo "$tool not found. macOS: brew install ffmpeg" >&2; exit 1; }
done
exec "$(pick_python)" -m benchmarks.run_all "$@"
