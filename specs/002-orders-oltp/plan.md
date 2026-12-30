# Implementation Plan: Orders, Refunds, and Price-Change OLTP Source

**Branch**: `002-orders-oltp` | **Date**: 2026-12-30 | **Spec**:
[spec.md](./spec.md)

**Input**: Feature specification from `specs/002-orders-oltp/spec.md` plus the
completed clarification session of 2026-12-30.

## Summary

Build the E1 OLTP source as a single Python 3.13 package slice: Pydantic v2
request/response contracts, a service layer enforcing pricing, refund, and
idempotency rules, a PostgreSQL schema managed by Alembic, a minimal FastAPI
service under `/api/v1`, and a deterministic local seed CLI. The source stores
immutable product, price-history, order, order-line, and refund records;
provides cursor-paginated incremental feeds for E2 extraction; and keeps its
controlled-anomaly writer strictly in the local CLI, never in the HTTP API.

## Technical Context

**Language/Version**: Python 3.13 (`>=3.13,<3.14`)

**Primary Dependencies**: FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy
2.x (synchronous), psycopg 3 (`postgresql+psycopg://`), Alembic, Uvicorn;
development/testing: pytest, httpx (for FastAPI `TestClient`), ruff,
mypy --strict, pre-commit. No Airflow, lake, warehouse, or LLM dependency is
added in E1.

**Storage**: Existing Compose PostgreSQL 16 on `127.0.0.1:5433`, database
`shoppulse`. A separate integration-test database (for example
`shoppulse_test`) is created and migrated by the integration fixture; the
developer's seeded database is never modified by tests.

**Testing**: pytest. Fast unit tests (`-m "not integration"`) cover
configuration, DB engine/session primitives with fakes, model metadata,
contracts, cursor codec, API wiring, CLI option handling, and pure generator
determinism/manifests without external services. Integration tests
(`-m integration`) run against PostgreSQL for migrations, constraints,
product/order/refund service behavior, transactions, idempotency/conflicts,
concurrent refund locking, feeds, and persisted seed data. CI adds a
PostgreSQL 16 service container and runs both suites; local `make check` stays
unit-only and `make test-integration` runs the Compose-backed suite.

**Target Platform**: Linux/macOS developer machine with Docker Compose v2;
GitHub Actions `ubuntu-latest`.

**Project Type**: Single `src/` Python package exposing a local HTTP service
and a local CLI.

**Performance Goals**: Default seed profile (120 products, 3,000 orders,
≥5,000 lines, 600 refunds, 900 explicit price changes, 24 anomalies) completes
in under 60 seconds on a normal developer machine and twice with identical
business content checksums. Feed pages are bounded by `limit` (1–500, default
100) and keyset queries use `(recorded_at, recorded_seq)` indexes. No stricter
HTTP latency target is specified for local single-user use.

**Constraints**: Exact `Decimal` money and UTC timestamps; one configured shop
currency (default `USD`); no auth/PII; immutable products apart from price
history; immutable orders/refunds; anomalies visible in normal source tables
and feeds but writable only by the local seed CLI; write contracts strictly
enforce business rules while read DTOs serialize format-valid stored anomaly
values without applying write-only validation; anomaly price changes target
isolated SKUs or post-date clean orders; one captured source clock instant per
transaction enforces business timestamps `<= recorded_at`; no orchestration,
pipeline, warehouse, AI, Kafka/CDC, clickstream, dashboard, or cloud scope in
E1; secrets stay in environment variables only.

**Scale/Scope**: 5 persisted entity tables (`products`, `price_changes`,
`orders`, `order_lines`, `refunds`), one versioned migration baseline, one
FastAPI app with resource/feed endpoints, one seed CLI with `default` and
`small` profiles, and two documented interface contracts. Default profile meets
or exceeds FR-019: ≥100 products, ≥2,000 orders, ≥5,000 lines, ≥400 refunds,
and ≥600 price changes over 180 days.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Vertical-Slice Modular Architecture**: PASS — code stays in
  `src/shop_pulse/` with explicit `api/`, `contracts/`, `core/`, and `oltp/`
  boundaries. Route handlers stay thin; pricing, refund, idempotency, cursor,
  and seed rules live in importable service modules testable without FastAPI or
  a scheduler.
- **II. Prescribed Stack and Runtime**: PASS — Python 3.13, FastAPI, Pydantic
  v2, PostgreSQL, uv, ruff, mypy strict, pytest, pre-commit, and Compose are
  used as prescribed. No new infrastructure service or Airflow code is added.
