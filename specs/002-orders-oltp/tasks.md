# Tasks: Orders, Refunds, and Price-Change OLTP Source

**Input**: Design documents from `/specs/002-orders-oltp/`
- [plan.md](./plan.md) (required)
- [spec.md](./spec.md) (required, 5 user stories)
- [research.md](./research.md), [data-model.md](./data-model.md),
  [contracts/http-api.md](./contracts/http-api.md),
  [contracts/seed-cli.md](./contracts/seed-cli.md), [quickstart.md](./quickstart.md)

**Prerequisites**: plan.md, spec.md, constitution v1.1.0

**Tests**: REQUIRED — Constitution Principle III and SC-002 mandate
Given-When-Then tests. Every runtime behavior is split into **two adjacent
tasks and two separate commits**:

1. **Red task** (`test: [002-orders-oltp] ...`): write the failing
   Given-When-Then tests, confirm they fail, stage only test files, show diff,
   and stop for explicit `Approved` before committing Red.
2. **Green task** (`feat: [002-orders-oltp] ...`): implement the minimum code
   to pass the Red tests, verify quality gates, check off both the paired Red
   and Green tasks in this file, stage, show diff plus an Architecture Note,
   and stop for explicit `Approved` before committing Green.

Never mix tests and implementation in one commit. Never bundle tasks. The Red
task checkbox stays unchecked in the Red commit and is checked together with
its paired Green task in the Green commit, per `AGENTS.md`. Documentation,
tooling, and verification tasks use one `docs:`/`chore:` commit and the same
HITL staging/pause gate.

**Organization**: Tasks are grouped by user story. Foundational schema and
infrastructure complete before story work begins.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Safe to parallelize only when staffing permits; this is a
  single-agent HITL build, so execute strictly in order T001→T058.
- **[Story]**: US1–US5 (user-story phases only).
- Every task gives exact repository-relative file paths and design citations.
- No `[P]` markers are assigned because all runtime tasks share ordered
  migration, model, service, or route files and must be executed one at a
  time under HITL.

## Path Conventions

Single project: `src/shop_pulse/` and `tests/` at repository root; Alembic in
`alembic/` with `alembic.ini`; feature docs in `specs/002-orders-oltp/`.
Database/schema constraints come from [data-model.md](./data-model.md);
HTTP and CLI behavior come from [contracts/http-api.md](./contracts/http-api.md)
and [contracts/seed-cli.md](./contracts/seed-cli.md).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Record the persistence/API decision and prepare dependencies and
package layout before any application code.

- [x] T001 Write `docs/adrs/0002-oltp-persistence-and-api.md` recording the
  accepted choices: sync SQLAlchemy 2 + psycopg 3 + Alembic on the existing
  PostgreSQL 16 Compose service; `core/`/`contracts/`/`oltp/`/`api/` layout and
  root `alembic/`; route/service boundary; DB structural constraints vs
  service-enforced business rules for the local anomaly path; strict write
  contracts vs format-only read DTOs for stored anomalies; isolated anomaly
  price-change targets; single captured source clock enforcing
  `ordered_at <= recorded_at`; keyset cursor; idempotency/row locking;
  `shop-pulse-seed` local CLI. This must be committed before any file under
  `src/shop_pulse/` or `alembic/` changes. **(no Red/Green pair; docs)**

- [x] T002 Update `pyproject.toml` runtime dependencies with `fastapi`,
  `uvicorn`, `sqlalchemy>=2.0`, `psycopg[binary]>=3.2`, and `alembic`, and add
  `httpx` to the dev dependency group for FastAPI `TestClient`; run
  `uv sync` to refresh `uv.lock`. Do not add Airflow, lake, warehouse, or LLM
  dependencies. **(no Red/Green pair; tooling)**

- [x] T003 Create package scaffolding with `__init__.py` files for
  `src/shop_pulse/core/`, `src/shop_pulse/contracts/`, `src/shop_pulse/oltp/`,
  `src/shop_pulse/api/`, and `src/shop_pulse/api/routes/`, plus test package
  markers under `tests/unit/{core,contracts,oltp,api}/` and
  `tests/integration/`. Add `SHOP_CURRENCY=USD` and a comment documenting it to
  `.env.example` (keeping `.env` gitignored and local defaults unchanged).
  **(no Red/Green pair; chore)**

**Checkpoint**: ADR-002 is committed, locked dependencies are installed, and
the package tree is ready for TDD modules. No application behavior exists yet.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Settings, database primitives, schema/models, migrations, shared
contracts, app factory, and error/health wiring that all user stories use.
No story work starts until Phase 2 is green.

**⚠️ CRITICAL**: Each behavior below has an adjacent Red task followed by a Green task; never skip or reorder a pair.

- [x] T004 Red — [Settings and clock]: Write failing Given-When-Then unit tests in `tests/unit/core/test_config.py` and `tests/unit/core/test_time.py`: `Settings` reads `POSTGRES_USER/PASSWORD/DB/HOST/PORT` (host default `127.0.0.1`, port `5433`) and composes a `postgresql+psycopg://` URL; optional `DATABASE_URL` overrides it; missing critical Postgres settings fail clearly without leaking passwords; `SHOP_CURRENCY` defaults to `USD`, accepts only a 3-letter uppercase ISO 4217-style code, rejects lowercase/malformed values (no case normalization), and invalid values fail; settings are frozen/injectable; `utcnow()` returns timezone-aware UTC and accepts an injected clock for tests. **Red test commit only; paired with T005.**
- [x] T005 Green — [Settings and clock]: Implement `src/shop_pulse/core/config.py` (`Settings`, cached accessor) and `src/shop_pulse/core/time.py` (`utcnow`/clock helper). (depends on T004; check off T004 and T005 in this Green commit.)

