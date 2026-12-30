# Implementation Plan: Project Foundation & Local Infrastructure Skeleton

**Branch**: `001-foundation` | **Date**: 2026-12-30 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/001-foundation/spec.md`

## Summary

Establish the ShopPulse repository as a reproducible Python 3.13 project with
spec-kit governance, a lean three-service Docker Compose stack (Postgres,
MinIO-compatible S3, ClickHouse), a single pre-commit gate, and a GitHub
Actions CI workflow. No application, pipeline, or Airflow code is added in
this epic.

## Technical Context

**Language/Version**: Python 3.13 (`>=3.13,<3.14`)

**Primary Dependencies**: pydantic 2.x, pydantic-settings 2.x; dev: pytest,
ruff, mypy, pre-commit

**Storage**: PostgreSQL 16 on localhost:5433 (OLTP, future), S3-compatible
MinIO API on localhost:9000 (Bronze lake, future), ClickHouse 26.12 on
localhost:8123 (Gold mart, future). E0 starts empty services only.

**Testing**: pytest unit smoke test; pre-commit and CI quality gates

**Target Platform**: Linux/macOS developer machine with Docker Compose v2;
GitHub Actions ubuntu-latest

**Project Type**: single-project `src/` Python package plus local
infrastructure

**Performance Goals**: local Compose stack healthy within 90 seconds; CI
quality job should stay fast (no container pulls in E0)

**Constraints**: E0 lean; localhost-only ports; no secrets committed; archived
MinIO-compatible image documented in ADR-001

**Scale/Scope**: 3 Compose services, 1 Python package skeleton, 1 smoke test,
4 spec documents, 1 ADR, 1 CI job

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Vertical-Slice Modular Architecture**: PASS — `src/shop_pulse/` root is
  established; no DAG or route logic is added yet.
- **II. Prescribed Stack and Runtime**: PASS — Python 3.13 matches the
  official Airflow 3.4.1 image; uv, ruff, mypy strict, pytest, pre-commit, and
  Compose are configured.
- **III. Test-First Development**: PASS — package smoke test drives the
  package skeleton; Given-When-Then structure used.
- **IV. Data Correctness and Idempotency**: N/A in E0 — no data flows yet;
  named volumes and documented defaults prepare E1–E4.
- **V. Security and Governed AI**: PASS — `.env` ignored; localhost binds;
  no LLM client or secrets in E0.
- **VI. Spec-Driven, Traceable Delivery**: PASS — constitution, ADR-001,
  spec, plan, tasks, and quickstart are authored before/with code.
- **VII. Quality Gates and Simplicity**: PASS — minimal dependencies, one CI
  job, no Airflow/Kafka/API scope creep.

No constitution violations or complexity exceptions are required.

## Project Structure

### Documentation (this feature)

```text
specs/001-foundation/
├── spec.md
├── plan.md
├── tasks.md
└── quickstart.md
```

### Source Code (repository root)

```text
src/shop_pulse/__init__.py
tests/unit/test_package.py
compose.yaml
.env.example
Makefile
.pre-commit-config.yaml
.github/workflows/ci.yml
docs/adrs/0001-stack-and-layout.md
.specify/...
```

**Structure Decision**: Single-project `src/` layout under `src/shop_pulse/`.
Future packages are planned in ADR-001 but created only when their epic
starts. `specs/` and `docs/adrs/` hold planning and decision artifacts at the
repository root.

## Complexity Tracking

No violations.
