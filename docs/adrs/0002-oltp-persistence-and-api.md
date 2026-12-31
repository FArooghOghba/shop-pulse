# ADR 0002: OLTP Persistence, Contracts, API, and Seed CLI

- **Status**: Accepted
- **Date**: 2026-12-31
- **Feature**: 002-orders-oltp
- **Deciders**: Project owner
- **Related**: [ADR-0001](./0001-stack-and-layout.md),
  [plan.md](../../specs/002-orders-oltp/plan.md),
  [data-model.md](../../specs/002-orders-oltp/data-model.md),
  [HTTP API contract](../../specs/002-orders-oltp/contracts/http-api.md),
  [Seed CLI contract](../../specs/002-orders-oltp/contracts/seed-cli.md)

## Context

E1 adds the operational source for ShopPulse: an immutable product catalog and
price history, orders with line-level price snapshots, line-level refunds, and
incremental change feeds for E2 extraction. The repository already provides the
Python 3.13 `src/shop_pulse` package, the FastAPI/Pydantic v2/PostgreSQL stack
selected in ADR-0001, and a pinned PostgreSQL 16 Compose service on
`127.0.0.1:5433` (database `shoppulse`). E1 introduces new persistence
machinery, a package layout for OLTP code, and a local seed command that must
also inject controlled anomalies into the same source tables. Those choices
must be recorded before any code under `src/shop_pulse/` or `alembic/` changes.

The main constraints are:

- exact `Decimal` money and UTC timestamps;
- atomic writes with idempotent replay/conflict semantics;
- refund balance correctness under concurrent requests;
- deterministic, rerunnable seed data whose controlled anomalies are visible to
  normal extraction without weakening the HTTP API;
- duplicate-free, gap-free incremental feeds; and
- v1 scope discipline: no Airflow, lake, warehouse, AI, Kafka/CDC, dashboards,
  auth, or cloud deployment in E1.

## Decision

### 1. Persistence stack and database reuse

Use **synchronous SQLAlchemy 2.x** ORM sessions with **psycopg 3**
(`postgresql+psycopg://`) and **Alembic** migrations on the existing
PostgreSQL 16 Compose service. The application database remains `shoppulse` by
default; integration tests use a dedicated `shoppulse_test` database created
and migrated by the integration fixture and never touch the developer database.

- Business data models are SQLAlchemy declarative models with explicit
  structural constraints and feed/history indexes.
- Alembic owns schema creation and upgrades; the baseline migration creates all
  five tables (`products`, `price_changes`, `orders`, `order_lines`, `refunds`)
  and is reproducible from a fresh database.
- Synchronous sessions are used deliberately so multi-step transaction
  boundaries, row locks, and tests remain explicit and simple.

### 2. Package layout and module boundaries

Extend the existing single `src/` package with four bounded packages and a root
Alembic directory:

```text
alembic/                      # env.py, script template, versions/0001 baseline
src/shop_pulse/
  core/                       # environment settings and injectable UTC clock
  contracts/                  # Pydantic v2 request/response and feed contracts
  oltp/                       # SQLAlchemy models, DB primitives, migrations-free
                              # domain services, errors, cursor codec, feeds, seed
  api/                        # FastAPI app factory, dependencies, error handlers
    routes/                   # thin HTTP adapters only
tests/unit/{core,contracts,oltp,api}/
tests/integration/            # PostgreSQL + API integration tests (marked integration)
```

- `core/` contains configuration (`POSTGRES_*`, optional `DATABASE_URL`,
  `SHOP_CURRENCY`) and a single UTC clock helper that can be injected in tests.
- `contracts/` owns money/timestamp/identifier validation and resource DTOs.
- `oltp/` owns persistence and domain rules; it must be importable and testable
  without FastAPI or an HTTP server.
- `api/` owns HTTP routing, dependency wiring, status codes, and the shared
  error envelope. Route handlers do not contain business validation.
- `alembic/` lives at repository root alongside `alembic.ini`.

### 3. Route/service boundary and error contract

Use a FastAPI app factory with synchronous route handlers and dependency
injection. Routes parse/validate input through Pydantic contracts, call domain
service functions from `shop_pulse.oltp`, and serialize response DTOs.

- All domain endpoints live under `/api/v1`; `GET /health` is unversioned and
  checks database connectivity.
- Domain services raise typed validation, not-found, conflict, and database
  errors; API error handlers translate them to the shared JSON envelope
  `{"error": {"code", "message", "details"}}` with `422`, `404`, `409`, and
  `503` status semantics.
- Unknown request fields are forbidden by contracts. Service/domain rules, not
  HTTP handlers, enforce effective pricing, currency matching, refund
  balances, and idempotency.

### 4. Structural database constraints vs service-enforced business rules

