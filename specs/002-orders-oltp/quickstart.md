# Quickstart Validation: E1 OLTP Source

**Feature**: `002-orders-oltp` | **Spec**: [spec.md](./spec.md) |
**Contracts**: [HTTP API](./contracts/http-api.md),
[Seed CLI](./contracts/seed-cli.md) | **Data model**:
[data-model.md](./data-model.md)

Prerequisites: `uv` 0.13+, Docker Engine with Compose v2, `make` (optional),
and `curl`. Ports 5433 (PostgreSQL) and 8001 (ShopPulse API) must be available.
This guide uses `8001` for the ShopPulse API so it does not collide with a
local service on port 8000.

## 1. Prepare environment and start PostgreSQL

```bash
cp .env.example .env   # first time only; keeps local defaults
uv sync --locked
make up                # docker compose up -d --wait
```

Ensure `.env` contains `SHOP_CURRENCY=USD` (or another uppercase ISO 4217 code
for the whole deployment). The API and seed CLI read the same `POSTGRES_*`,
optional `DATABASE_URL`, and `SHOP_CURRENCY` environment settings.

## 2. Initialize a fresh database

Run the single migration command against a fresh `shoppulse` database:

```bash
uv run alembic upgrade head
```

Expected: the five E1 tables (`products`, `price_changes`, `orders`,
`order_lines`, `refunds`) and their keys/indexes exist; re-running the command
is a no-op. No manual SQL is required.

## 3. Start the source service

```bash
uv run uvicorn shop_pulse.api.app:create_app --factory \
  --host 127.0.0.1 --port 8001
```

In another terminal, check health:

```bash
curl -fsS http://127.0.0.1:8001/health
```

Expected: `{"status":"ok","database":"ok"}`.

## 4. Validate product, price-history, order, and refund flows

All examples use timestamps in the past relative to the project date
(2026-12-30), timezone-aware UTC strings, and two-decimal money strings.

### Products and price history

```bash
curl -i -X POST http://127.0.0.1:8001/api/v1/products \
  -H 'Content-Type: application/json' \
  -d '{
    "sku": "DEMO-001",
    "name": "Demo Widget",
    "category": "widgets",
    "initial_price": "19.99",
    "created_at": "2026-01-01T00:00:00Z"
  }'
```

Expected: first call returns `201` with canonical `SKU` `DEMO-001` and a
Product resource; replaying the identical request returns `200` with the same
resource and no duplicate rows.

```bash
curl -i -X POST http://127.0.0.1:8001/api/v1/products/DEMO-001/price-changes \
  -H 'Content-Type: application/json' \
  -d '{
    "change_id": "DEMO-PC-001",
    "price": "21.50",
    "effective_at": "2026-02-01T00:00:00Z",
    "reason": "promotion ended"
  }'
```

Expected: `201`; `GET /api/v1/products/DEMO-001` now reports
`"current_price":"21.50"`. Replaying the same `change_id` returns `200`;
reusing `DEMO-PC-001` with a different price returns `409` and leaves history
unchanged.

```bash
curl -fsS http://127.0.0.1:8001/api/v1/products/DEMO-001/price-history
```

Expected: two entries (the initial price plus the change), ordered
deterministically by effective time. Submit an invalid price change with a
future `effective_at` or a non-positive price and verify `422` with field-level
details and no new history entry.

### Orders

The order timestamp is after the new price took effect, so its line price must
be `21.50`:

```bash
curl -i -X POST http://127.0.0.1:8001/api/v1/orders \
  -H 'Content-Type: application/json' \
  -d '{
    "order_id": "DEMO-ORD-001",
    "customer_reference": "SYNTH-CUST-001",
    "ordered_at": "2026-03-01T10:00:00Z",
    "currency": "USD",
    "total_amount": "42.00",
    "lines": [
      {
        "line_number": 1,
        "product_sku": "DEMO-001",
        "quantity": 2,
        "unit_price": "21.50",
        "discount_amount": "1.00"
      }
    ]
  }'
```

