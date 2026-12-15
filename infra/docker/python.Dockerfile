# syntax=docker/dockerfile:1
# One image for the Python services (API and worker); the command selects the
# process. Build context: repository root.

ARG PYTHON_VERSION=3.12

FROM python:${PYTHON_VERSION}-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN groupadd --gid 1000 app \
 && useradd --uid 1000 --gid app --no-create-home --shell /usr/sbin/nologin app
WORKDIR /app

# Third-party dependencies first, so code changes don't re-download them.
FROM base AS deps
COPY requirements/runtime.lock /tmp/runtime.lock
RUN pip install --require-hashes --no-deps -r /tmp/runtime.lock

FROM deps AS runtime
COPY packages/core /tmp/src/packages/core
COPY apps/api /tmp/src/apps/api
COPY apps/worker /tmp/src/apps/worker
# --no-deps: everything third-party is already installed from the hashed lock.
RUN pip install --no-deps /tmp/src/packages/core /tmp/src/apps/api /tmp/src/apps/worker \
 && rm -rf /tmp/src \
 && mkdir -p /workspace && chown app:app /workspace
USER app
ENV CS_WORKSPACE_DIR=/workspace
EXPOSE 8000
CMD ["python", "-m", "creatorstudio_api"]

# Worker: adds FFmpeg for media rendering (CS-003). Debian's ffmpeg is LGPL/GPL
# licensed and built with libx264 and AAC. The API image stays FFmpeg-free.
FROM runtime AS worker
USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*
USER app
CMD ["python", "-m", "creatorstudio_worker"]

# Lint and unit tests: docker compose run --rm test-python (see Makefile).
FROM runtime AS test
USER root
COPY requirements/dev.lock /tmp/dev.lock
RUN pip install --require-hashes --no-deps -r /tmp/dev.lock
WORKDIR /repo
COPY pyproject.toml ./
COPY packages ./packages
COPY apps/api ./apps/api
COPY apps/worker ./apps/worker
COPY scripts/benchmarks ./scripts/benchmarks
COPY tests ./tests
RUN chown -R app:app /repo
USER app
CMD ["sh", "-c", "ruff check . && ruff format --check . && pytest"]
