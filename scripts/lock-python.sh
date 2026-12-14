#!/usr/bin/env sh
# Regenerate hashed Python lock files inside a container (no host Python needed).
set -eu
cd "$(dirname "$0")/.."
docker run --rm -v "$PWD/requirements:/req" -w /req ghcr.io/astral-sh/uv:python3.12-bookworm-slim \
  sh -c 'uv pip compile --quiet --python-version 3.12 --python-platform x86_64-manylinux_2_28 --generate-hashes --upgrade runtime.in -o runtime.lock \
      && uv pip compile --quiet --python-version 3.12 --python-platform x86_64-manylinux_2_28 --generate-hashes --upgrade dev.in -o dev.lock'
echo "Updated requirements/runtime.lock and requirements/dev.lock"