- [x] T006 Red — [Database primitives]: Write failing unit tests in `tests/unit/oltp/test_db.py` asserting `create_engine_from_settings()` builds a synchronous SQLAlchemy engine from the composed/default or override DSN without importing FastAPI, and the session factory/transaction helper commits on success, rolls back on exception, and always closes; no test requires a live database. **Red test commit only; paired with T007.**
- [x] T007 Green — [Database primitives]: Implement `src/shop_pulse/oltp/db.py` with engine factory, session factory, and transaction/session helpers using sync SQLAlchemy and `postgresql+psycopg://`. (depends on T006; check off T006 and T007 in this Green commit.)

- [x] T008 Red — [Product and Price Change models]: Write failing metadata unit tests in `tests/unit/oltp/test_models.py` for the Product and Price Change tables: primary/foreign keys, required columns, unique keys (`products.sku`, `price_changes.change_id`), identity recording sequence, precision/type of money and timestamps, and feed/history indexes. Cite [data-model.md](./data-model.md) fields: `Product.sku`, `Product.name`, `Product.category`, `Product.created_at`, `Product.recorded_at`, `Product.recorded_seq`; `Price Change.change_id`, `Price Change.product_sku`, `Price Change.price`, `Price Change.effective_at`, `Price Change.reason`, `Price Change.recorded_at`, `Price Change.recorded_seq`. **Red test commit only; paired with T009.**
- [x] T009 Green — [Product and Price Change models]: Implement both SQLAlchemy ORM models in `src/shop_pulse/oltp/models.py` using the canonical field rules and structural constraints from [data-model.md](./data-model.md) fields `Product.sku`, `Product.name`, `Product.category`, `Product.created_at`, `Product.recorded_at`, `Product.recorded_seq`; `Price Change.change_id`, `Price Change.product_sku`, `Price Change.price`, `Price Change.effective_at`, `Price Change.reason`, `Price Change.recorded_at`, `Price Change.recorded_seq`; no business CHECK constraints that would block documented anomaly fixtures. (depends on T008; check off T008 and T009 in this Green commit.)

- [x] T010 Red — [Order and Order Line models]: Write failing metadata unit tests in `tests/unit/oltp/test_models.py` for the Order and Order Line tables: composite line primary key, foreign keys to products/orders, unique `order_id`, required columns, numeric/integer/timestamp types, and feed index. Cite [data-model.md](./data-model.md) fields: `Order.order_id`, `Order.customer_reference`, `Order.ordered_at`, `Order.currency`, `Order.total_amount`, `Order.recorded_at`, `Order.recorded_seq`; `Order Line.order_id`, `Order Line.line_number`, `Order Line.product_sku`, `Order Line.quantity`, `Order Line.unit_price`, `Order Line.discount_amount`. **Red test commit only; paired with T011.**
- [x] T011 Green — [Order and Order Line models]: Implement both models and relationships in `src/shop_pulse/oltp/models.py` per [data-model.md](./data-model.md) fields `Order.order_id`, `Order.customer_reference`, `Order.ordered_at`, `Order.currency`, `Order.total_amount`, `Order.recorded_at`, `Order.recorded_seq`; `Order Line.order_id`, `Order Line.line_number`, `Order Line.product_sku`, `Order Line.quantity`, `Order Line.unit_price`, `Order Line.discount_amount`. (depends on T010; check off T010 and T011 in this Green commit.)

- [x] T012 Red — [Refund model]: Write failing metadata unit tests in `tests/unit/oltp/test_models.py` for the Refund table: composite foreign key to `order_lines`, primary key `refund_id`, required columns, numeric/timestamp types, and feed index. Cite [data-model.md](./data-model.md) fields: `Refund.refund_id`, `Refund.order_id`, `Refund.line_number`, `Refund.amount`, `Refund.refunded_at`, `Refund.reason`, `Refund.recorded_at`, `Refund.recorded_seq`. **Red test commit only; paired with T013.**
- [x] T013 Green — [Refund model]: Implement the Refund model in `src/shop_pulse/oltp/models.py` per [data-model.md](./data-model.md) fields `Refund.refund_id`, `Refund.order_id`, `Refund.line_number`, `Refund.amount`, `Refund.refunded_at`, `Refund.reason`, `Refund.recorded_at`, `Refund.recorded_seq`. (depends on T012; check off T012 and T013 in this Green commit.)

- [x] T014 Red — [Alembic baseline and integration DB fixture]: Add `tests/integration/conftest.py` creating/migrating a dedicated `shoppulse_test` database (never the developer `shoppulse` database) via admin connection and env-overridable settings, plus failing `tests/integration/test_migrations.py` asserting `alembic upgrade head` on a fresh test database creates all five tables, keys, constraints, identity columns, and indexes; rerunning is a no-op; a fresh downgrade/upgrade cycle returns to a working head schema. **Red test commit only; paired with T015.**
- [x] T015 Green — [Alembic baseline and integration DB fixture]: Initialize `alembic.ini`, `alembic/env.py`, `alembic/script.py.mako`, and `alembic/versions/0001_oltp_baseline.py` targeting `Base.metadata` and the settings DSN, creating the baseline schema exactly matching `data-model.md`. (depends on T014; check off T014 and T015 in this Green commit.)