- **III. Test-First Development**: PASS — every behavior has an adjacent Red
  Given-When-Then task commit followed by a separate Green task commit; unit
  tests have no external services; PostgreSQL tests are marked `integration`;
  CI runs both suites locally and on GitHub Actions.
- **IV. Data Correctness and Idempotency**: PASS — `Decimal` money, UTC
  `TIMESTAMPTZ`, database unique keys plus payload comparison for idempotent
  replay/conflict, row-level locking on refund creation, atomic order/refund
  transactions, immutable price snapshots, deterministic seeded checksums, and
  keyset feed pagination with a sequence tie-breaker.
- **V. Security and Governed AI**: PASS — no AI in E1; no PII (synthetic
  customer references only); credentials and settings come from environment
  variables with gitignored `.env`; localhost binds remain; the anomaly writer
  is a local CLI path not exposed over HTTP.
- **VI. Spec-Driven, Traceable Delivery**: PASS — spec, clarifications,
  research, data model, contracts, plan, and quickstart are authored before
  code. ADR-002 records the OLTP persistence/API design before implementation.
  Each Red/Green task pair uses the HITL gates; the Green commit checks off its
  paired Red task and Green task in `tasks.md`.
- **VII. Quality Gates and Simplicity**: PASS — synchronous SQLAlchemy on the
  existing single Postgres service is the simplest design satisfying
  transactional correctness; no cache, queue, async stack, or extra service is
  introduced.

No constitution violations or complexity exceptions are required.

### Post-Design Re-Check

After Phase 1 design, the same gates still pass. The schema keeps structural
integrity in PostgreSQL while enforcing business rules in contracts/services so
the documented anomaly fixtures can live in the same tables without weakening
API validation. The feed cursor and seed manifest designs are covered by
research decisions and contracts. No unresolved `NEEDS CLARIFICATION` items
remain.

## Project Structure

### Documentation (this feature)

```text
specs/002-orders-oltp/
├── spec.md
├── plan.md              # This file
├── research.md          # Phase 0 decisions and alternatives
├── data-model.md        # Phase 1 entities, constraints, validation matrix
├── quickstart.md        # Phase 1 runnable validation guide
├── contracts/
│   ├── http-api.md      # REST resources, feeds, errors, idempotency
│   └── seed-cli.md      # Seed options, profiles, manifest, exit codes
└── tasks.md             # Created by /speckit.tasks (not this command)
```

### Source Code (repository root)

```text
alembic.ini
alembic/
├── env.py
├── script.py.mako
└── versions/
    └── 0001_oltp_baseline.py

src/shop_pulse/
├── __init__.py
├── core/
│   ├── __init__.py
│   ├── config.py            # Settings: POSTGRES_*, DATABASE_URL, SHOP_CURRENCY
│   └── time.py              # UTC now/clock helper boundary for testability
├── contracts/
│   ├── __init__.py
│   ├── common.py            # Money, identifiers, timestamps, error envelope
│   ├── products.py          # Product/price create & read contracts
│   ├── orders.py            # Order/line create & read contracts
│   ├── refunds.py           # Refund create & read contracts
│   └── feeds.py             # Feed page/cursor query contracts
├── oltp/
│   ├── __init__.py
│   ├── db.py                # Engine/session factory and transaction helper
│   ├── models.py            # SQLAlchemy tables, FKs, unique keys, indexes
│   ├── errors.py            # Domain validation/conflict/not-found errors
│   ├── cursors.py           # Opaque base64url JSON cursor encode/decode
│   ├── products.py          # Product creation and price-history service
│   ├── orders.py            # Order validation and atomic persistence
│   ├── refunds.py           # Refund validation, row lock, balance check
│   ├── feeds.py             # Keyset feed queries for four collections
│   └── seed.py              # Deterministic generator, manifest, CLI entry point
└── api/
    ├── __init__.py
    ├── app.py               # FastAPI app factory and lifespan
    ├── deps.py              # Settings/session/clock dependencies
    ├── errors.py            # Exception handlers -> shared error envelope
    └── routes/
        ├── __init__.py
        ├── health.py
        ├── products.py
        ├── orders.py
        ├── refunds.py
        └── feeds.py

tests/
├── unit/
│   ├── core/
│   │   ├── test_config.py
│   │   └── test_time.py
│   ├── contracts/
│   │   ├── test_common.py
│   │   ├── test_products.py
│   │   ├── test_orders.py
│   │   ├── test_refunds.py
│   │   └── test_feeds.py
│   ├── oltp/
│   │   ├── test_db.py
│   │   ├── test_models.py
│   │   ├── test_cursors.py
│   │   ├── test_seed.py
│   │   └── test_seed_cli.py
│   └── api/
│       └── test_app.py
└── integration/
    ├── conftest.py          # Test database setup, migrations, app client
    ├── test_migrations.py
    ├── test_products.py
    ├── test_price_changes.py
    ├── test_products_api.py
    ├── test_price_changes_api.py
    ├── test_orders.py
    ├── test_orders_api.py
    ├── test_refunds.py
    ├── test_concurrency.py
    ├── test_refunds_api.py
    ├── test_seed.py
    ├── test_feeds.py
    └── test_feeds_api.py

docs/adrs/0002-oltp-persistence-and-api.md
```

