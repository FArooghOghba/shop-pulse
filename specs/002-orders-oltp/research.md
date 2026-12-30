# Research: E1 OLTP Source, Contracts, and Seed Data

**Feature**: `002-orders-oltp` | **Date**: 2026-12-30 | **Spec**:
[spec.md](./spec.md)

All spec clarifications are resolved. This document records the technical
choices behind the implementation plan, with alternatives considered.

## 1. Persistence and migration stack

- **Decision**: SQLAlchemy 2.0 declarative ORM with synchronous sessions and
  psycopg 3 (`postgresql+psycopg://`), versioned schema migrations with
  Alembic, and the existing Compose PostgreSQL 16 service on `127.0.0.1:5433`.
- **Rationale**: The project is a local single-source OLTP service with a
  multi-step transactional domain (orders, refunds) and a CLI generator.
  Synchronous SQLAlchemy keeps transaction boundaries explicit, works cleanly
  in unit/integration tests, and supports row locking for concurrent refund
  protection without an async fixture stack. Alembic gives reproducible schema
  initialization required by FR-016.
- **Alternatives considered**:
  - Async SQLAlchemy + asyncpg: unnecessary for local single-tenant traffic and
    adds async test/lifespan complexity.
  - Raw psycopg SQL only: more manual mapping and migration wiring; SQLAlchemy
    gives typed models, constraints, and `select(...).with_for_update()`.
  - SQLite for tests: does not faithfully exercise PostgreSQL `NUMERIC`,
    `TIMESTAMPTZ`, identity columns, or row-lock semantics.

## 2. API and contract validation stack

- **Decision**: FastAPI with Pydantic v2 request/response contracts, thin route
  handlers, dependency injection via `Depends`, and a consistent JSON error
  envelope. Use synchronous route handlers and a FastAPI app factory.
- **Rationale**: FastAPI and Pydantic v2 are already prescribed in the
  constitution and ADR-001. Route handlers should translate HTTP only; business
  rules live in `shop_pulse.oltp` services so they are testable without a
  running server.
- **Alternatives considered**:
  - Putting validation/business logic in route functions: violates the
    vertical-slice boundary and makes TDD/tests slower.
  - Flask/Django: new stack with no advantage for this local API.

## 3. Exact money and timestamp representation

- **Decision**: All monetary values use Pydantic `Decimal` with a custom
  `Money` contract and JSON decimal strings with exactly two fractional digits
  (max 14 total digits); JSON numbers and floats are rejected. Timestamps are
  ISO-8601 timezone-aware values, normalized to UTC, stored in PostgreSQL
  `TIMESTAMPTZ`, and serialized as UTC (`Z`).
- **Rationale**: Decimal strings avoid binary float drift at API boundaries,
  satisfy FR-012/FR-013, and make fee/discount/refund arithmetic deterministic.
  UTC normalization gives stable ordering and deterministic checksums.
- **Alternatives considered**:
  - JSON numbers/floats: can silently round values and fail exact equality
    tests.
  - Storing integer cents only: simpler math but less explicit in contracts and
    migrations; Decimal strings map directly to `NUMERIC(14,2)`.

## 4. Idempotency and concurrency strategy

- **Decision**: Enforce client identifiers with database unique constraints
  (`products.sku`, `price_changes.change_id`, `orders.order_id`,
  `refunds.refund_id`). On duplicate writes, compare normalized payloads inside
  the transaction: identical content returns the existing resource; different
  content raises a conflict. Refund creation locks the target order-line row
  (`SELECT ... FOR UPDATE`) before summing existing refunds so concurrent
  over-refund attempts serialize and the invariant always holds.
- **Rationale**: Application check-then-insert alone is racy across requests.
  Database uniqueness gives the final authority for idempotency, while row
  locking gives a simple correctness guarantee for refund remainders.
- **Alternatives considered**:
  - In-memory locks: fail across multiple worker processes and restarts.
  - Optimistic retries alone: more complex and still needs a final constraint.
  - Accepting concurrent over-refunds and quarantining later: violates
    FR-009 and would let the source itself create invalid state.

