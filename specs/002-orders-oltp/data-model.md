# Data Model: E1 OLTP Source

**Feature**: `002-orders-oltp` | **Date**: 2026-12-30 | **Spec**:
[spec.md](./spec.md) | **Plan**: [plan.md](./plan.md)

This model is the target relational design for PostgreSQL. Structural
integrity (primary keys, foreign keys, required columns, uniqueness, types) is
enforced by the schema; business validation rules are enforced by Pydantic
contracts and domain services. The local seed command has a privileged direct
writer for its documented anomaly subset, so the schema intentionally avoids
business `CHECK` constraints that would block those fixtures.

## Entity relationship overview

```mermaid
erDiagram
    PRODUCTS ||--o{ PRICE_CHANGES : "has history"
    PRODUCTS ||--o{ ORDER_LINES : "referenced by"
    ORDERS ||--|{ ORDER_LINES : "contains"
    ORDER_LINES ||--o{ REFUNDS : "refunded by"
    ORDERS ||--o{ REFUNDS : "via lines"

    PRODUCTS {
        text sku PK
        text name
        text category
        timestamptz created_at
        timestamptz recorded_at
        bigint recorded_seq
    }
    PRICE_CHANGES {
        text change_id PK
        text product_sku FK
        numeric price
        timestamptz effective_at
        text reason
        timestamptz recorded_at
        bigint recorded_seq
    }
    ORDERS {
        text order_id PK
        text customer_reference
        timestamptz ordered_at
        char currency
        numeric total_amount
        timestamptz recorded_at
        bigint recorded_seq
    }
    ORDER_LINES {
        text order_id PK, FK
        integer line_number PK
        text product_sku FK
        integer quantity
        numeric unit_price
        numeric discount_amount
    }
    REFUNDS {
        text refund_id PK
        text order_id FK
        integer line_number FK
        numeric amount
        timestamptz refunded_at
        text reason
        timestamptz recorded_at
        bigint recorded_seq
    }
```

## Conventions

- **Money**: `NUMERIC(14, 2)` in PostgreSQL; API contracts use canonical decimal
  strings with exactly two fractional digits, max 14 digits, no floats.
  Business rules define positivity/non-negativity per field.
- **Timestamps**: `TIMESTAMPTZ`, stored and returned in UTC. Client-supplied
  business timestamps must be timezone-aware ISO-8601; server recording
  timestamps (`recorded_at`) are assigned by the source. Future business
  timestamps are rejected where the spec requires it. The source captures one
  clock instant per request/transaction and uses it for both validation and
  `recorded_at`, so accepted records satisfy `created_at`/`effective_at`/
  `ordered_at`/`refunded_at <= recorded_at`.
- **Read vs write validation**: Write/create contracts enforce all positivity,
  cross-field, and business rules. Read DTOs and response serializers enforce
  only canonical formats, types, UTC timestamps, identifiers, and field
  presence, so format-valid stored anomaly values remain readable through
  product, price-history, order, refund, and feed endpoints without 500s.
- **Identifiers**: Client-supplied business identifiers are non-empty strings up
  to 128 characters and globally unique for their resource
  (`products.sku` up to 64, others up to 128). SKUs are trimmed and uppercased
  to a canonical key; case-insensitive uniqueness is therefore guaranteed.
- **Recording metadata**: `recorded_at` (source-assigned UTC timestamp) and
  `recorded_seq` (`BIGINT GENERATED ALWAYS AS IDENTITY`) provide deterministic
  ordering and incremental feed cursors. They are internal to the source and
  are not used to compare idempotent replay payloads.
- **Immutability**: Products, price changes, orders, order lines, and refunds
  are insert-only. No product/order/refund update or delete operations exist.
- **Idempotency**: unique business identifiers are database primary keys.
  Identical normalized payload replay returns the stored resource; different
  content for an existing identifier is a conflict.

## Entities

### Product (`products`)

| Field | Type | Constraints / rules |
|---|---|---|
| `sku` | `TEXT` (max 64) | Primary key; trimmed, trimmed-and-uppercased canonical key; non-empty; immutable |
| `name` | `TEXT` (max 200) | Required, non-empty; immutable |
| `category` | `TEXT` (max 100) | Required, non-empty; immutable |
| `created_at` | `TIMESTAMPTZ` | Required business creation timestamp; timezone-aware; not in the future; `created_at <= recorded_at`; immutable |
| `recorded_at` | `TIMESTAMPTZ` | Required, source-assigned `now()`; not client-controlled |
| `recorded_seq` | `BIGINT` | `GENERATED ALWAYS AS IDENTITY`; unique per row; feed tie-breaker |

