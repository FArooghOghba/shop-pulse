# HTTP API Contract: E1 Source Service

**Feature**: `002-orders-oltp` | **Date**: 2026-12-30 | **Plan**:
[../plan.md](../plan.md) | **Data model**: [../data-model.md](../data-model.md)

Base path: `/api/v1` for domain resources and feeds; `GET /health` is
unversioned. All request and response bodies are JSON (`application/json`).
Unknown request fields are rejected with a validation error.

## Shared conventions

### Money

Monetary fields are **JSON strings** matching exactly two fractional digits
with a maximum of 14 total digits, for example `"19.99"`, `"0.00"`, `"100.50"`.
JSON numbers/floats are rejected. The source validates positivity or
non-negativity per field. Responses always serialize money as two-decimal
strings.

### Timestamps

All timestamps are ISO-8601 strings with an explicit UTC offset or `Z`, for
example `2026-12-30T12:00:00Z` or `2026-12-30T15:30:00+03:30`. Naive timestamps
are rejected. Responses normalize and serialize timestamps in UTC with `Z`.
`recorded_at` values are assigned by the source; client business timestamps
(`created_at`, `effective_at`, `ordered_at`, `refunded_at`) are validated
against the rules below.

### Identifiers and normalization

- `sku` is trimmed and uppercased to its canonical form; responses return the
  canonical SKU. Non-empty after trim; max 64 characters.
- `order_id`, `refund_id`, `change_id`, `customer_reference`: non-empty after
  trim; max 128 characters (customer reference max 128).
- `product_sku` input fields follow the same SKU normalization.
- `name` max 200 chars; `category` max 100; `reason` max 500; blank optional
  strings normalize to `null`.

### Read serialization of stored anomalies

Write/create endpoints reject non-positive money/quantity values and business
rule violations. Read endpoints and feeds may encounter format-valid values
persisted by the local seed anomaly writer (for example `Product.current_price
<= 0`, `PriceChange.price <= 0`, `OrderLine.quantity <= 0`, or
`OrderLine.unit_price <= 0`). Response DTOs MUST serialize those stored values
using canonical two-decimal money strings, ISO UTC timestamps, and exact
identifiers without applying write-only positivity or cross-field business
validation; read endpoints MUST NOT return 500 for seeded anomalies.

### Idempotency and status codes

- The first successful create returns **`201 Created`** with the resource.
- Replaying the same create with an identical normalized payload under the same
  identifier returns **`200 OK`** with the original stored resource, without
  duplicating rows.
- Reusing an existing identifier with different content returns **`409
  Conflict`** and leaves the stored resource unchanged.
- Idempotency lookup and payload comparison happen **before** current-state
  business validation: for example, replaying an accepted order still returns
  the original order even if catalog prices later changed, and replaying an
  accepted refund still returns the original refund even if the line's
  remaining refundable balance is now used up.
- Validation failures return **`422 Unprocessable Entity`** with field-level
  details and persist nothing.
- Missing path resources return **`404 Not Found`**.
- Database unavailability returns **`503 Service Unavailable`**.

### Error envelope

