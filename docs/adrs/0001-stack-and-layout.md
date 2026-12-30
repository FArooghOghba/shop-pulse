# ADR 0001: Runtime, Stack, Local Storage, and Repository Layout

- **Status**: Accepted
- **Date**: 2026-12-30
- **Feature**: 001-foundation
- **Deciders**: Project owner

## Context

ShopPulse is a portfolio project targeting Mid-level Python Backend and
Junior/Mid Data Engineering roles. It must be a working, well-tested v1 built
solo in roughly 2–3 weeks, so the architecture needs clear boundaries,
reproducible local infrastructure, and an explicit scope cut line.

The course syllabus and prior planning selected a vertical slice: Postgres OLTP
→ Airflow → S3-compatible Bronze Parquet → DuckDB Silver (validation,
quarantine, SCD Type 2 price history) → ClickHouse Gold wide mart → a governed
FastAPI `/ask` agent over the Gold mart. Two practical platform facts shape
this ADR:

1. The official `apache/airflow` Docker image used for E2 currently ships
   Python 3.13 (observed on `apache/airflow:latest`, Airflow 3.4.1,
   Python 3.13.18). The project toolchain should match it.
2. Upstream MinIO community images are no longer published on Docker Hub, and
   the MinIO repository is now source-only. The S3 API, not a vendor image,
   must remain the architecture seam.

## Decision

### 1. Python 3.13 everywhere in the repository

- `.python-version` is `3.13`; `requires-python = ">=3.13,<3.14"`.
- `ruff`, `mypy`, pytest, CI, and the local virtual environment target
  Python 3.13.
- E2 uses the pinned official image `apache/airflow:3.4.1-python3.13`.
  Airflow dependencies stay inside that image and are never installed into the
  project virtual environment.

### 2. Tooling baseline

- `uv` for environment and dependency management, with `uv.lock` committed.
- `ruff` for lint and format; `mypy --strict` with the Pydantic plugin.
- `pytest` with Given-When-Then tests; integration tests marked `integration`.
- `pre-commit` hooks for Ruff, mypy, `uv lock --check`, and file hygiene.
- GitHub Actions CI runs on Python 3.13 with a locked sync, Compose config
  validation, lint, type checking, and unit tests.

### 3. Component boundaries and stack

| Boundary | Choice | Notes |
|---|---|---|
| OLTP source | FastAPI + Pydantic v2 + PostgreSQL | E1; Pydantic models are the data contracts |
| Orchestration | Apache Airflow 3.4.1 (Docker, LocalExecutor) | E2; DAGs stay thin, logic lives in `src/shop_pulse` |
| Bronze lake | Parquet in S3-compatible object storage | E2; date-partitioned, incremental extract |
| Silver transform | DuckDB | E3; validation, quarantine, SCD2; Pandas vs DuckDB/Polars ADR follows in E3 |
| Gold warehouse | ClickHouse | E4; denormalized wide mart, `ReplacingMergeTree`, monthly partitions, query-driven `ORDER BY` |
| AI analytics | FastAPI `/api/v1/ask` + OpenAI-compatible LLM client | E5; provider-agnostic base URL/API key/model for free-tier manual evaluation |

E0 deliberately includes only the repository skeleton, tooling, docs, and a
three-service Compose stack: `postgres` (host port 5433 to avoid clashing with
other local Postgres stacks), `minio` (S3-compatible API), and `clickhouse`.
Airflow is added in E2.

### 4. Local S3-compatible storage implementation

All application code uses the S3 API (boto3 / DuckDB `httpfs` / endpoint URL)
and must not depend on MinIO-specific behavior. For local development in E0,
Compose pins the archived Bitnami build
`bitnamilegacy/minio:2025.7.23-debian-12-r5`, which was verified to serve the
MinIO API and health endpoint. This is an explicit local-dev tradeoff: it
keeps the MinIO-compatible API while upstream community images are
unavailable. Swapping to SeaweedFS, Garage, or a managed S3 endpoint is a
configuration/Compose change, not an application rewrite.

### 5. Repository layout

```text
.
├── .github/workflows/ci.yml       # CI quality gates
├── .specify/                      # spec-kit templates, scripts, constitution
├── .opencode/commands/            # spec-kit slash commands (gitignored)
├── compose.yaml                   # Postgres, MinIO-compatible S3, ClickHouse
├── docs/
│   ├── adrs/                      # architecture decision records
│   └── eval-results.md            # E5 manual golden evaluation results
├── specs/
│   └── 001-foundation/            # this epic's spec, plan, tasks, quickstart
├── src/shop_pulse/
│   ├── __init__.py
│   ├── api/                       # FastAPI routes (E1, E5)
│   ├── agent/                     # OpenAI-compatible client, SQL validator (E5)
│   ├── contracts/                 # Pydantic data contracts (E1)
│   ├── core/                      # settings, logging (E1+)
│   └── pipeline/                  # Bronze/Silver/Gold logic, testable (E2–E4)
├── dags/                          # thin Airflow DAGs (E2)
├── infra/                         # service init/config assets (E2–E4)
├── tests/
│   ├── unit/                      # fast, no external services
│   └── integration/               # requires Compose services
├── Makefile                       # developer shortcuts
├── pyproject.toml
├── uv.lock
├── .env.example
└── .pre-commit-config.yaml
```

Planned packages (`api/`, `agent/`, etc.) are created when their epic begins;
E0 creates only the package root and a smoke test so every quality gate runs.

## Consequences

### Positive

- One Python version across local, CI, and Airflow avoids version drift.
- S3 API boundary prevents lock-in to an unmaintained local image.
- Thin DAGs and importable pipeline functions make TDD practical without
  Airflow running.
- A small E0 Compose stack starts quickly and gives a clean base for E2.

### Negative / Tradeoffs

- The pinned Bitnami MinIO image is archived and will not receive upstream
  fixes; it is acceptable only for local development. Revisit before release
  or replace with another S3-compatible service.
- Python is constrained to 3.13 until the official Airflow image moves.
- Adding new top-level packages or services requires an ADR.

## Alternatives Considered

- **Python 3.14 to match other local projects**: rejected because the official
  Airflow runtime image ships Python 3.13; one runtime is simpler than two.
- **Build MinIO from source or use `latest` image**: rejected; upstream is
  unmaintained/source-only and an unpinned local image is not reproducible.
- **Use Pandas as both Silver engine and orchestrator logic**: rejected for
  v1; DuckDB gives Parquet-native SQL, spilling, and simpler TDD. Pandas is
  still compared explicitly in the E3 ADR.
- **Add Airflow, Kafka, and API containers in E0**: rejected as premature;
  it would slow local bootstrapping and violate the lean E0 scope.

## Compliance

- Constitution Principle II (Prescribed Stack and Runtime): satisfied.
- Constitution Principle V/VI (ADR before implementation): this ADR is
  committed together with the E0 infrastructure skeleton.
- Constitution "Scope Guardrails": E0 implements infrastructure only; no
  application or pipeline code is introduced.