Relationships and rules:

- Creating a product also creates its initial price row in `price_changes`
  atomically. The initial price row has deterministic identifier
  `initial:<sku>`, `price = initial_price`, `effective_at = product.created_at`,
  and a null or documented reason (implementation uses `initial price`).
- Deleting a product is prohibited; no update path exists for SKU, name, or
  category.
- Index: `(recorded_at, recorded_seq)` for the product change feed.

### Price Change (`price_changes`)

| Field | Type | Constraints / rules |
|---|---|---|
| `change_id` | `TEXT` (max 128) | Primary key; client-supplied for explicit changes; unique globally; initial row uses `initial:<sku>` |
| `product_sku` | `TEXT` (max 64) | Foreign key `products.sku`; required; immutable |
| `price` | `NUMERIC(14, 2)` | Required; must be `> 0.00` for normal writes; exact two decimals |
| `effective_at` | `TIMESTAMPTZ` | Required; timezone-aware; must be `<= recorded_at` and `>= product.created_at` |
| `reason` | `TEXT` | Optional; max 500 characters; trimmed; empty treated as null |
| `recorded_at` | `TIMESTAMPTZ` | Required, source-assigned; immutable |
| `recorded_seq` | `BIGINT` | `GENERATED ALWAYS AS IDENTITY`; immutable; feed tie-breaker |

Rules:

- Append-only; no update/delete.
- Multiple changes may share `effective_at`; deterministic order is
  `(effective_at ASC, recorded_seq ASC)`. The effective price at a timestamp
  is the row with the greatest `effective_at <= timestamp`, tie-broken by
  greatest `recorded_seq`; if no such row exists (for example a backdated order
  before `product.created_at`), the order is rejected.
- Indexes: `(product_sku, effective_at, recorded_seq)` for point-in-time
  lookup/history; `(recorded_at, recorded_seq)` for the price-change feed.

### Order (`orders`)

| Field | Type | Constraints / rules |
|---|---|---|
| `order_id` | `TEXT` (max 128) | Primary key; client-supplied; unique globally; immutable |
| `customer_reference` | `TEXT` (max 128) | Required, non-empty synthetic reference; no real PII; immutable |
| `ordered_at` | `TIMESTAMPTZ` | Required, timezone-aware business timestamp; not in the future; `ordered_at <= recorded_at`; immutable |
| `currency` | `CHAR(3)` | Required ISO 4217 uppercase; lowercase rejected, not normalized; must equal configured shop currency in the service layer; immutable |
| `total_amount` | `NUMERIC(14, 2)` | Required; exact two decimals; normal write requires it to equal sum of line net amounts (`quantity * unit_price - discount_amount`); immutable |
| `recorded_at` | `TIMESTAMPTZ` | Required, source-assigned; immutable |
| `recorded_seq` | `BIGINT` | `GENERATED ALWAYS AS IDENTITY`; immutable; feed tie-breaker |

Rules:

- Order creation, line inserts, and initial validation commit in one transaction
  with no partial rows on failure.
- Index: `(recorded_at, recorded_seq)` for the order feed.

### Order Line (`order_lines`)

| Field | Type | Constraints / rules |
|---|---|---|
| `order_id` | `TEXT` (max 128) | Composite PK part; FK `orders.order_id`; immutable |
| `line_number` | `INTEGER` | Composite PK part; positive integer; unique within the order; immutable |
| `product_sku` | `TEXT` (max 64) | FK `products.sku`; required; immutable |
| `quantity` | `INTEGER` | Required; normal write requires `> 0`; immutable |
| `unit_price` | `NUMERIC(14, 2)` | Required; normal write requires `> 0` and equal to product effective price at `orders.ordered_at`; immutable snapshot |
| `discount_amount` | `NUMERIC(14, 2)` | Required; normal write requires `0 <= discount_amount <= quantity * unit_price`; immutable |

Derived values (not stored columns):

- `line_total = quantity * unit_price - discount_amount` (exact decimal; may be
  `0.00` when discount equals gross).
- Order `total_amount` must equal the sum of all line totals for normal writes.

### Refund (`refunds`)