PostgreSQL enforces **structural integrity only**: primary keys, foreign keys
(including the composite `refunds(order_id, line_number)` reference to
`order_lines`), `NOT NULL`, column types and precision, unique business keys,
identity recording sequences, and query indexes. Business rules such as
positive money/quantity, total equality, price snapshot equality, refundable
balance limits, and timestamp ordering are enforced in write contracts and
services, not by database `CHECK` constraints.

This boundary is deliberate: the local seed CLI must persist documented
controlled anomalies into the same source tables so downstream extraction and
quarantine logic can observe them. Structural keys and foreign keys remain
intact for anomalies, while normal API writes always pass strict business
validation. No HTTP endpoint or API flag exposes the privileged anomaly path.

### 5. Strict write contracts vs format-only read DTOs

Separate write/create validation from read serialization:

- **Write/create contracts** enforce all format and business rules, including
  positivity/range checks, cross-field total checks, discount bounds, currency
  format, and unknown-field rejection.
- **Read DTOs and response serializers** enforce only canonical formats, types,
  UTC timestamp normalization, identifier normalization, and required field
  presence. They do not apply write-only positivity or cross-field business
  validation.

Format-valid anomaly values persisted by the local seed writer (for example
`Product.current_price <= 0`, `PriceChange.price <= 0`,
`OrderLine.quantity <= 0`, `OrderLine.unit_price <= 0`, or mismatched order
totals) must serialize through resource and feed endpoints as canonical
two-decimal money strings and ISO UTC timestamps without returning `500`.

### 6. Isolated anomaly price-change targets

`non_positive_price_change` anomalies must target either:

- dedicated anomaly-only SKUs that have no clean order lines, or
- an `effective_at` strictly after every clean order for the affected SKU.

This keeps clean order-line effective-price invariants true even though the
affected product may derive a non-positive `current_price`. Every anomaly is
recorded deterministically in the seed manifest with its type and record
identity.

### 7. Single captured source clock

Each create/transaction captures **one source clock instant** and uses it for
both business-time validation and the assigned `recorded_at`. Accepted records
satisfy:

- `Product.created_at <= recorded_at`
- `PriceChange.effective_at <= recorded_at`
- `Order.ordered_at <= recorded_at`
- `Refund.refunded_at <= recorded_at`

The clock helper is injectable for deterministic unit/integration tests.
Business timestamps must be timezone-aware and are stored/returned in UTC.
Because validation and `recorded_at` share the same captured instant, a
request cannot be accepted against a later clock value than the one recorded.

### 8. Idempotency, conflicts, and row locking

Unique database identifiers are the final authority:

- `products.sku`, `price_changes.change_id`, `orders.order_id`, and
  `refunds.refund_id` are primary keys; `change_id` is globally unique across
  products.
- Idempotency lookup and normalized payload comparison happen inside the same
  transaction and **before** current-state business validation, so replaying
  an accepted order/refund still returns the original resource after later
  prices change or a line becomes fully refunded.
- Identical replay returns `200` with the stored resource without inserting
  rows; conflicting reuse returns `409` and leaves existing data unchanged.
- Order creation, line inserts, and validation commit atomically with no
  partial rows on failure.
- Refund creation locks the target order-line row with `SELECT ... FOR UPDATE`,
  sums existing refunds, validates the remaining balance, and inserts in one
  transaction so concurrent requests cannot over-refund.

### 9. Keyset incremental feeds

Each root table (`products`, `price_changes`, `orders`, `refunds`) exposes a
feed ordered by `(recorded_at ASC, recorded_seq ASC)`, where `recorded_at` is
source-assigned and `recorded_seq` is a per-table identity sequence used as a
deterministic tie-breaker.

- Cursors are opaque base64url-encoded JSON objects containing the last
  returned `(recorded_at, recorded_seq)` pair; cursors are validated strictly
  on decode and rejected as `422` when malformed/tampered.
- Queries use strict keyset comparison
  `(recorded_at, recorded_seq) > (cursor_at, cursor_seq)`, with `limit` between
  1 and 500 (default 100).
- `next_cursor` is present only when at least one later matching row exists;
  otherwise it is `null`.
- Order feed items include lines sorted by `line_number ASC`. Product reads
  derive `current_price` from the latest effective price change (recording-
  sequence tie-break).

### 10. Local deterministic seed CLI

Provide a local-only command, `shop-pulse-seed`, also runnable as
`python -m shop_pulse.oltp.seed`. It is never exposed through the HTTP API.

- Options: `--seed` (default `42`), `--days` (default `180`), `--end-date`
  (default yesterday UTC), `--profile` (`default` or `small`, default
  `default`), and optional `--manifest` path.
- All randomness comes from `random.Random(seed)` with fixed UTC date logic; no
  `Faker`, random UUIDs, or wall-clock randomness.
