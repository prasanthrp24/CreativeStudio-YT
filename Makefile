.PHONY: up down restart logs ps test test-python test-web smoke lock-python lock-web dev

up: ## Build and start web, api and worker in the background
	docker compose up --build -d

down: ## Stop and remove containers (workspace files are kept)
	docker compose down

restart:
	docker compose restart

logs:
	docker compose logs -f --tail=100

ps:
	docker compose ps

dev: ## Start with the Vite dev server (hot reload) instead of nginx
	docker compose -f compose.yaml -f compose.dev.yaml up --build

test: test-python test-web ## Lint and unit tests, all in containers

test-python:
	docker compose --profile test run --rm --build test-python

test-web:
	docker compose --profile test run --rm --build test-web

smoke: ## Acceptance check against the running stack
	./tests/e2e/compose_smoke.sh

lock-python: ## Regenerate hashed Python lock files
	./scripts/lock-python.sh

lock-web: ## Regenerate apps/web/package-lock.json
	docker run --rm -v "$(CURDIR)/apps/web:/app" -w /app node:24-alpine npm install --package-lock-only --no-audit --no-fund
