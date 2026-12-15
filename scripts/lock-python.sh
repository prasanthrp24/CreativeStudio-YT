#!/usr/bin/env sh
# Regenerate hashed Python lock files with uv.   (make lock-python)
# The locks are "universal": one file works on macOS and Linux.
# Existing pins are kept; run with UPGRADE=1 to move everything to the latest.
set -eu
cd "$(dirname "$0")/.."
command -v uv >/dev/null 2>&1 || {
  echo "uv not found. Install it into the project environment: ~/.venvs/creatorstudio/bin/pip install uv" >&2
  exit 1
}
UV_ARGS="pip compile --quiet --universal --python-version 3.12 --generate-hashes"
if [ "${UPGRADE:-0}" = "1" ]; then UV_ARGS="$UV_ARGS --upgrade"; fi
cd requirements
uv $UV_ARGS runtime.in -o runtime.lock
uv $UV_ARGS dev.in -o dev.lock
echo "Updated requirements/runtime.lock and requirements/dev.lock"