Expected: `201` with `line_total` `"42.00"`; replay returns `200` with no
duplicates. Verify that a subsequent price change does not alter this stored
order.

Negative checks (each must return `422` and persist nothing): wrong
`unit_price` for `ordered_at`, unknown SKU, empty lines, wrong `total_amount`,
currency different from `SHOP_CURRENCY`, and a naive timestamp. Reusing
`DEMO-ORD-001` with different content must return `409`.

### Refunds

```bash
curl -i -X POST http://127.0.0.1:8001/api/v1/refunds \
  -H 'Content-Type: application/json' \
  -d '{
    "refund_id": "DEMO-REF-001",
    "order_id": "DEMO-ORD-001",
    "line_number": 1,
    "amount": "10.00",
    "refunded_at": "2026-03-02T09:00:00Z",
    "reason": "damaged item"
  }'
```

Expected: `201`; replay returns `200`. A second refund of `"32.01"` on the
same line must fail with `422` because the line net is `"42.00"` and only
`"32.00"` remains. A refund time before `ordered_at` must also fail with `422`.

```bash
curl -fsS "http://127.0.0.1:8001/api/v1/orders/DEMO-ORD-001/refunds"
curl -fsS http://127.0.0.1:8001/api/v1/refunds/DEMO-REF-001
```

Expected: the list contains `DEMO-REF-001`; the single-resource read returns
it or `404` when absent.

## 5. Validate incremental feeds

Page through products with a small limit and follow `next_cursor` until it is
`null`:

```bash
curl -fsS "http://127.0.0.1:8001/api/v1/feeds/products?limit=2"
```

Repeat with the returned `next_cursor`:

```bash
curl -fsS "http://127.0.0.1:8001/api/v1/feeds/products?limit=2&cursor=PASTE_CURSOR"
```

Expected across all pages: each matching product appears exactly once in
stable `(recorded_at, recorded_seq)` order, with no gaps or duplicates. The last
page has `"next_cursor": null`; an empty page is returned when no later records
exist. Repeat for `/api/v1/feeds/price-changes`, `/api/v1/feeds/orders` (lines
included), and `/api/v1/feeds/refunds`. A malformed cursor or `limit` outside
1–500 returns `422`.

## 6. Validate the deterministic seed generator

Use an explicit past end date so results are reproducible across calendar days:

```bash
uv run shop-pulse-seed --seed 42 --end-date 2026-12-29 \
  --profile small --manifest /tmp/shop-pulse-seed-small.json
```

Expected: exit code `0`, manifest printed to stdout and written to the path,
including seed, date range, profile, counts, SHA-256 checksums, and anomaly
descriptors. Run the identical command again; counts and checksums must match
and no duplicate rows may appear. Confirm generated records appear in the
incremental feeds, including the documented anomaly rows.

Run the default profile (no `--profile` or `--profile default`) and verify it
completes in under 60 seconds, meets the FR-019 minimum counts, includes all six
required anomaly types, and produces identical manifests on rerun. The seed
command is local-only and is never exposed through HTTP. Submitting the same
anomalous payload through the normal API endpoints must be rejected.

## 7. Run automated verification

Unit tests and quality gates:

```bash
make check
# or explicitly:
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy src tests
uv run pytest -m "not integration"
uv run pre-commit run --all-files
```

PostgreSQL integration tests (requires `make up` and the test database created
by the fixtures):

```bash
make test-integration
# runs: uv run pytest -m integration
```

Run the complete suite:

```bash
uv run pytest
```

Expected: all unit and integration tests pass, including concurrency tests
showing that parallel refund requests cannot over-refund a line and concurrent
duplicate writes preserve idempotency/conflict behavior. The same checks pass
in CI, where a PostgreSQL 16 service container is provided.

## 8. Stop local services

```bash
make down
```

Named volumes are preserved; use `docker compose down -v` only when you
intentionally want to wipe local data.