## 5. Schema constraint boundary for controlled anomalies

- **Decision**: Keep structural integrity in PostgreSQL: primary keys, foreign
  keys, `NOT NULL`, column types, and unique identifiers. Enforce business
  validation rules (positive quantity/price, total consistency, refund
  remaining balance, timestamp ordering) in the Pydantic contracts and service
  layer. The local `shop-pulse-seed` command gets a privileged direct writer
  for its small deterministic anomaly subset so invalid business values can be
  stored in the same tables and flow through extraction, while normal API
  writes always enforce contracts.
- **Rationale**: The spec requires anomalies to be visible to normal extraction
  and quarantine testing (clarification session) without weakening the public
  source interface (FR-020, FR-022). Keeping structural keys/foreign keys in the
  database still guarantees the generator's documented structural-integrity
  constraint.
- **Alternatives considered**:
  - Put business `CHECK` constraints in PostgreSQL: would block the documented
    anomaly fixtures or force disabling constraints.
  - Use a separate anomaly table/feed: rejected in clarification because the
    real extraction path would not see bad rows.
  - Expose an API `force_anomaly` flag: security/scope risk; rejected.

## 6. Incremental change feeds and deterministic cursors

- **Decision**: Each feed root table (`products`, `price_changes`, `orders`,
  `refunds`) has server-assigned `recorded_at TIMESTAMPTZ` and a monotonic
  per-table `recorded_seq BIGINT GENERATED ALWAYS AS IDENTITY`. Feeds order by
  `(recorded_at, recorded_seq)` and accept an opaque base64url JSON cursor
  encoding the last seen pair. Query uses keyset comparison
  `(recorded_at, recorded_seq) > (cursor_at, cursor_seq)` with `LIMIT` and
  returns `next_cursor` only when more rows exist; invalid cursors are
  validation errors.
- **Rationale**: Timestamp-only pagination can skip or duplicate rows when
  multiple writes share a timestamp; the sequence gives a stable tie-breaker.
  Keyset pagination is rerun-safe and works with concurrent inserts without
  offset drift. Order lines travel with their parent order resource because
  orders are immutable and the spec defines feeds at the resource level.
- **Alternatives considered**:
  - Offset/limit pagination: drifts when records are inserted between pages.
  - Timestamp-only cursor: ties can create duplicates/gaps.
  - One global cross-table sequence: convenient but complicates per-collection
    contracts and migration design; per-table sequence plus timestamp satisfies
    the requirement.

## 7. Configuration and database URL composition

- **Decision**: Use Pydantic Settings to read existing `POSTGRES_*` variables
  (user, password, db, port, host default `127.0.0.1`) and compose the
  SQLAlchemy URL, with an optional `DATABASE_URL` override for tests. Add
  `SHOP_CURRENCY=USD` to `.env.example`/settings and validate ISO 4217
  uppercase three-letter code. Secrets remain environment-only and `.env`
  stays gitignored.
- **Rationale**: Reuses the E0 Compose stack and local defaults without asking
  developers to maintain a duplicate DSN. Existing `.env` files keep working.
- **Alternatives considered**:
  - Require only `DATABASE_URL`: duplicates the E0 Postgres variables and
    breaks the existing quickstart.
  - Hardcode credentials/currency: violates configuration and security rules.

## 8. API money/error/idempotency contract conventions

- **Decision**: Versioned base path `/api/v1`; resources and feeds defined in
  [contracts/http-api.md](./contracts/http-api.md). First write returns `201`,
  identical replay returns `200` with the original resource, conflicting reuse
  returns `409`, validation returns `422` with field-level details, missing
  resources return `404`, and unavailable persistence returns `503`. Unknown
  request fields are rejected. Errors use one envelope:
  `{"error": {"code", "message", "details"}}`.
- **Rationale**: Explicit status semantics make tests and idempotent client
  behavior unambiguous; rejecting extra fields protects contracts from typos
  and silent data loss.
