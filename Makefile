# Every target wraps Docker: nothing runs on the host directly.
# Windows PowerShell users: use ./tasks.ps1 <target> instead.

COMPOSE ?= docker compose
RUN_BACKEND = $(COMPOSE) run --rm backend

.DEFAULT_GOAL := help
.PHONY: help build up down logs shell-backend lock sync test lint typecheck format check audit add-py add-js clean run-cli download-sample

help: ## List available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-15s %s\n", $$1, $$2}'

build: ## Build the development images
	$(COMPOSE) build

up: ## Start the development stack in the background
	$(COMPOSE) up -d --build

down: ## Stop the development stack
	$(COMPOSE) down

logs: ## Follow the logs of all services
	$(COMPOSE) logs -f

shell-backend: ## Open a shell in a backend container
	$(RUN_BACKEND) bash

download-sample: ## Download the free-licensed demo video to backend/samples/demo.mp4
	$(RUN_BACKEND) sh scripts/download_sample.sh

run-cli: ## Annotate a video: make run-cli src=samples/demo.mp4 [args="--max-frames 100"]
	$(RUN_BACKEND) uv run --locked python -m tracker run --source $(or $(src),samples/demo.mp4) $(args)

lock: ## Re-resolve backend dependencies and update uv.lock
	$(RUN_BACKEND) uv lock

sync: ## Install backend dependencies from uv.lock into the venv volume
	$(RUN_BACKEND) uv sync --locked

test: ## Run the backend test suite
	$(RUN_BACKEND) uv run --locked pytest

lint: ## Lint and check formatting (no changes made)
	$(RUN_BACKEND) sh -c "uv run --locked ruff check . && uv run --locked black --check ."

typecheck: ## Static type checking (mypy --strict)
	$(RUN_BACKEND) uv run --locked mypy

format: ## Auto-fix lint issues and format code
	$(RUN_BACKEND) sh -c "uv run --locked ruff check --fix . && uv run --locked black ."

check: ## Everything the pre-commit hooks check: lint, types, tests
	$(RUN_BACKEND) sh -c "uv run --locked ruff check . && uv run --locked black --check . && uv run --locked mypy && uv run --locked pytest"

audit: ## Scan installed Python dependencies for known vulnerabilities
	$(RUN_BACKEND) uv run --locked pip-audit --skip-editable

add-py: ## Add a Python dependency: make add-py pkg=name  (dev=1 for a dev dependency)
	@test -n "$(pkg)" || (echo "Usage: make add-py pkg=<name> [dev=1]" && exit 1)
	$(RUN_BACKEND) uv add $(if $(dev),--dev,) $(pkg)

add-js: ## Add a frontend dependency: make add-js pkg=name (available from Phase 6)
	@echo "The frontend container is added in Phase 6." && exit 1

clean: ## Stop the stack and delete its volumes (venv, caches, models)
	$(COMPOSE) down -v