- [x] T016 Red — [Shared contract primitives]: Write failing unit tests in `tests/unit/contracts/test_common.py` for Given-When-Then contract rules: money accepts only two-decimal strings (up to 14 total digits), rejects JSON numbers/floats/NaN/over-precision and serializes canonical two-decimal strings; general read money serializes zero/negative stored anomaly values while positive write money rejects `<= 0`; timestamps require timezone-aware ISO-8601 input, normalize to UTC `Z` output, and reject naive input; identifier/SKU/name/category/reason normalization and bounds match [data-model.md](./data-model.md) conventions (trim, canonical uppercase SKU, configured max lengths, blank optional reason → null); Pydantic models forbid unknown fields and expose field-level validation errors. **Red test commit only; paired with T017.**
- [x] T017 Green — [Shared contract primitives]: Implement reusable annotated types/validators in `src/shop_pulse/contracts/common.py`, separating format-only read money types from positivity-enforcing write money types. (depends on T016; check off T016 and T017 in this Green commit.)

- [x] T018 Red — [App factory, errors, dependencies, health]: Write failing unit tests in `tests/unit/api/test_app.py` (Given app created with `create_app()` / When `GET /health` runs with a healthy fake session, failing session, and when a domain error is raised / Then 200 `{"status":"ok","database":"ok"}`, 503 `database_unavailable` envelope, and shared `{"error":{"code","message", "details"}}` mapping respectively); verify `SHOP_CURRENCY` wiring is available through dependencies and unknown routes follow FastAPI 404. **Red test commit only; paired with T019.**
- [x] T019 Green — [App factory, errors, dependencies, health]: Implement `src/shop_pulse/api/app.py` (app factory), `api/deps.py` (settings/clock/session dependencies), `api/errors.py` (domain/validation/DB exception handlers and status mapping), `api/routes/health.py`, `oltp/errors.py` (domain error classes), and package exports. Mount `/health`; `/api/v1` domain routers are added in later tasks. (depends on T018; check off T018 and T019 in this Green commit.)

**Checkpoint**: Schema migration is reproducible, shared contracts and app
plumbing work, and tests can use the dedicated PostgreSQL test database.

---

## Phase 3: User Story 1 — Maintain Product Catalog and Price History (Priority: P1) 🎯 MVP

**Goal**: Register immutable products with initial price history, append
out-of-order/backdated price changes safely, retrieve deterministic history
and current price, and enforce idempotency/conflicts over HTTP.

**Independent Test**: Through the API, register a product, add multiple price
changes including an out-of-order change, verify history and current price,
replay a change (200, no duplicate), and reuse its identifier with different
content (409, unchanged).

### Red + Green tasks (strict Red→Green, separate commits)

