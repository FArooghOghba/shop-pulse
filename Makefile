.DEFAULT_GOAL := help

.PHONY: help setup up down ps logs test lint format typecheck compose-config check

help: ## Show available targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "%-15s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: ## Create local .env, install dependencies, and install pre-commit hooks
	@test -f .env || cp .env.example .env
	uv sync
	uv run pre-commit install

up: ## Start local infrastructure and wait for health checks
	docker compose up -d --wait

down: ## Stop local infrastructure (volumes are preserved)
	docker compose down

ps: ## Show local infrastructure status
	docker compose ps

logs: ## Follow logs for all local infrastructure services
	docker compose logs -f --tail=100

test: ## Run the test suite
	uv run pytest

lint: ## Run Ruff linting
	uv run ruff check src tests

format: ## Format and auto-fix with Ruff
	uv run ruff format src tests
	uv run ruff check --fix src tests

typecheck: ## Run strict type checking
	uv run mypy src tests

compose-config: ## Validate the Compose file without starting containers
	docker compose config --quiet

check: lint typecheck test compose-config ## Run all local quality gates
