# ShopPulse Constitution

## Core Principles

### I. Vertical-Slice Modular Architecture

The platform MUST be organized around one end-to-end vertical slice: orders,
refunds, and product price changes. Code lives in a single importable package
under `src/shop_pulse/`, with clear boundaries between API/contracts, pipeline
logic, warehouse access, and the AI analytics layer. Airflow DAGs MUST remain
thin orchestration wrappers; transform and validation logic MUST be importable
and testable without a running scheduler. Business logic belongs in dedicated
modules, never in DAG definitions or route handlers.

### II. Prescribed Stack and Runtime

The v1 stack is fixed unless amended through an ADR:

- **Language:** Python 3.13 (`>=3.13,<3.14`), aligned with the official
  `apache/airflow:3.4.1-python3.13` image used in E2. Airflow runs in its own
  container, not in the project virtual environment.
- **Package manager:** `uv` exclusively. `uv.lock` is committed; CI uses
  `uv sync --locked`.
- **OLTP:** FastAPI with Pydantic v2 contracts backed by PostgreSQL.
- **Orchestration:** Apache Airflow (Docker Compose, local executor).
- **Lake:** Parquet files in an S3-compatible object store (MinIO-compatible
  API locally), partitioned by date.
- **Silver transform engine:** DuckDB. Pandas and Polars are evaluated in an
  ADR but are not a second implementation engine.
- **Gold warehouse:** ClickHouse with a denormalized wide mart,
  `ReplacingMergeTree`, monthly partitions, and a query-driven `ORDER BY`.
- **AI analytics:** FastAPI `POST /api/v1/ask` using an OpenAI-compatible LLM
  client configured by base URL, API key, and model so any free-tier provider
  can be used for the manual golden evaluation.
- **Local runtime:** Docker and Docker Compose. CI and quality gates run on
  Python 3.13 with `ruff`, `mypy --strict`, `pytest`, and `pre-commit`.

Deferred for v1 and prohibited without a new ADR: Kafka/CDC, clickstream
events, a semantic-layer engine, dashboards, and cloud deployment. They are
documented as future work only.

### III. Test-First Development (NON-NEGOTIABLE)

Test-Driven Development is mandatory and strictly interleaved Red → Green.
For every atomic task, failing Given-When-Then tests MUST be written and
confirmed failing before any implementation code exists, then committed in a
dedicated Red test commit. The implementation that makes those tests pass MUST
be committed separately in a Green commit. A single commit MUST NOT mix new
tests and the implementation they validate. Tests MUST use the Given-When-Then
structure with clear Arrange/Act/Assert intent. Unit tests MUST be fast and
MUST NOT require external services. Tests that need Postgres, MinIO, or
ClickHouse MUST be marked `integration`. The LLM MUST be faked in CI; the real
10-question golden evaluation is a manual, documented run.

### IV. Data Correctness and Idempotency

Data MUST be correct before it is fast:

- Pydantic data contracts validate inputs at producer and pipeline boundaries.
- Fact grain MUST be stated explicitly (one row per order line before any
  aggregate).
- Money uses `Decimal`; timestamps are stored in UTC.
- Partition/date-based backfills MUST be deterministic and rerun-safe; tests
  assert identical row counts or checksums after a rerun.
- Malformed records MUST be written to a quarantine output with error reasons;
  silent drops are prohibited.
- SCD Type 2 product price history MUST support point-in-time lookup, and facts
  MUST store the price snapshot at order time rather than joining current price.
- `ReplacingMergeTree` deduplication is eventually consistent; queries that
  require exact deduplication MUST use `FINAL` or an explicit version-aware
  approach, documented with its tradeoff.

### V. Security and Governed AI

Secrets MUST come from environment variables and MUST NOT be committed. Local
defaults in Compose are non-production development credentials only. The AI
layer MUST query only the governed ClickHouse Gold mart through a read-only
database user with enforced timeouts, row-scan limits, and quotas. Generated
SQL MUST pass a `sqlglot` AST validator (single `SELECT`, allowlisted tables,
no table functions or system tables) and use bounded retries (at most two).
Every `/ask` request MUST be audit-logged: question, generated SQL, attempts,
status, row count, and latency. Raw PII MUST NOT be exposed to the LLM.

### VI. Spec-Driven, Traceable Delivery

