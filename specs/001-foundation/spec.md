# Feature Specification: Project Foundation & Local Infrastructure Skeleton

**Feature Branch**: `001-foundation`

**Created**: 2026-12-30

**Status**: Implemented

**Input**: E0 of the ShopPulse roadmap: initialize the repository, spec-kit
structure, constitution, ADR-001, lean Compose skeleton, Python project,
pre-commit, and CI before starting E1.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Bootstrap the Python Toolchain (Priority: P1)

A developer clones the repository, runs `uv sync`, and gets a Python 3.13
environment with dependencies installed from the committed lockfile. They can
run tests, Ruff, and mypy immediately.

**Why this priority**: Every later epic depends on a reproducible toolchain
and passing quality gates.

**Independent Test**: From a clean checkout, `uv sync --locked`,
`uv run pytest`, `uv run ruff check src tests`, and `uv run mypy src tests`
all succeed without any running containers.

**Acceptance Scenarios**:

1. **Given** a clean checkout with `uv` installed, **When** the developer runs
   `uv sync --locked`, **Then** the Python 3.13 virtual environment is created
   and the `shop_pulse` package is importable.
2. **Given** the synced environment, **When** the developer runs the test
   suite, **Then** the package smoke test passes with no external services.
3. **Given** a `pyproject.toml` change without a refreshed lockfile, **When**
   CI runs `uv sync --locked`, **Then** the job fails.

---

### User Story 2 - Start Local Data Infrastructure (Priority: P1)

A developer copies `.env.example` to `.env` and runs `docker compose up -d
--wait`. Postgres, a MinIO-compatible S3 endpoint, and ClickHouse start on
localhost and report healthy.

**Why this priority**: E1–E4 need these services; a fast, healthy skeleton
unblocks them.

**Independent Test**: Run `docker compose up -d --wait`, confirm all three
services are healthy, check the MinIO and ClickHouse HTTP endpoints, then run
`docker compose down`.

**Acceptance Scenarios**:

1. **Given** Docker Compose is available and no conflicting services run,
   **When** the developer runs `docker compose up -d --wait`, **Then**
   `postgres`, `minio`, and `clickhouse` reach healthy state.
2. **Given** the stack is running, **When** the developer requests the MinIO
   health endpoint on port 9000, **Then** it responds successfully.
3. **Given** the stack is running, **When** the developer runs
   `docker compose down` and later `docker compose up -d --wait`, **Then**
   named volumes persist data between restarts.
4. **Given** `.env` is absent, **When** Compose starts, **Then** local
   non-production defaults let the skeleton run; `.env` can override them.

---

### User Story 3 - Enforce Quality Gates Locally and in CI (Priority: P1)

A contributor installs pre-commit hooks and CI runs the same checks on every
push and pull request.

**Why this priority**: Quality gates must exist before feature code so every
later task starts from a green baseline.

**Independent Test**: Run `pre-commit run --all-files` locally and observe the
same checks in `.github/workflows/ci.yml`; both pass.

**Acceptance Scenarios**:

1. **Given** pre-commit is installed, **When** a commit contains a lint,
   format, type, or lockfile violation, **Then** the hook fails before commit.
2. **Given** a push or pull request, **When** CI runs, **Then** it validates
   the Compose file, runs Ruff check and format, mypy strict, and pytest on
   Python 3.13.
3. **Given** the repository is checked out, **When** the developer runs
   `make check`, **Then** lint, typecheck, tests, and Compose config
   validation pass.

---

### User Story 4 - Understand Project Rules and Roadmap (Priority: P2)

A contributor or reviewer can read the constitution, ADR-001, README, and
AGENTS.md to understand the stack, scope, workflow, and verification commands
without asking the owner.

**Why this priority**: Clear rules prevent scope creep and make the
spec-driven workflow usable from the first epic.

**Independent Test**: Read the six documents and execute the quickstart
commands from a clean checkout; all commands work as documented.

**Acceptance Scenarios**:

1. **Given** the repository, **When** a contributor opens `.specify/memory/
   constitution.md`, **Then** the principles, workflow, and governance are
   concrete and non-placeholder.
2. **Given** the repository, **When** a reviewer opens ADR-001, **Then** the
   Python 3.13 choice, stack boundaries, and local storage tradeoff are
   recorded.
3. **Given** the README, **When** a developer follows the E0 quickstart,
   **Then** they can bootstrap, start services, and run checks.

---

### Edge Cases

- Docker is not installed: uv-based checks still run; Compose targets fail with
  a clear command-not-found error.
- The host already uses port 5432, 9000, 9001, or 8123: values in `.env`
  override published ports.
- `uv.lock` is stale: `uv sync --locked` and the `uv-lock-check` hook fail.
- The local MinIO-compatible image is archived: the limitation is documented
  and the application boundary remains the S3 API.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Repository MUST use a `src/` layout with importable package
  `shop_pulse` and Python constraint `>=3.13,<3.14`.
- **FR-002**: `pyproject.toml` MUST declare runtime and dev dependencies and
  commit a `uv.lock` generated by uv.
- **FR-003**: `.pre-commit-config.yaml` MUST run Ruff lint/format, mypy
  strict, `uv lock --check`, and basic file hygiene hooks.
- **FR-004**: GitHub Actions CI MUST run on Python 3.13 with locked sync,
  Compose config validation, Ruff check/format, mypy strict, and pytest.
- **FR-005**: `compose.yaml` MUST define `postgres`, `minio`, and `clickhouse`
  with pinned images, health checks, named volumes, and localhost-only port
  bindings.
- **FR-006**: `.env.example` MUST document all Compose variables and optional
  E5 OpenAI-compatible LLM settings; `.env` MUST be gitignored.
- **FR-007**: `Makefile` MUST provide setup, Compose lifecycle, test, lint,
  typecheck, and `check` targets.
- **FR-008**: `.specify/memory/constitution.md` MUST be complete with project
  principles, workflow, and governance.
- **FR-009**: `docs/adrs/0001-stack-and-layout.md` MUST record runtime, stack,
  local storage tradeoff, and repository layout.
- **FR-010**: `AGENTS.md` MUST document project context, verification commands,
  and mandatory TDD workflow.
- **FR-011**: `README.md` MUST describe the target architecture, E0 quickstart,
  repository layout, and roadmap.
- **FR-012**: E0 MUST NOT add the Airflow service, application endpoints,
  database schema, pipeline logic, or LLM client.

### Key Entities

- **Local services**: Postgres (5433), MinIO API (9000), MinIO console (9001),
  ClickHouse HTTP (8123).
- **Project package**: `shop_pulse`, version `0.1.0`.
- **Spec artifacts**: `specs/001-foundation/{spec,plan,tasks,quickstart}.md`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A clean environment completes `uv sync --locked` and
  `uv run pytest` successfully.
- **SC-002**: `uv run pre-commit run --all-files` and `make check` pass with
  zero errors.
- **SC-003**: `docker compose up -d --wait` reports all three services healthy
  within 90 seconds on a normal developer machine.
- **SC-004**: `docker compose config --quiet` succeeds in CI.
- **SC-005**: No placeholder text remains in the constitution or ADR-001.

## Assumptions

- The developer has Docker Engine with Compose v2 and `uv` 0.13+ installed.
- Local development credentials are non-production defaults; production
  secrets are out of scope for v1.
- Airflow provisioning is E2; E0 only fixes the Python 3.13 version match and
  documents the planned image.
- The project is a portfolio/local-stack project, not a cloud deployment.
