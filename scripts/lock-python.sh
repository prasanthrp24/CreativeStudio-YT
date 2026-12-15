#!/usr/bin/env sh
# Regenerate hashed Python lock files.
# The locks are "universal": one file works on macOS (local runs) and Linux
# (containers). Uses uv on the host if found, otherwise a uv container.
# Existing pins are kept; run with UPGRADE=1 to move everything to the latest.
set -eu
cd "$(dirname "$0")/.."
UV_ARGS="pip compile --quiet --universal --python-version 3.12 --generate-hashes"
if [ "${UPGRADE:-0}" = "1" ]; then UV_ARGS="$UV_ARGS --upgrade"; fi
if command -v uv >/dev/null 2>&1; then
  (cd requirements && uv $UV_ARGS runtime.in -o runtime.lock && uv $UV_ARGS dev.in -o dev.lock)
else
  docker run --rm -v "$PWD/requirements:/req" -w /req ghcr.io/astral-sh/uv:python3.12-bookworm-slim \
    sh -c "uv $UV_ARGS runtime.in -o runtime.lock && uv $UV_ARGS dev.in -o dev.lock"
fi
echo "Updated requirements/runtime.lock and requirements/dev.lock"
