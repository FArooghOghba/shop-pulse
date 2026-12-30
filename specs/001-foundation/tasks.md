# Tasks: Project Foundation & Local Infrastructure Skeleton

**Input**: Design documents from `/specs/001-foundation/`

**Prerequisites**: `spec.md`, `plan.md`

**Tests**: REQUIRED at least for package/tooling baseline; every task that
introduces runtime behavior must start with a failing test.

**Organization**: E0 is one foundation story set; tasks are ordered so
governance comes before code and verification closes the epic.

## Phase 1: Governance & Spec-Kit

- [x] T001 Initialize git repository on `main` and spec-kit structure with the `opencode` integration (`specify init --here --integration opencode --script sh`)
- [x] T002 Ratify `.specify/memory/constitution.md` (v1.0.0) with ShopPulse principles, stack, workflow, and governance
- [x] T003 Write `docs/adrs/0001-stack-and-layout.md` recording Python 3.13 alignment with the official Airflow image, tooling, storage boundaries, and planned layout
- [x] T004 Write `specs/001-foundation/spec.md`, `plan.md`, `tasks.md`, and `quickstart.md`

## Phase 2: Python Project & Quality Gates

- [x] T005 Write the failing smoke test `tests/unit/test_package.py` asserting `shop_pulse.__version__ == "0.1.0"` (Given-When-Then; red confirmed before T006)
- [x] T006 Create package skeleton (`src/shop_pulse/__init__.py`), `tests/` packages, `.python-version` (3.13), and `pyproject.toml` (uv build backend, dependencies, Ruff, mypy strict, pytest config) — green
- [x] T007 Run `uv lock` / `uv sync --locked` to create the Python 3.13 virtual environment and committed `uv.lock`
- [x] T008 Create `.gitignore` covering Python, environments, caches, `.env`, local data, IDE files, and generated tooling dirs
- [x] T009 Create `.pre-commit-config.yaml` with Ruff lint/format (v0.17.8), local mypy strict hook, `uv lock --check`, and file-hygiene hooks
- [x] T010 Create `.github/workflows/ci.yml` with Python 3.13 locked sync, Compose config validation, Ruff, mypy strict, and pytest

## Phase 3: Local Infrastructure & Developer Experience

- [x] T011 Create `.env.example` with local-only Postgres, MinIO-compatible S3, ClickHouse, and commented E5 OpenAI-compatible LLM placeholders
- [x] T012 Create `compose.yaml` with `postgres`, `minio` (pinned S3-compatible local image), and `clickhouse` services, localhost binds, named volumes, and health checks
- [x] T013 Create `Makefile` with `setup`, `up`, `down`, `ps`, `logs`, `test`, `lint`, `format`, `typecheck`, `compose-config`, and `check` targets
- [x] T014 Write `AGENTS.md` and `README.md` with architecture, E0 quickstart, roadmap, and verification commands

## Phase 4: Verification & Release

- [x] T015 Run `uv sync --locked`, `uv run pytest`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, and `uv run mypy src tests`
- [x] T016 Run `uv run pre-commit run --all-files` after installing hooks; fix any failures
- [x] T017 Run `docker compose up -d --wait`, verify all services healthy and MinIO/ClickHouse endpoints respond, then `docker compose down`
- [x] T018 Create atomic conventional commit(s) for E0 on `main`

## Verification Commands

```bash
make setup
make check
make up
make ps
curl -fsS http://127.0.0.1:9000/minio/health/live
curl -fsS http://127.0.0.1:8123/ping
make down
```
