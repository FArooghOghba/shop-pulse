# CLI Contract: Deterministic Seed Generator

**Feature**: `002-orders-oltp` | **Date**: 2026-12-30 | **Plan**:
[../plan.md](../plan.md) | **Data model**: [../data-model.md](../data-model.md)

Command:

```bash
uv run shop-pulse-seed [OPTIONS]
# equivalent module entry point:
uv run python -m shop_pulse.oltp.seed [OPTIONS]
```

This is a local developer/admin command only. It is **not** exposed through the
HTTP API and must not weaken the API contracts.

## Options

| Option | Type | Default | Rules |
|---|---|---|---|
| `--seed` | integer | `42` | Non-negative integer; seeds the deterministic RNG and generated identifiers |
| `--days` | integer | `180` | Positive integer number of calendar days covered by generated business timestamps |
| `--end-date` | `YYYY-MM-DD` | yesterday in UTC | Inclusive end date; must be earlier than the current UTC date so generated business timestamps are never in the future |
| `--profile` | `default` or `small` | `default` | Volume profile; see profiles below |
| `--manifest` | file path | none | Optional path to write the JSON manifest; parent directories must exist |

The effective inclusive date range is `[end_date - (days - 1), end_date]`;
`start_date` is computed and reported in the manifest. Business timestamps are
timezone-aware UTC values within this range (end-of-day is `23:59:59Z` on
`end_date`). The manifest includes the actual `start_date` and `end_date`, so
runs are reproducible whenever those effective dates and the other options
match. Default options are deterministic on the same UTC calendar day; pass
`--end-date` explicitly for reproducible cross-day runs.

The command reads database and `SHOP_CURRENCY` settings from the same
environment settings as the service (`POSTGRES_*`, optional `DATABASE_URL`,
`SHOP_CURRENCY`). It does not accept credentials on the command line and never
includes secrets or connection URLs in the manifest or stdout.

## Profiles

| Profile | Clean data requirements | Controlled anomalies |
|---|---|---|
| `default` | 120 products, 3,000 orders, at least 5,000 order lines, 600 refunds, 900 explicit price changes plus 120 initial price entries; spans all days of the effective range; includes multi-line orders and partial/full line refunds | 24 total: 4 of each required type |
| `small` | Reduced deterministic dataset for fast integration tests; still spans the effective range and includes products, price changes, multi-line orders, and refunds | 6 total: 1 of each required type |

Required anomaly types (from [spec.md](../spec.md) FR-020):

- `non_positive_line_quantity`
- `non_positive_line_unit_price`
- `order_total_mismatch`
- `refund_exceeds_line_net`
- `refund_before_order`
- `non_positive_price_change`

Clean records satisfy all normal contract/business rules, including:

- unique/stable identifiers and canonical SKUs;
- product `created_at` before any order for that product and before any price
  change effective time;
- price changes effective within the range and never in the future;
- order line unit price equal to the effective product price at `ordered_at`;
- order total equal to the sum of line totals;
- refund timestamps at or after their order timestamp and not in the future;
- refund totals per line never exceeding line net for clean refunds.

Anomalies are persisted in the **same source tables** and therefore appear in
incremental feeds and normal extraction. They respect structural integrity
(keys, foreign keys, required columns, types) but intentionally violate
business rules. The manifest lists every anomaly's record type, record
identifier, and anomaly type.

`non_positive_price_change` anomalies MUST target dedicated anomaly-only SKUs
with no clean order lines, or use an `effective_at` strictly after every clean
order for the affected SKU, so clean order-line effective-price invariants
remain valid. Clean records MUST still satisfy every normal business rule; only
the listed anomaly rows violate them. Anomaly-derived values must remain
readable through normal resource/feed serializer contracts using canonical
formats.

## Determinism, idempotency, and atomicity

- All randomness comes from a seeded local RNG (`random.Random(seed)`); no
  wall-clock randomness, unstable libraries, or random UUIDs.
- Identifiers and business timestamps are deterministic for the same options
  and include the seed so different seeds do not collide.
- Generation runs in one database transaction: on any validation, conflict, or
  database error, the command exits non-zero and leaves the database unchanged.
- Each generated record has a stable identifier. On rerun:
  - an identifier absent from the source is inserted;
  - an existing identifier with identical normalized business content is left
    untouched;
  - an existing identifier with different content aborts the run with a clear
    conflict error and no changes.
- Re-running with identical options therefore produces identical table counts
  and content checksums with no duplicate rows.

## Manifest

The command always prints the manifest JSON to stdout. If `--manifest PATH` is
given, the identical JSON is also written atomically to that path (UTF-8,
trailing newline).

Example shape (counts illustrate the schema, not fixed expected values):

```json
{
  "schema_version": 1,
  "seed": 42,
  "days": 180,
  "profile": "default",
  "currency": "USD",
  "start_date": "2026-07-03",
  "end_date": "2026-12-29",
  "counts": {
    "products": 120,
    "price_changes": 1024,
    "orders": 3000,
    "order_lines": 6600,
    "refunds": 600,
    "anomalies": 24
  },
  "checksums": {
    "products": "sha256:...",
    "price_changes": "sha256:...",
    "orders": "sha256:...",
    "order_lines": "sha256:...",
    "refunds": "sha256:..."
  },
  "anomalies": [
    {
      "record_type": "order_line",
      "record_id": "ORD-42-000123#line=1",
      "anomaly_type": "non_positive_line_quantity"
    }
  ]
}
```

Notes on manifest fields:

- `counts` are the total generated source rows in each collection, including
  anomaly rows (exact values are deterministic for a given profile/seed/range).
- `checksums` are lowercase `sha256:<hex>` digests over canonical JSON arrays of
  generated rows sorted by primary key. Canonicalization uses sorted object
  keys, compact separators, decimal money as two-decimal strings, timestamps as
  UTC ISO-8601 strings, and excludes server-assigned `recorded_at` and
  `recorded_seq` (which depend on when/where the command runs). All collections
  include generated anomaly rows.
- `anomalies` contains exactly one entry per injected anomaly; `record_type` is
  one of `order`, `order_line`, `refund`, or `price_change`; `record_id` is the
  resource identifier, or `order_id#line=N` for an order line.

## Exit codes

| Exit code | Meaning |
|---|---|
| `0` | Success (fresh insert or idempotent rerun) |
| `2` | Invalid CLI options/profile/date range |
| `1` | Database error, unavailable database, or conflicting existing seeded record (database unchanged) |
