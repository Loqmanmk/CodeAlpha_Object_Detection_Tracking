# Every target wraps Docker: nothing runs on the host directly.
# Windows PowerShell users: use ./tasks.ps1 <target> instead.

COMPOSE ?= docker compose
RUN_BACKEND = $(COMPOSE) run --rm backend
# Frontend tasks install from the lockfile first (instant when the volume is warm).
RUN_FRONTEND = $(COMPOSE) run --rm --no-deps frontend sh -c
PNPM_INSTALL = pnpm install --frozen-lockfile --reporter=silent

BACKEND_LINT = uv run --locked ruff check . && uv run --locked black --check .
BACKEND_TYPES = uv run --locked mypy
BACKEND_TESTS = uv run --locked pytest

.DEFAULT_GOAL := help
.PHONY: help build up down logs shell-backend shell-frontend lock sync test test-backend \
	test-frontend lint typecheck format check audit add-py add-js clean run-cli download-sample

help: ## List available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-15s %s\n", $$1, $$2}'

build: ## Build the development images
	$(COMPOSE) build

up: ## Start the stack: dashboard http://localhost:5173, API http://localhost:8000
	$(COMPOSE) up -d --build

down: ## Stop the development stack
	$(COMPOSE) down

logs: ## Follow the logs of all services
	$(COMPOSE) logs -f

shell-backend: ## Open a shell in a backend container
	$(RUN_BACKEND) bash

shell-frontend: ## Open a shell in a frontend container
	$(COMPOSE) run --rm --no-deps frontend sh

download-sample: ## Download the free-licensed demo video to backend/samples/demo.mp4
	$(RUN_BACKEND) sh scripts/download_sample.sh

run-cli: ## Annotate a video: make run-cli src=samples/demo.mp4 [args="--max-frames 100"]
	$(RUN_BACKEND) uv run --locked python -m tracker run --source $(or $(src),samples/demo.mp4) $(args)

lock: ## Re-resolve backend dependencies and update uv.lock
	$(RUN_BACKEND) uv lock

sync: ## Install backend dependencies from uv.lock into the venv volume
	$(RUN_BACKEND) uv sync --locked

test: test-backend test-frontend ## Run every test suite

test-backend: ## Run the backend tests
	$(RUN_BACKEND) $(BACKEND_TESTS)

test-frontend: ## Run the frontend tests
	$(RUN_FRONTEND) "$(PNPM_INSTALL) && pnpm test"

lint: ## Lint and check formatting (no changes made)
	$(RUN_BACKEND) sh -c "$(BACKEND_LINT)"
	$(RUN_FRONTEND) "$(PNPM_INSTALL) && pnpm lint"

typecheck: ## Static type checking (mypy --strict, tsc strict)
	$(RUN_BACKEND) $(BACKEND_TYPES)
	$(RUN_FRONTEND) "$(PNPM_INSTALL) && pnpm typecheck"

format: ## Auto-fix lint issues and format code
	$(RUN_BACKEND) sh -c "uv run --locked ruff check --fix . && uv run --locked black ."
	$(RUN_FRONTEND) "$(PNPM_INSTALL) && pnpm format"

check: ## Everything CI checks: lint, types and tests, backend and frontend
	$(RUN_BACKEND) sh -c "$(BACKEND_LINT) && $(BACKEND_TYPES) && $(BACKEND_TESTS)"
	$(RUN_FRONTEND) "$(PNPM_INSTALL) && pnpm lint && pnpm typecheck && pnpm test"

audit: ## Scan dependencies for known vulnerabilities
	$(RUN_BACKEND) uv run --locked pip-audit --skip-editable
	$(RUN_FRONTEND) "pnpm audit"

add-py: ## Add a Python dependency: make add-py pkg=name  (dev=1 for a dev dependency)
	@test -n "$(pkg)" || (echo "Usage: make add-py pkg=<name> [dev=1]" && exit 1)
	$(RUN_BACKEND) uv add $(if $(dev),--dev,) $(pkg)

add-js: ## Add a frontend dependency: make add-js pkg=name  (dev=1 for a dev dependency)
	@test -n "$(pkg)" || (echo "Usage: make add-js pkg=<name> [dev=1]" && exit 1)
	$(RUN_FRONTEND) "pnpm add $(if $(dev),--save-dev,) $(pkg)"

clean: ## Stop the stack and delete its volumes (venv, node_modules, caches, models)
	$(COMPOSE) down -v