Every epic MUST start with a spec in `specs/`, followed by a plan and an atomic
task list before implementation. Significant architectural choices MUST be
recorded in `docs/adrs/` before code depends on them. Work MUST be executed one
atomic spec task at a time; each completed task yields a dedicated Red test
commit followed by a separate Green implementation commit (for example
`test: [001-foundation] ...` then `feat: [001-foundation] ...`). Completed
tasks MUST be checked off in `tasks.md`.

**Human-in-the-Loop (HITL) gate:** Before every commit, the agent MUST stage
the files, show the staged diff and a proposed conventional commit message, and
pause. The agent MUST wait for the user's explicit `Approved` response before
committing and moving to the next step. This gate applies to both Red test
commits and Green implementation commits. Silence or a general `continue` is
not approval.

**Architecture Notes:** Whenever the agent proposes implementation code, it
MUST include a short Architecture Note naming the SOLID principles and GoF
design patterns used, or explicitly stating that none apply.

### VII. Quality Gates and Simplicity

Every change MUST pass `ruff` (check and format), `mypy --strict`, and tests,
enforced by `pre-commit` and GitHub Actions CI. Public functions and module
boundaries require type annotations. Choose the simplest design that satisfies
the spec; reject unrequested complexity and keep scope inside the approved v1
cut line.

## Additional Constraints

### Architectural Decision Records

Significant choices MUST be documented in `docs/adrs/NNNN-*.md` with Context,
Decision, Consequences, and Alternatives Considered. Coding ahead of a required
ADR is a compliance violation.

### Runtime, Secrets, and Infrastructure

- `.env` is gitignored; `.env.example` is committed and contains local-only
  values or placeholders.
- Docker images are pinned; ports bind to `127.0.0.1`; services declare health
  checks and named volumes.
- `compose.yaml` stays lean: Postgres, S3-compatible storage, and ClickHouse in
  E0; Airflow is added in E2 with its own pinned image.
- Upstream MinIO community images are no longer published; the S3 API is the
  boundary. The pinned local image choice MUST be recorded in an ADR and easy
  to swap for another S3-compatible service.

### Scope Guardrails for v1

The release target is a working, tested 2–3 week solo build. Features outside
the approved E0–E6 plan MUST be deferred rather than added opportunistically.
Kafka/CDC, clickstream ingestion, dashboards, multi-tenant auth, and cloud
deployment are explicitly out of scope.

## Development Workflow & Review Process

Every task generated by spec-kit follows this lifecycle:

1. **Parse Task:** Read the next atomic task from `specs/<feature>/tasks.md`.
2. **Architect:** Write or update an ADR if the task introduces a significant
   choice or pattern.
3. **Red — Test First:** Write the `pytest` test(s) in Given-When-Then form,
   confirm they fail, stage the test files, present the staged diff and a
   proposed conventional commit message, and pause. Commit the Red test commit
   only after explicit `Approved`.
4. **Green — Implement:** Write the minimum code required to make the tests
   pass.
5. **Validate:** Run `uv run pytest`, `uv run pre-commit run --all-files`, and
   any relevant Compose check. Do not stage for approval or proceed until all
   gates pass.
6. **Green Commit and Track:** Check off the completed task in `tasks.md`
   alongside the implementation. Stage the changes, present the staged diff, a
   proposed conventional commit message, and an Architecture Note (SOLID
   principles and GoF patterns used, or explicitly none apply), and pause.
   Commit the Green commit only after explicit `Approved`.
7. **Iterate:** Stop and await user approval or explicit direction before
   starting the next task.

No task may skip steps, reorder test and implementation, bundle multiple
independent tasks into one commit, or combine Red and Green changes in one
commit.

## Governance

This constitution supersedes all other development practices for ShopPulse.

- **Amendments:** Any change to these principles MUST be documented, approved
  by the project owner, and accompanied by a migration plan for affected code.
- **Versioning:** Semantic versioning: MAJOR for principle removals or
  incompatible redefinitions, MINOR for new principles or materially expanded
  guidance, PATCH for clarifications.
- **Compliance Review:** Every PR and review MUST verify constitution
  compliance. Complexity not justified by a spec requirement MUST be rejected.
- **Runtime guidance:** `AGENTS.md` and `README.md` describe commands and
  project context; they must not contradict this constitution.

**Version**: 1.1.0 | **Ratified**: 2026-12-30 | **Last Amended**: 2026-12-30