- [ ] T020 [US1] Red — Product and price contracts: Write failing unit tests in `tests/unit/contracts/test_products.py` for create/read DTOs and exact fields/validation from [contracts/http-api.md](./contracts/http-api.md#products) and [data-model.md](./data-model.md): `Product.sku`, `Product.name`, `Product.category`, `Product.created_at`; initial price; `Price Change.change_id`, `Price Change.product_sku`, `Price Change.price`, `Price Change.effective_at`, `Price Change.reason`; write DTOs reject non-positive prices while read DTOs serialize anomaly-derived non-positive `Product.current_price`/`Price Change.price` as canonical two-decimal strings; responses include `current_price`/`recorded_at`, lines sorted where relevant, and unknown fields are rejected. **Red test commit only; paired with T021.**
- [ ] T021 [US1] Green — Product and price contracts: Implement `src/shop_pulse/contracts/products.py` with strict create DTOs and format-only read DTOs per [data-model.md](./data-model.md) fields `Product.sku`, `Product.name`, `Product.category`, `Product.created_at`, `Product.recorded_at`; `Price Change.change_id`, `Price Change.product_sku`, `Price Change.price`, `Price Change.effective_at`, `Price Change.reason`, `Price Change.recorded_at`. (depends on T020; check off T020 and T021 in this Green commit.)

- [ ] T022 [US1] Red — Product creation service: Write failing integration tests in `tests/integration/test_products.py` for Given known/fresh SKU / When product is created / Then product and deterministic initial price change (`initial:<SKU>`, effective at `created_at`) are inserted atomically and current price equals initial price; trimmed/case-insensitive SKU canonicalizes; future `created_at` (later than the captured source clock/`recorded_at`) is rejected with zero persisted rows; identical replay returns the original without duplicates; conflicting payload for the existing SKU is rejected without modifying data; failed write persists no rows. **Red test commit only; paired with T023.**
- [ ] T023 [US1] Green — Product creation service: Implement product creation/read/current-price service functions in `src/shop_pulse/oltp/products.py` with transactional writes, one captured source clock instant for `created_at <= recorded_at` validation and `recorded_at`, and idempotency-first semantics per [data-model.md](./data-model.md#product-products) fields `Product.sku`, `Product.name`, `Product.category`, `Product.created_at`, `Product.recorded_at`, `Product.recorded_seq`; `Price Change.change_id`, `Price Change.product_sku`, `Price Change.price`, `Price Change.effective_at`, `Price Change.reason`, and [contracts/http-api.md](./contracts/http-api.md#post-apiv1products). (depends on T022; check off T022 and T023 in this Green commit.)

- [ ] T024 [US1] Red — Price-change service and effective-price resolution: Write failing integration tests in `tests/integration/test_price_changes.py` for Given an existing product / When price changes are recorded (including backdated/out-of-order and equal effective timestamps) / Then immutable history is ordered by `effective_at ASC, recorded_seq ASC`, `current_price` is the latest effective change with recording-sequence tie-break, future effective timestamps (later than the captured source clock/`recorded_at`), timestamps before `Product.created_at`, non-positive prices, or unknown SKUs are rejected with zero persisted rows and unchanged history, identical `change_id` replay returns the original, conflicting `change_id` (including cross-product reuse) is rejected with no mutation, and no initial history is lost. Cite [data-model.md](./data-model.md) `Price Change.effective_at`, `Price Change.recorded_at`, `Price Change.recorded_seq`, `Product.created_at`. **Red test commit only; paired with T025.**
- [ ] T025 [US1] Green — Price-change service and effective-price resolution: Implement price-change recording, history retrieval, and effective-price helper in `src/shop_pulse/oltp/products.py` with one captured source clock instant for `effective_at <= recorded_at` validation and `recorded_at`, per [data-model.md](./data-model.md) fields `Product.created_at`, `Price Change.change_id`, `Price Change.product_sku`, `Price Change.price`, `Price Change.effective_at`, `Price Change.reason`, `Price Change.recorded_at`, `Price Change.recorded_seq`. (depends on T024; check off T024 and T025 in this Green commit.)

- [ ] T026 [US1] Red — Product create/read HTTP endpoints: Write failing integration API contract tests in `tests/integration/test_products_api.py` for `POST /api/v1/products` and `GET /api/v1/products/{sku}`: 201 first create, 200 identical replay, 409 conflicting SKU reuse, 404 unknown SKU, 422 field-level validation with shared error envelope, canonical SKU path/response, response fields exact, zero partial rows on all failures, and GET serializes an anomaly-derived non-positive `current_price` stored via direct test fixture as canonical two-decimal money without a 500. **Red test commit only; paired with T027.**
- [ ] T027 [US1] Green — Product create/read HTTP endpoints: Implement thin route adapters in `src/shop_pulse/api/routes/products.py` (calling T023/T025 service logic), mount them under `/api/v1` in `src/shop_pulse/api/app.py`. (depends on T026; check off T026 and T027 in this Green commit.)

- [ ] T028 [US1] Red — Price-change and history HTTP endpoints: Write failing integration API contract tests in `tests/integration/test_price_changes_api.py` for `POST /api/v1/products/{sku}/price-changes` and `GET /api/v1/products/{sku}/price-history`: 201/200 idempotent replay after later changes, 409 conflict, 404 unknown product, 422 future/backdated invalid timestamp or invalid money with details and zero persisted rows/history mutation on every rejected write, ordered history response including serialization of a stored anomaly non-positive price without a 500, and error envelope. **Red test commit only; paired with T029.**
- [ ] T029 [US1] Green — Price-change and history HTTP endpoints: Add both routes to `src/shop_pulse/api/routes/products.py` and keep handlers thin (no business logic in routes). (depends on T028; check off T028 and T029 in this Green commit.)

**Checkpoint**: US1 passes independently through API and service tests; product
price history and deterministic current price are durable.

---

## Phase 4: User Story 2 — Capture Orders with Price Snapshots (Priority: P1) 🎯 MVP

**Goal**: Validate and atomically persist immutable orders with line-level
price snapshots, effective-price matching, currency/shop configuration, total
checking, and idempotent replay/conflict handling.

**Independent Test**: Submit a valid multi-line order, change a product price
afterward, verify the order still returns the original line prices/discounts/
total, replay the order (200, no duplicate), and verify invalid orders persist
nothing.

### Red + Green tasks (strict Red→Green, separate commits)

- [ ] T030 [US2] Red — Order contracts: Write failing unit tests in `tests/unit/contracts/test_orders.py` for order create/read DTOs per [contracts/http-api.md](./contracts/http-api.md#orders) and [data-model.md](./data-model.md): `Order.order_id`, `Order.customer_reference`, `Order.ordered_at`, `Order.currency`, `Order.total_amount`; `Order Line.order_id`, `Order Line.line_number`, `Order Line.product_sku`, `Order Line.quantity`, `Order Line.unit_price`, `Order Line.discount_amount`; write DTOs reject empty lines, duplicate/non-positive line numbers, non-positive quantity/unit price, discount above gross, total mismatch, invalid currency format (uppercase 3-letter ISO 4217-style; lowercase rejected), non-positive amounts, unknown fields, bad money/timestamps, while read DTOs serialize stored anomaly orders/order lines (including `quantity <= 0`, `unit_price <= 0`, mismatched totals) using format-only validation. **Red test commit only; paired with T031.**
- [ ] T031 [US2] Green — Order contracts: Implement `src/shop_pulse/contracts/orders.py` with strict create DTOs and format-only read DTOs per [data-model.md](./data-model.md) fields `Order.order_id`, `Order.customer_reference`, `Order.ordered_at`, `Order.currency`, `Order.total_amount`, `Order.recorded_at`; `Order Line.order_id`, `Order Line.line_number`, `Order Line.product_sku`, `Order Line.quantity`, `Order Line.unit_price`, `Order Line.discount_amount`. (depends on T030; check off T030 and T031 in this Green commit.)

- [ ] T032 [US2] Red — Order service with snapshot and total enforcement: Write failing integration tests in `tests/integration/test_orders.py` for Given known products and valid or invalid order payloads / When an order is created/read / Then each line's unit price equals the product effective price at `orders.ordered_at` (recording-order tie-break; missing effective price rejected), configured `SHOP_CURRENCY` mismatch is rejected, `total_amount` equals sum of line net amounts, future `ordered_at` (later than the captured source clock/`recorded_at`) or other invalid/unknown inputs persist zero order or lines, accepted orders record the same captured source clock instant so `ordered_at <= recorded_at`, original lines are ordered by line number and have computed `line_total`, identical replay returns original even after subsequent product price changes or historical price additions, and conflicting reuse is rejected unchanged. Cite service rules from [data-model.md](./data-model.md#order-orders) and [data-model.md](./data-model.md#order-line-order_lines). **Red test commit only; paired with T033.**
- [ ] T033 [US2] Green — Order service with snapshot and total enforcement: Implement order creation/read and atomic transaction logic in `src/shop_pulse/oltp/orders.py` using T025's effective-price helper and idempotency-before-current-price-validation semantics, capturing the source clock once per transaction for `ordered_at <= recorded_at` validation and `recorded_at`, per [data-model.md](./data-model.md) fields `Order.order_id`, `Order.customer_reference`, `Order.ordered_at`, `Order.currency`, `Order.total_amount`, `Order.recorded_at`, `Order.recorded_seq`; `Order Line.order_id`, `Order Line.line_number`, `Order Line.product_sku`, `Order Line.quantity`, `Order Line.unit_price`, `Order Line.discount_amount`. (depends on T032; check off T032 and T033 in this Green commit.)

- [ ] T034 [US2] Red — Order HTTP endpoints: Write failing integration API tests in `tests/integration/test_orders_api.py` for `POST /api/v1/orders` and `GET /api/v1/orders/{order_id}`: 201/200 idempotent replay, 409 conflict, 404 absent, 422 field-level errors for all invalid cases (empty lines, unknown SKU, wrong unit price, currency mismatch, bad total, future `ordered_at`, naive timestamp) with zero persisted rows, exact response shape/nested lines sorted by line number, and GET serializes a directly stored anomaly order (including non-positive line quantity/unit price or mismatched total) with canonical formats instead of a 500. **Red test commit only; paired with T035.**
- [ ] T035 [US2] Green — Order HTTP endpoints: Implement thin route adapters in `src/shop_pulse/api/routes/orders.py` and mount under `/api/v1`. (depends on T034; check off T034 and T035 in this Green commit.)

**Checkpoint**: US2 passes independently; order snapshots remain unchanged
after later price changes.

---

## Phase 5: User Story 3 — Record Partial and Full Line Refunds (Priority: P1) 🎯 MVP

**Goal**: Record immutable line-level refunds with row-locked remaining-balance
enforcement, timestamp validation, idempotency/conflict behavior, listing, and
concurrent-write invariants.

**Independent Test**: Submit an order line, record two partial refunds that
reach line net, attempt a third exceeding the remainder (422, no row), replay
and conflict refund identifiers, and prove concurrent refund requests cannot
over-refund under PostgreSQL locking.

### Red + Green tasks (strict Red→Green, separate commits)

- [ ] T036 [US3] Red — Refund contracts: Write failing unit tests in `tests/unit/contracts/test_refunds.py` for create/read DTOs and query validation per [contracts/http-api.md](./contracts/http-api.md#refunds) and [data-model.md](./data-model.md): `Refund.refund_id`, `Refund.order_id`, `Refund.line_number`, `Refund.amount`, `Refund.refunded_at`, `Refund.reason`; write DTOs require positive money, timezone-aware timestamps, optional reason bounds/empty normalization, unknown fields forbidden, positive line number; read DTOs serialize stored anomaly refund values (including excess amount and early `refunded_at`) using format-only validation. **Red test commit only; paired with T037.**
- [ ] T037 [US3] Green — Refund contracts: Implement `src/shop_pulse/contracts/refunds.py` with strict create DTOs and format-only read DTOs per [data-model.md](./data-model.md) fields `Refund.refund_id`, `Refund.order_id`, `Refund.line_number`, `Refund.amount`, `Refund.refunded_at`, `Refund.reason`, `Refund.recorded_at`. (depends on T036; check off T036 and T037 in this Green commit.)

- [ ] T038 [US3] Red — Refund service and row-locked balance invariant: Write failing integration tests in `tests/integration/test_refunds.py` for Given accepted order lines / When refunds are created/listed/read / Then partial/full refunds decrease remaining amount, over-refund/unknown order-line/non-positive amount/refund time before order or after the captured source clock/`recorded_at` are rejected with zero rows, accepted refunds assign the same captured clock instant as `recorded_at` so `refunded_at <= recorded_at`, identical replay returns original even after the line is fully refunded, conflicting identifier reuse is rejected unchanged, order/line refund listings are ordered and filterable, and concurrent refund requests targeting the same line serialize so total refunds never exceed line net. Cite `model` rules in [data-model.md](./data-model.md#refund-refunds) and [data-model.md](./data-model.md#order-line-order_lines). **Red test commit only; paired with T039.**
- [ ] T039 [US3] Green — Refund service and row-locked balance invariant: Implement refund creation/read/list in `src/shop_pulse/oltp/refunds.py` using `SELECT ... FOR UPDATE` on the order-line row, transaction-scoped balance summation, one captured source clock instant for `refunded_at <= recorded_at` validation and `recorded_at`, and idempotency-first behavior per [data-model.md](./data-model.md) fields `Refund.refund_id`, `Refund.order_id`, `Refund.line_number`, `Refund.amount`, `Refund.refunded_at`, `Refund.reason`, `Refund.recorded_at`, `Refund.recorded_seq`; `Order.ordered_at`; `Order Line.quantity`, `Order Line.unit_price`, `Order Line.discount_amount`. (depends on T038; check off T038 and T039 in this Green commit.)

- [ ] T040 [US3] Red — Concurrent idempotency and conflict hardening: Write failing integration tests in `tests/integration/test_concurrency.py` using separate PostgreSQL connections/sessions and barriers for simultaneous identical and conflicting writes on products, orders, and refunds, asserting exactly one row persists, one request returns 201 and the matching replay returns 200 or conflict returns 409 without mutation, and special refund over-refund races remain impossible. Confirm tests are deterministic (no sleeps-only timing assertions). **Red test commit only; paired with T041.**
- [ ] T041 [US3] Green — Concurrent idempotency and conflict hardening: Harden unique-constraint/locking/transaction paths in `src/shop_pulse/oltp/db.py`, `products.py`, `orders.py`, and `refunds.py` so concurrent duplicate/conflict requests resolve through database authority rather than check-then-insert races. (depends on T040; check off T040 and T041 in this Green commit.)

- [ ] T042 [US3] Red — Refund HTTP endpoints: Write failing integration API tests in `tests/integration/test_refunds_api.py` for `POST /api/v1/refunds`, `GET /api/v1/refunds/{refund_id}`, and `GET /api/v1/orders/{order_id}/refunds` (optional `line_number`): 201/200 idempotent replay, 409 conflict, 422 validation with details and zero persisted rows on rejected writes, 404 unknown order/line/refund, ordered listing, exact response shape/error envelope, and GET/list serialize directly stored anomaly refund values with canonical formats instead of a 500. **Red test commit only; paired with T043.**
- [ ] T043 [US3] Green — Refund HTTP endpoints: Implement thin route adapters in `src/shop_pulse/api/routes/refunds.py` and mount under `/api/v1`. (depends on T042; check off T042 and T043 in this Green commit.)

**Checkpoint**: US3 passes independently; refund balances remain correct under
both sequential and concurrent writes.

---

## Phase 6: User Story 4 — Generate Deterministic Seeded Source Data (Priority: P1)

**Goal**: Provide a local-only deterministic generator/CLI with `default` and
`small` profiles, reproducible counts/checksums/manifests, atomic idempotent
persistence, and a privileged anomaly writer that feeds the same source tables.

**Independent Test**: Run the generator twice with identical seed, date range,
and profile; compare counts, checksums, and manifests; verify all required
anomaly types are persisted in source tables/feeds, default-scale requirements
pass in under 60 seconds, and incompatible existing seeded data fails clearly.

### Red + Green tasks (strict Red→Green, separate commits)

- [ ] T044 [US4] Red — Pure deterministic generator and manifest model: Write failing unit tests in `tests/unit/oltp/test_seed.py` for Given seed/date-range/profile / When in-memory generation runs / Then identical params produce identical records/order/checksums and different seeds change output; date-range options enforce positive days, explicit `--end-date` earlier than current UTC date, inclusive range, and defaults (`seed=42`, `days=180`, `profile=default`, `end_date` = yesterday UTC); default profile meets [contracts/seed-cli.md](./contracts/seed-cli.md) counts (120 products, 3,000 orders, ≥5,000 lines, 600 refunds, 900 explicit price changes) and spans the range; small profile is reduced but includes all behavior; clean records obey all business rules (price snapshots, refund balances, timestamps); all six required anomaly types appear with the documented counts (4 each default, 1 each small); every `non_positive_price_change` anomaly targets an anomaly-only SKU with no clean order lines or has `effective_at` strictly after every clean order for that SKU; manifest has exact keys `schema_version`, `seed`, `days`, `profile`, `currency`, `start_date`, `end_date`, `counts`, `checksums`, and `anomalies`, with canonical SHA-256 checksums excluding `recorded_at`/`recorded_seq`. **Red test commit only; paired with T045.**
- [ ] T045 [US4] Green — Pure deterministic generator and manifest model: Implement pure deterministic generators, profiles, canonical checksum/manifest builders, and anomaly descriptors in `src/shop_pulse/oltp/seed.py`; use only seeded `random.Random` and fixed UTC date logic. (depends on T044; check off T044 and T045 in this Green commit.)

- [ ] T046 [US4] Red — Seed persistence, idempotent reruns, and anomaly writer: Write failing integration tests in `tests/integration/test_seed.py` for Given seeded parameters / When the generator persists into PostgreSQL / Then clean rows are written through normal contracts/services and anomaly rows via the local privileged writer with structural keys/FKs intact; manifest counts/checksums match stored content; anomalies appear in source tables and are structurally valid while violating intended business rules; `non_positive_price_change` targets remain isolated so clean order-line effective-price invariants hold; stored anomaly values serialize through read DTOs using format-only validation; identical rerun inserts nothing new and preserves counts/checksums; conflicting existing seeded identifier aborts atomically with no changes; default-profile run completes under 60 seconds; submitting each anomaly payload through normal contracts/services is rejected; no HTTP endpoint exposes the privileged writer. **Red test commit only; paired with T047.**
- [ ] T047 [US4] Green — Seed persistence, idempotent reruns, and anomaly writer: Implement transactional persistence/idempotency/anomaly writer and manifest comparison in `src/shop_pulse/oltp/seed.py`; never expose it through `src/shop_pulse/api/`. (depends on T046; check off T046 and T047 in this Green commit.)

- [ ] T048 [US4] Red — Seed CLI contract and entry point: Write failing unit/integration tests in `tests/unit/oltp/test_seed_cli.py` and `tests/integration/test_seed.py` for `shop-pulse-seed`/module CLI behavior: options `--seed`, `--days`, `--end-date`, `--profile`, `--manifest`; contract defaults (`--seed 42`, `--days 180`, `--end-date` yesterday UTC, `--profile default`, no manifest file); stdout manifest JSON with the exact contract keys; identical manifest file written atomically when requested; exit 0 success, exit 2 invalid options/date range/profile, exit 1 DB/conflict failure with database unchanged; no connection URL or secret printed. **Red test commit only; paired with T049.**
- [ ] T049 [US4] Green — Seed CLI contract and entry point: Implement CLI argument parsing/`main()` in `src/shop_pulse/oltp/seed.py`, add the `shop-pulse-seed` script entry to `pyproject.toml`, and refresh `uv.lock`. (depends on T048; check off T048 and T049 in this Green commit.)

**Checkpoint**: US4 passes independently; default/small seed data and anomaly
fixtures are reproducible and queryable through source tables/feeds.

---

## Phase 7: User Story 5 — Read Incremental Changes for Extraction (Priority: P2)

**Goal**: Expose stable keyset-paginated feeds for products, price changes,
orders, and refunds using opaque cursors, with duplicate-free/gap-free pages
and a null next cursor at the end.

**Independent Test**: Create records sharing recording timestamps and page
through every feed with small limits/cursors; verify exact ascending order,
no duplicates/gaps, included lines for orders, derived product prices, anomaly
visibility, and empty final page/no next cursor.

### Red + Green tasks (strict Red→Green, separate commits)

- [ ] T050 [US5] Red — Cursor codec and feed contracts: Write failing unit tests in `tests/unit/oltp/test_cursors.py` and `tests/unit/contracts/test_feeds.py` for opaque base64url JSON cursor encoding/decoding of `(recorded_at, recorded_seq)`, UTC normalization, strict rejection of malformed/tampered/extra-field cursors, `limit` bounds 1–500 default 100, and feed page envelope validation. **Red test commit only; paired with T051.**
- [ ] T051 [US5] Green — Cursor codec and feed contracts: Implement cursor codec in `src/shop_pulse/oltp/cursors.py` and feed query/page contracts in `src/shop_pulse/contracts/feeds.py`. (depends on T050; check off T050 and T051 in this Green commit.)

- [ ] T052 [US5] Red — Keyset feed service for all collections: Write failing integration tests in `tests/integration/test_feeds.py` for Given records across all four collections / When paging with small limits and cursors / Then queries ordered by `(recorded_at, recorded_seq)` return every row after cursor exactly once with no duplicates/gaps, same-recording-time ties are stable, `next_cursor` appears only when more records exist, final empty page has `null`, product feed derives current price from price history, order feed includes lines sorted by line number, anomalies are visible in feeds and serialize through format-only read DTOs (including non-positive `Product.current_price`, `Price Change.price`, `Order Line.quantity`, `Order Line.unit_price`), and invalid cursor/limit is rejected. Cite `data-model.md` feed ordering and [contracts/http-api.md](./contracts/http-api.md#incremental-change-feeds). **Red test commit only; paired with T053.**
- [ ] T053 [US5] Green — Keyset feed service for all collections: Implement keyset feed queries in `src/shop_pulse/oltp/feeds.py`. (depends on T052; check off T052 and T053 in this Green commit.)

- [ ] T054 [US5] Red — Feed HTTP endpoints: Write failing integration API tests in `tests/integration/test_feeds_api.py` for `GET /api/v1/feeds/{products,price-changes,orders,refunds}` with `limit` and `cursor`: 200 page envelope, exact resource shapes, stable pagination, empty page/`next_cursor: null`, seeded anomaly pages return 200 with canonical formats including non-positive product/price-change/order-line values, 422 malformed cursor/out-of-range limit with shared error envelope. **Red test commit only; paired with T055.**
- [ ] T055 [US5] Green — Feed HTTP endpoints: Implement thin feed routes in `src/shop_pulse/api/routes/feeds.py` and mount under `/api/v1`. (depends on T054; check off T054 and T055 in this Green commit.)

**Checkpoint**: All five user stories work independently and compose; feeds
are ready for E2 extraction.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: CI/developer tooling, documentation, end-to-end validation, and
scope/quality gates.

- [ ] T056 Update `.github/workflows/ci.yml` to add a pinned PostgreSQL 16
  service container (test credentials/database matching the integration
  fixture) and replace the interim `pytest -m "not integration"` CI step with
  runs of both unit and integration tests, while keeping existing lint,
  format, mypy strict, Compose config, and locked-sync gates; update
  `Makefile` with `db-migrate` (`uv run alembic upgrade head`),
  `test-integration` (`uv run pytest -m integration`), and `seed` targets,
  keeping `make check` fast/unit-oriented. **(no Red/Green pair; tooling)**
  - **Check off in commit.**

- [ ] T057 Update `README.md` (E1 completion status, E1 quickstart/API/seed
  commands, service port 8001, migration/seed instructions) and `AGENTS.md`
  (Current Phase: E1 implemented; next E2) to match delivered commands and
  contract links; do not alter the constitution. **(no Red/Green pair; docs)**
  - **Check off in commit.**

- [ ] T058 Run the complete [quickstart.md](./quickstart.md) validation
  against a fresh migrated local stack and the full quality gate suite
  (`uv run pytest`, `uv run pre-commit run --all-files`, `docker compose
  config --quiet`); perform the SC-009 scope audit (no Airflow/lake/warehouse/
  AI code added) and verify no anomaly route is exposed. Record commands,
  observed results, any deviations, and date in
  `specs/002-orders-oltp/quickstart-validation.md`. If a deviation requires
  code changes, stop and file follow-up Red/Green tasks instead of silently
  fixing them in this verification commit. **(no Red/Green pair unless fixes
  become follow-up tasks; verification/docs)**
  - **Check off in commit.**

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 Setup (T001–T003)**: T001 must precede all source/Alembic changes.
  T002→T003 prepare dependencies/layout.
- **Phase 2 Foundational (T004–T019)**: Depends on Setup. Adjacent Red→Green
  pairs establish settings/clock, DB primitives, models (sequentially in shared
  `oltp/models.py`), migration fixture, shared contracts, and app/error/health
  wiring. **Blocks all user stories.**
- **US1 (Phase 3, T020–T029)**: Depends on Foundational. Five Red→Green pairs
  for contracts, product service, price-change service, product routes, and
  price-change/history routes; sequential because files are shared.
- **US2 (Phase 4, T030–T035)**: Depends on Foundational + US1 effective-price
  helper/product fixtures. Three Red→Green pairs: contracts, service, routes.
- **US3 (Phase 5, T036–T043)**: Depends on Foundational + US2 orders/order
  lines. Four Red→Green pairs: contracts, refund service, concurrency
  hardening, refund routes.
- **US4 (Phase 6, T044–T049)**: Depends on Foundational + US1/US2/US3 services
  for clean writes and contract/anomaly comparisons. Three Red→Green pairs:
  pure generator/manifest, persistence/anomaly writer, CLI contract.
- **US5 (Phase 7, T050–T055)**: Depends on Foundational + US1–US4 data/routes
  for feed assembly. Three Red→Green pairs: cursor/feed contracts, feed
  service, feed routes.
- **Polish (Phase 8, T056–T058)**: Depends on all stories complete;
  T056→T057 docs/tooling and T058 verification in order.

### Within Each Red→Green Pair (mandatory)

1. **Red task**: write the specified Given-When-Then tests under `tests/`;
   confirm they fail for the intended reason; run allowed quality tools; stage
   **only test files**, show diff, propose `test: [002-orders-oltp] ...`, pause
   for explicit `Approved`, then commit. Leave the Red task unchecked for now.
2. **Green task**: implement the minimum Green code in the named
   `src/`/config files; run `uv run pytest` (plus `-m integration` where
   applicable), Ruff, mypy strict, and pre-commit; fix failures.
3. In the Green change, check off **both** the Red task and Green task in
   `tasks.md`; stage implementation plus `tasks.md`, show diff and Architecture
   Note, propose `feat: [002-orders-oltp] ...`, pause for explicit `Approved`,
   then commit Green.
4. Never proceed to the next pair until the Green commit is approved.
5. For standalone docs/tooling/verification tasks (T001–T003, T056–T058),
   stage the named files, show diff, propose `docs:`/`chore:`, pause for
   explicit `Approved`, commit, and check off that task in the same commit.

### Story Completion Order

1. US1 (product catalog + price history)
2. US2 (orders + snapshots)
3. US3 (refunds)
4. US4 (deterministic seed + anomalies)
5. US5 (incremental feeds)

Stories are independently testable at their checkpoints once Foundational and
the noted story prerequisites are complete. No `[P]` tasks exist because this
is a single-agent HITL build with shared files.

### Parallel Opportunities

None marked `[P]`. If staffing changes later, independent Red test files could
be written concurrently only after their shared service interfaces are fixed,
but Green code in `oltp/models.py`, `oltp/products.py`, `oltp/orders.py`,
`oltp/refunds.py`, `oltp/seed.py`, and route modules must remain sequential to
avoid conflicts.

---

## Parallel Example: None (strict HITL sequence)

```text
Execute T001 → T058 in order.
For each behavior: Red task (test commit) → approval → Green task (implementation commit) → approval.
```

---

## Implementation Strategy

### MVP First (US1 only)

1. Complete Phase 1 Setup and Phase 2 Foundational (T001–T019).
2. Complete Phase 3 User Story 1 (T020–T029).
3. **STOP and VALIDATE**: run product/price tests independently:
   `uv run pytest tests/integration/test_products.py
   tests/integration/test_price_changes.py
   tests/integration/test_products_api.py
   tests/integration/test_price_changes_api.py`.
4. This is the smallest independently demoable slice (catalog + history).

### Full E1 Incremental Delivery

1. Setup + Foundational → schema/config/contracts ready.
2. US1 → product catalog and price history works.
3. US2 → orders with snapshots and totals work.
4. US3 → refunds with locking/balances work.
5. US4 → deterministic default/small seeded datasets and anomalies work.
6. US5 → incremental feeds work for E2.
7. Polish → CI Postgres/integration gates, docs, quickstart validation.

### Scope Cut Line

No Airflow, Bronze/Silver/Gold pipeline, ClickHouse, AI/LLM, Kafka/CDC,
clickstream, auth, dashboards, or cloud deployment work is allowed in any
task. T058 explicitly audits SC-009.

---

## Notes

- Every runtime behavior has two adjacent task entries: Red test task first,
  Green implementation task second. Each task has its own commit; the Red
  checkbox is checked with its Green partner in the Green commit.
- Tests MUST use Given-When-Then structure (`# Given`, `# When`, `# Then`
  comments or equivalent explicit naming). Unit tests must not require
  Docker/Postgres/MinIO/ClickHouse. Integration tests are marked
  `pytest.mark.integration` and use the dedicated test database.
- Contract citations resolve to
  [contracts/http-api.md](./contracts/http-api.md),
  [contracts/seed-cli.md](./contracts/seed-cli.md), and
  [data-model.md](./data-model.md); do not duplicate or contradict canonical
  constraints when implementing.
- For every implementation proposal, include an Architecture Note naming SOLID
  principles and GoF patterns used, or explicitly state none apply.
- Stop after each Red/Green commit for explicit `Approved`; silence or a
  generic `continue` is not approval.