- The `default` profile generates 120 products, 3,000 orders, at least 5,000
  order lines, 600 refunds, 900 explicit price changes, and 24 controlled
  anomalies (4 of each required type); `small` is reduced but includes all
  behaviors and 6 anomalies (1 of each type).
- Clean records are written through normal contracts/services. Controlled
  anomalies are written through a local privileged writer that keeps structural
  keys/FKs/types intact, and are included in the same source tables, feeds, and
  manifest.
- Persistence is atomic and idempotent: identical reruns insert nothing new and
  preserve counts/checksums; conflicting existing identifiers abort with no
  changes.
- The manifest is printed as JSON to stdout, includes exact schema keys,
  counts, anomaly descriptors, and SHA-256 checksums over canonical rows sorted
  by primary key excluding `recorded_at`/`recorded_seq`, and is optionally
  written atomically to `--manifest`.
- Database and `SHOP_CURRENCY` settings are read from the same environment as
  the service; URLs and secrets are never printed.

## Consequences

### Positive

- One explicit transactional model supports atomic orders/refunds, row locking,
  and deterministic replay/conflict behavior without extra infrastructure.
- Structural DB constraints keep data integrity and migration reproducibility
  while the local seed path can still produce controlled anomalies visible to
  extraction.
- Read DTOs with format-only validation prevent anomaly-driven 500s and keep
  resource/feed responses canonical.
- Capturing one clock instant removes timestamp-validation races and makes
  `*_at <= recorded_at` invariants reliable and testable.
- Keyset feeds with a sequence tie-breaker are stable under concurrent inserts
  and shared recording timestamps.
- The seed CLI is deterministic, idempotent, and isolated from the HTTP attack
  surface.

### Negative / Tradeoffs

- Business `CHECK` constraints are intentionally absent from PostgreSQL, so
  correctness depends on API contracts/services and the seed CLI's narrow
  anomaly writer.
- Synchronous SQLAlchemy limits raw request concurrency, which is acceptable for
  local single-tenant E1 and simplifies correctness tests.
- Integration tests require the PostgreSQL service and a separate test
  database; unit tests stay fast via fakes and pure metadata tests.
- Two representations (write vs read contracts) add code but make the anomaly
  readability boundary explicit and testable.

## Alternatives Considered

- **Async SQLAlchemy + asyncpg**: rejected for E1; local traffic is low and
  async session/lifespan complexity is not justified for the transactional
  guarantees needed.
- **Raw psycopg SQL only**: rejected; SQLAlchemy gives typed models, constraints,
  relationships, and `FOR UPDATE` support with less mapping boilerplate.
- **SQLite for tests**: rejected; it does not faithfully exercise PostgreSQL
  `NUMERIC`, `TIMESTAMPTZ`, identity columns, or row-lock semantics.
- **Database business `CHECK` constraints**: rejected because they would block
  documented seed anomalies or require disabling constraints; structural
  constraints plus service validation preserve both goals.
- **Separate anomaly tables or an API `force_anomaly` flag**: rejected; a
  separate table bypasses the real extraction path, and an HTTP bypass weakens
  security and contracts.
- **Offset or timestamp-only feed pagination**: rejected; offsets drift and
  timestamp-only cursors duplicate/skip rows with shared `recorded_at` values.
- **`Faker`/random UUIDs in seed generation**: rejected; seed data and
  checksums must be reproducible across runs and library versions.
- **Always returning `201` for idempotent replays**: rejected; `200` vs `201`
  gives clients and tests exact replay semantics.
- **Placing business logic in FastAPI routes**: rejected; it violates the
  vertical-slice boundary and makes domain behavior untestable without HTTP.

## Compliance

- **Principle I (Vertical-Slice Modular Architecture)**: package boundaries keep
  routes thin and domain logic importable in `oltp/`/`contracts/`.
- **Principle II (Prescribed Stack and Runtime)**: Python 3.13, FastAPI,
  Pydantic v2, PostgreSQL 16, SQLAlchemy 2, psycopg 3, Alembic, and uv are used;
  no extra infrastructure service is added.
- **Principle III (Test-First Development)**: every behavioral change proceeds
  through adjacent Red/Green commits under HITL.
- **Principle IV (Data Correctness and Idempotency)**: `Decimal` money, UTC
  timestamps, atomic transactions, row locking, unique identifiers, and stable
  cursors are central to this decision.
- **Principle V (Security and Governed AI)**: no AI in E1; credentials remain in
  environment variables; the privileged anomaly writer is local-only.
- **Principle VI (Spec-Driven, Traceable Delivery)**: this ADR is committed
  before any file under `src/shop_pulse/` or `alembic/` changes, and each task
  is checked off with HITL approval.
- **Principle VII (Quality Gates and Simplicity)**: the design uses the
  smallest synchronous stack that satisfies the spec; no cache, queue, async
  stack, or extra service is introduced.