Also updated during implementation: `pyproject.toml`/`uv.lock` (dependencies,
`shop-pulse-seed` script), `.env.example` (`SHOP_CURRENCY=USD`), `Makefile`
(`db-migrate`, `test-integration`, `seed` targets), `.github/workflows/ci.yml`
(PostgreSQL 16 service and integration test step), and README E1 usage notes.

**Structure Decision**: Extend the existing single-project `src/` layout with
the `core/`, `contracts/`, `oltp/`, and `api/` packages planned in ADR-001 and
a root `alembic/` migration directory. ADR-002 records these additions,
synchronous SQLAlchemy/psycopg/Alembic, the service/route boundary, cursor
format, and seed CLI before production code is written.

## Phase 0: Outline & Research

Research is complete in [research.md](./research.md), with all choices
resolved. Key outcomes:

| Topic | Decision |
|---|---|
| Persistence | Synchronous SQLAlchemy 2.x + psycopg 3 + Alembic on existing PostgreSQL 16 |
| API | FastAPI app factory, thin routes, Pydantic v2 strict contracts, shared error envelope |
| Money/time | Two-decimal money strings backed by `Decimal`/`NUMERIC(14,2)`; UTC-aware ISO timestamps |
| Idempotency | DB unique identifiers + normalized payload comparison; refund line row lock |
| Anomaly boundary | Structural constraints in DB; business rules in contracts/services; local privileged seed writer |
| Feeds | Keyset cursor over `(recorded_at, recorded_seq)` with opaque base64url JSON cursor |
| Config | `POSTGRES_*` composition plus optional `DATABASE_URL`; `SHOP_CURRENCY=USD` |
| Seed | `shop-pulse-seed` local CLI, seeded `random.Random`, fixed UTC range, JSON manifest with SHA-256 checksums |
| Testing | Fast unit tests + marked PostgreSQL integration tests; CI Postgres service; TDD HITL workflow |
| Governance | ADR-002 created before any implementation code |

## Phase 1: Design & Contracts

Generated artifacts:

- [data-model.md](./data-model.md) — entity/table definitions, relationships,
  structural constraints, feed ordering, anomaly fixtures, and validation
  matrix.
- [contracts/http-api.md](./contracts/http-api.md) — endpoint paths, request
  and response resources, error envelope, status codes, idempotency semantics,
  and feed pagination.
- [contracts/seed-cli.md](./contracts/seed-cli.md) — CLI options, profiles,
  deterministic/idempotent behavior, manifest schema, and exit codes.
- [quickstart.md](./quickstart.md) — end-to-end local setup and validation
  scenarios mapped to the spec's success criteria.

## Implementation Sequence (for `/speckit.tasks`)

Tasks will be ordered by dependency and split into one Red/Green pair per
atomic task:

1. ADR-002 and dependency/config scaffolding (including settings, `SHOP_CURRENCY`,
   and `.env.example`) with unit coverage.
2. Database models, migration baseline, and fresh-database initialization.
3. Money/timestamp/idempotency contracts and entity request/response models.
4. Product and price-history services and API endpoints.
5. Order validation, pricing lookup, atomic persistence, and API endpoints.
6. Refund validation, row locking, balance invariant, and API endpoints.
7. Deterministic generator, manifest, privileged anomaly writer, CLI, and
   idempotent reruns.
8. Incremental feed cursor codec, keyset queries, and feed endpoints.
9. CI PostgreSQL service/integration test job, Makefile targets, and README
   quickstart alignment.

## Complexity Tracking

No violations. Every addition is required by the spec or constitution; no
complexity exception is requested.