| Field | Type | Constraints / rules |
|---|---|---|
| `refund_id` | `TEXT` (max 128) | Primary key; client-supplied; unique globally; immutable |
| `order_id` | `TEXT` (max 128) | Required; composite FK to `order_lines(order_id, line_number)`; immutable |
| `line_number` | `INTEGER` | Required; composite FK to `order_lines`; immutable |
| `amount` | `NUMERIC(14, 2)` | Required; normal write requires `> 0.00`; exact two decimals; immutable |
| `refunded_at` | `TIMESTAMPTZ` | Required, timezone-aware; normal write requires `>= orders.ordered_at` and `<= recorded_at`; immutable |
| `reason` | `TEXT` | Optional; max 500 characters; trimmed; empty treated as null |
| `recorded_at` | `TIMESTAMPTZ` | Required, source-assigned; immutable |
| `recorded_seq` | `BIGINT` | `GENERATED ALWAYS AS IDENTITY`; immutable; feed tie-breaker |

Rules:

- Refund targets exactly one order line. Sum of refund amounts for a line must
  be `<= line_total` for normal writes. Creation locks the order-line row
  (`SELECT ... FOR UPDATE`) and performs the sum/insert in one transaction so
  concurrent requests cannot over-refund.
- Indexes: `(order_id, line_number)` for remaining-balance/list queries;
  `(recorded_at, recorded_seq)` for the refund feed.

## Incremental feeds

- Each root table exposes one feed ordered by `(recorded_at ASC, recorded_seq
  ASC)`.
- Cursor is an opaque base64url-encoded JSON object containing the last
  returned `recorded_at` (UTC ISO-8601) and `recorded_seq`; it is validated on
  decode. Query uses strict keyset comparison `(recorded_at, recorded_seq) >
  (cursor_at, cursor_seq)`.
- Page limit defaults to 100, must be between 1 and 500. `next_cursor` is
  present only when at least one more row exists.
- Order feed items include their order lines; line order is by `line_number
  ASC`.
- Product feed reflects immutable product creation records; price changes are
  read from the price-change feed. Product resource reads expose derived
  `current_price` from the latest effective price change.

## Controlled anomaly fixtures

The seed command writes normal clean rows through contracts/services and
controlled anomalies through a local-only privileged writer that still respects
structural keys/FKs, `NOT NULL`, and types. Required anomaly types and example
business violations:

| Anomaly type | Business violation stored in source tables |
|---|---|
| `non_positive_line_quantity` | Order line `quantity <= 0` while order/line FKs remain valid |
| `non_positive_line_unit_price` | Order line `unit_price <= 0` while FKs remain valid |
| `order_total_mismatch` | Stored order `total_amount` differs from sum of line totals |
| `refund_exceeds_line_net` | Refund `amount` exceeds line net/remaining refundable amount |
| `refund_before_order` | Refund `refunded_at` is earlier than the order's `ordered_at` |
| `non_positive_price_change` | Price change `price <= 0` while product FK remains valid |

Default profile injects 4 anomalies of each type (24 total); the small profile
injects 1 of each type (6 total). Every anomaly row has a deterministic
identifier and is included in the manifest with its type and record type/id.

`non_positive_price_change` anomalies MUST target dedicated anomaly-only SKUs
that have no clean order lines, or use an `effective_at` strictly after every
clean order for that SKU, so clean order-line effective-price invariants remain
true. The affected product may still derive a non-positive `current_price`;
product reads and product feed pages MUST serialize that value as a canonical
two-decimal string instead of failing validation or returning 500.

## Validation matrix (normal API path)

| Rule | Contract layer | Service/transaction layer |
|---|---|---|
| Required fields, string bounds, exact money format, timezone-aware timestamps, unknown fields rejected | Yes | — |
| Currency format is uppercase 3-letter ISO 4217 (lowercase rejected) | Yes | — |
| Currency equals configured shop currency | — | Yes |
| Product/price/order/refund identifiers, trimmed SKU canonicalization | Yes | Unique conflicts/replay resolution |
| Price > 0, order quantity > 0, line unit price > 0, discount range, total equality | Yes | Cross-record effective-price check and total computation |
| Price effective time <= now and >= product creation time | — | Yes |
| Product `created_at`, order `ordered_at`, refund `refunded_at` <= source clock/`recorded_at` | — | Yes, single captured clock |
| Order line price equals effective product price at `ordered_at` | — | Yes |
| Refund order/line existence, refunded_at >= ordered_at, amount <= remaining | — | Yes, with row lock |
| Idempotent replay vs conflicting payload | — | Yes, inside transaction |
| Feed cursor validity, ordering, pagination | Yes | Yes |
| Read DTOs serialize format-valid stored anomaly values without business validation | Yes | — |