- **Alternatives considered**:
  - Always return `201` for replays: clients cannot distinguish first write
    from replay and tests are less precise.
  - FastAPI default error shape only: lacks stable codes/details for all error
    classes; a small exception-handler layer standardizes it.
  - Allow unknown fields: hides client bugs and conflicts with strict contract
    intent.

## 9. Deterministic seed generator profile and manifest

- **Decision**: Implement the generator in the `shop_pulse.oltp` package with a
  local CLI entry point (`shop-pulse-seed`, also runnable via
  `uv run python -m shop_pulse.oltp.seed`). Use Python's seeded
  `random.Random(seed)` only (no wall-clock or external randomness); derive
  stable business identifiers from seed and sequence; use a fixed UTC business
  date range from `--start-date`/`--days` (default 180 days, ending no later
  than the current UTC date); reject future ranges. The default profile
  generates at least 120 products, 3,000 orders (multi-line, at least 5,000
  lines total), 600 refunds, and 900 explicit price changes over 180 days, plus
  24 controlled anomalies (4 per required type); a `small` profile generates a
  reduced dataset for fast tests while still including one of each anomaly
  type. The manifest is JSON with parameters, actual date range, counts,
  SHA-256 checksums over canonical business fields (excluding server-assigned
  `recorded_at`/`recorded_seq`), and anomaly descriptors. Clean generation runs
  through the same contracts/business rules; reruns compare stored business
  content and skip identical records, failing with a clear conflict if a seeded
  identifier exists with different content.
- **Rationale**: Fixed business timestamps + seeded RNG + canonical field
  checksums meet FR-018/FR-021 while server recording metadata remains a
  property of the database. Generating through contracts for clean data keeps
  the normal rules tested; a narrow direct-writer path handles the documented
  anomaly fixtures without exposing a bypass over HTTP.
- **Alternatives considered**:
  - Faker/random UUIDs: non-deterministic across library versions or runs.
  - Using `now()` for generated business timestamps: breaks reproducibility.
  - Writing all rows directly with SQL for speed: would bypass clean contract
    validation; the default scale is small enough for a clean contract path.

## 10. Testing strategy

- **Decision**: Follow the mandatory Red → Green commit sequence from the
  constitution. Unit tests (`pytest -m "not integration"`) cover Pydantic
  contracts, cursor encoding/decoding, pure generator determinism/manifests, and
  API route wiring with dependency overrides/fakes; no external services.
  Integration tests (`pytest -m integration`) run against the Compose Postgres
  using a dedicated test database created/migrated per session (never the
  developer's seeded `shoppulse` data), covering schema migrations, repository
  transactions, idempotency/conflicts, concurrent refund locking, feeds, and
  generator persistence. CI adds a PostgreSQL 16 service container on the same
  port/credentials as Compose so it runs both unit and integration tests;
  local `make check` stays fast/unit-only and `make test-integration` runs the
  Compose-backed suite after `make up`.
- **Rationale**: Satisfies constitution Principle III (fast unit tests,
  integration marker, fake external services) and the controller rule to avoid
  heavy testcontainers/chaos, while keeping SC-008 true in CI.
- **Alternatives considered**:
  - SQLite in-memory for all tests: loses Postgres locks/numeric/timestamptz
    fidelity.
  - Testcontainers: adds heavy local/CI infrastructure outside v1 scope.
  - Mocking SQLAlchemy sessions: brittle and does not verify constraints.

## 11. ADR requirement

- **Decision**: Create `docs/adrs/0002-oltp-persistence-and-api.md` as the first
  implementation task (before any production code) to record the synchronous
  SQLAlchemy/psycopg/Alembic choice, service/contract/API boundaries, schema
  constraint boundary, cursor strategy, and seed CLI design. Reference ADR-001
  for stack/package layout; ADR-002 adds the `oltp/` package and root
  `alembic/` directory.
- **Rationale**: Constitution "ADR before implementation" and the requirement
  that new top-level packages/layout decisions be recorded before code depends
  on them.
- **Alternatives considered**: Deferring ADR to README/comments: violates
  governance and makes later rollback/review harder.