All errors use:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed",
    "details": [
      {"field": "lines[0].unit_price", "message": "must match effective price at ordered_at"}
    ]
  }
}
```

Codes: `validation_error` (422), `not_found` (404), `conflict` (409),
`database_unavailable` (503). `details` is present for validation errors (a
list, possibly empty) and omitted or `[]` for other errors.

### Resources

**Product**

```json
{
  "sku": "SKU-001",
  "name": "Widget",
  "category": "widgets",
  "created_at": "2026-07-01T00:00:00Z",
  "current_price": "19.99",
  "recorded_at": "2026-12-30T12:00:00Z"
}
```

`current_price` is derived from the latest effective price change (latest
`effective_at`, tie-broken by recording sequence).

**PriceChange**

```json
{
  "change_id": "PC-SKU-001-0002",
  "product_sku": "SKU-001",
  "price": "21.50",
  "effective_at": "2026-09-01T00:00:00Z",
  "reason": "promotion ended",
  "recorded_at": "2026-12-30T12:00:00Z"
}
```

**Order**

```json
{
  "order_id": "ORD-0001",
  "customer_reference": "CUST-0001",
  "ordered_at": "2026-08-15T10:30:00Z",
  "currency": "USD",
  "total_amount": "39.98",
  "lines": [
    {
      "line_number": 1,
      "product_sku": "SKU-001",
      "quantity": 2,
      "unit_price": "19.99",
      "discount_amount": "0.00",
      "line_total": "39.98"
    }
  ],
  "recorded_at": "2026-12-30T12:00:00Z"
}
```

Lines are returned sorted by `line_number ASC`. `line_total` is computed as
`quantity * unit_price - discount_amount`.

**Refund**

```json
{
  "refund_id": "REF-0001",
  "order_id": "ORD-0001",
  "line_number": 1,
  "amount": "10.00",
  "refunded_at": "2026-08-20T09:00:00Z",
  "reason": "damaged item",
  "recorded_at": "2026-12-30T12:00:00Z"
}
```

**Feed page**

```json
{
  "items": [],
  "next_cursor": null
}
```

`next_cursor` is an opaque string or `null` when no later matching records
exist.

## Endpoints

### `GET /health`

Returns `200` with `{"status": "ok", "database": "ok"}` when the service can
execute a database query; otherwise returns `503` with the error envelope and
code `database_unavailable`.

### Products

#### `POST /api/v1/products`

Create an immutable product and its initial price history entry atomically.

Request:

```json
{
  "sku": "SKU-001",
  "name": "Widget",
  "category": "widgets",
  "initial_price": "19.99",
  "created_at": "2026-07-01T00:00:00Z"
}
```

Validation:

- `created_at` is required, timezone-aware, and not later than the source
  clock (`created_at <= recorded_at`).
- `initial_price` is positive money.
- Initial price is stored as a `PriceChange` with deterministic identifier
  `initial:<SKU>`, `effective_at = created_at`, and the product's recorded
  timestamp.

Responses: `201`/`200` Product; `409` if SKU exists with different content;
`422` validation error.

#### `GET /api/v1/products/{sku}`

Returns `200` Product (canonical SKU path parameter); `404` if absent.

#### `GET /api/v1/products/{sku}/price-history`

Returns `200`:

```json
{"items": []}
```

Items are `PriceChange` resources ordered by
`effective_at ASC, recorded_seq ASC` (recording sequence is internal). Returns
`404` if the product does not exist.

#### `POST /api/v1/products/{sku}/price-changes`

Request:

```json
{
  "change_id": "PC-SKU-001-0002",
  "price": "21.50",
  "effective_at": "2026-09-01T00:00:00Z",
  "reason": "promotion ended"
}
```

Validation:

- Product must exist (`404` if path SKU unknown).
- `price` is positive money.
- `effective_at` is timezone-aware, must not be later than the source clock /
  `recorded_at`, and must not be earlier than the product's `created_at`.
- `change_id` is globally unique across products.

Responses: `201`/`200` PriceChange; `409` on conflicting `change_id`; `422`
validation error.

### Orders

#### `POST /api/v1/orders`

Request:

```json
{
  "order_id": "ORD-0001",
  "customer_reference": "CUST-0001",
  "ordered_at": "2026-08-15T10:30:00Z",
  "currency": "USD",
  "total_amount": "39.98",
  "lines": [
    {
      "line_number": 1,
      "product_sku": "SKU-001",
      "quantity": 2,
      "unit_price": "19.99",
      "discount_amount": "0.00"
    }
  ]
}
```

Validation:

- At least one line; line numbers unique across the order; line numbers are
  positive integers.
- `ordered_at` is timezone-aware and not later than the source clock /
  `recorded_at` (`ordered_at <= recorded_at`).
- `currency` is an uppercase three-letter ISO code equal to configured
  `SHOP_CURRENCY`; lowercase is rejected rather than normalized, and any other
  currency is a validation error.
- Each line's SKU exists; `quantity > 0`; `unit_price > 0`; `0 <=
  discount_amount <= quantity * unit_price`.
- Each line's `unit_price` equals the product's effective price at `ordered_at`
  (latest `effective_at <= ordered_at`, recording-sequence tie-break). No
  effective price (for example an order before the product's `created_at`) is a
  validation error.
- `total_amount` equals the sum of all line totals
  (`quantity * unit_price - discount_amount`).
- Order, lines, and validation are one atomic transaction; any failure persists
  nothing.

Responses: `201`/`200` Order; `409` on conflicting `order_id`; `422`
validation error with field details (for example `lines[0].unit_price`).

#### `GET /api/v1/orders/{order_id}`

Returns `200` Order; `404` if absent.

### Refunds

#### `POST /api/v1/refunds`

Request:

```json
{
  "refund_id": "REF-0001",
  "order_id": "ORD-0001",
  "line_number": 1,
  "amount": "10.00",
  "refunded_at": "2026-08-20T09:00:00Z",
  "reason": "damaged item"
}
```

Validation:

- `order_id` and `line_number` must identify an existing order line; otherwise
  `422` with field-level details and no persistence.
- `amount` is positive money.
- `refunded_at` is timezone-aware, not earlier than the order's `ordered_at`,
  and not later than the source clock / `recorded_at` (`refunded_at <=
  recorded_at`).
- The sum of existing refunds for the line plus `amount` must not exceed that
  line's net amount (`line_total = quantity * unit_price - discount_amount`).
- Refund creation locks the target order line before summing and inserting so
  concurrent requests cannot over-refund.

Responses: `201`/`200` Refund; `409` on conflicting `refund_id`; `422`
validation error.

#### `GET /api/v1/refunds/{refund_id}`

Returns `200` Refund; `404` if absent.

#### `GET /api/v1/orders/{order_id}/refunds`

Optional query parameter `line_number` (positive integer). Returns `200`:

```json
{"items": []}
```

Items are Refund resources ordered by `refunded_at ASC, recorded_seq ASC`.
Returns `404` if the order does not exist, or if `line_number` is supplied and
does not exist on that order; `422` for invalid `line_number`.

### Incremental change feeds

All feeds return a **Feed page** of their resource type, ordered by
`(recorded_at ASC, recorded_seq ASC)` (recording sequence internal). Query
parameters:

- `limit`: integer 1..500, default 100; out-of-range is `422`.
- `cursor`: optional opaque cursor returned as `next_cursor` by the previous
  page; malformed or tampered cursor is `422`.

Endpoints:

- `GET /api/v1/feeds/products` — Product resources.
- `GET /api/v1/feeds/price-changes` — PriceChange resources.
- `GET /api/v1/feeds/orders` — Order resources with lines included and sorted
  by `line_number ASC`.
- `GET /api/v1/feeds/refunds` — Refund resources.

When no items match after the cursor, return `{"items": [], "next_cursor":
null}`. When items are returned, `next_cursor` is non-null only if at least one
more matching record exists after the last returned `(recorded_at,
recorded_seq)` pair.
