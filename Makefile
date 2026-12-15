# CreatorStudio AI: local development (no Docker; see docs/adr/0005-local-runtime.md).
#   make setup     once: Python environment and web packages
#   make dev       run API, worker and web UI (Ctrl+C stops all)
#   make test      lint and unit tests

.PHONY: help setup migrate dev status test test-python test-web smoke lock-python lock-web \
	text-model text-server providers-check

VENV ?= $(HOME)/.venvs/creatorstudio
PYTHON ?= python3.13
PY := $(VENV)/bin/python
export CS_WORKSPACE_DIR ?= $(HOME)/CreatorStudio/workspace

help: ## List the commands
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-16s %s\n", $$1, $$2}'

setup: ## Create the Python environment (outside iCloud) and install all packages
	@test -x $(PY) || $(PYTHON) -m venv $(VENV)
	$(PY) -m pip install --quiet --require-hashes -r requirements/runtime.lock -r requirements/dev.lock
	$(PY) -m pip install --quiet --no-deps -e packages/core -e packages/providers -e apps/api -e apps/worker
	cd apps/web && npm ci --no-audit --no-fund
	@command -v ffmpeg >/dev/null || echo "Note: install FFmpeg for render jobs: brew install ffmpeg"

migrate: ## Create or update the database
	$(PY) -m creatorstudio_core.db upgrade

dev: ## Run API, worker and web UI together
	./scripts/dev.sh

status: ## Is the API, worker and web UI up?
	./scripts/status.sh

text-model: ## Download the local text model (MODEL=qwen2.5-0.5b for the small one)
	./scripts/text-model.sh $(MODEL)

text-server: ## Run the local text AI server on 127.0.0.1:8088 (Ctrl+C stops it)
	./scripts/text-server.sh $(MODEL)

providers-check: ## One cheap call per configured provider (YouTube: 1 quota unit)
	$(PY) -m creatorstudio_providers check

test: test-python test-web ## All lint and unit tests

test-python: ## Ruff and pytest
	$(VENV)/bin/ruff check .
	$(VENV)/bin/ruff format --check .
	$(VENV)/bin/pytest

test-web: ## tsc, ESLint, Prettier and Vitest
	cd apps/web && npm run check

smoke: ## End-to-end check against the running services (run make dev first)
	./tests/e2e/smoke.sh

lock-python: ## Regenerate hashed Python lock files (needs uv: $(VENV)/bin/pip install uv)
	PATH="$(VENV)/bin:$$PATH" ./scripts/lock-python.sh

lock-web: ## Regenerate apps/web/package-lock.json
	cd apps/web && npm install --package-lock-only --no-audit --no-fund
