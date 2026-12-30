# Feature Specification: Orders, Refunds, and Price-Change OLTP Source

**Feature Branch**: `002-orders-oltp`

**Created**: 2026-12-30

**Status**: Draft

**Input**: E1 of the ShopPulse roadmap: the operational source schema, data
contracts, minimal source endpoints, and a deterministic seeded data generator
for orders, refunds, and product price changes.

## Clarifications

### Session 2026-12-30

- Q: Should the source reject an order line whose unit price does not match the product's price effective at the order timestamp? → A: Yes — reject unless the line unit price equals the product's price effective at the order timestamp.
- Q: Should the source reject product price changes whose effective timestamp is in the future? → A: Yes — reject price changes with an effective timestamp later than the current recording time.
- Q: Should the generator's controlled anomalies live in the same source records that the incremental feeds return, or in a separate store? → A: Same source tables and incremental feeds, visible to normal extraction.
- Q: How should the source handle currency across products, prices, orders, and refunds? → A: One shop-wide ISO 4217 currency configured per deployment (default USD); mismatched order currency is rejected.
- Q: Should product name and category be editable after a product is created, or should a product be immutable apart from its price changes? → A: Product SKU, name, and category are immutable after creation; only price history changes over time.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Maintain Product Catalog and Price History (Priority: P1)

A data producer registers products and records product price changes over time.
Every accepted price change is kept as immutable history so later pipeline
stages can reconstruct the price that was effective at any point in time.

**Why this priority**: Product identity and price history are prerequisites for
orders, refunds, and the planned Silver SCD Type 2 price dimension.

**Independent Test**: Register a product, add several price changes (including
an out-of-order change), retrieve its history and current price, and replay one
change to verify idempotency and conflict handling.

**Acceptance Scenarios**:

1. **Given** no product exists for a SKU, **When** a producer registers a
   product with a unique SKU, name, category, and positive initial price,
   **Then** the product is stored and its initial price appears in the price
   history with effective and recorded timestamps.
2. **Given** an existing product, **When** a producer records a positive price
   change with an effective timestamp, **Then** the prior price remains in the
   history and the current price reflects the latest effective change, even
   when changes arrive out of effective-time order.
3. **Given** an accepted price change, **When** the same change identifier and
   identical content are submitted again, **Then** the original result is
   returned and no duplicate history entry is created.
4. **Given** an existing price change identifier, **When** different content is
   submitted under the same identifier, **Then** the request is rejected as a
   conflict and stored history is unchanged.
5. **Given** a non-positive price, a future effective timestamp, or an unknown
   product, **When** a change is submitted, **Then** validation rejects it and
   no state changes.

---

### User Story 2 - Capture Orders with Price Snapshots (Priority: P1)

A producer submits customer orders containing one or more product lines. The
source stores each line's unit price and discount at order time, computes and
checks the order total, and makes accepted orders immutable.

**Why this priority**: Orders and their lines are the primary sales fact source
for all downstream Bronze, Silver, and Gold work.

**Independent Test**: Submit a valid multi-line order, retrieve it, change a
product's price afterwards, and verify the original order line prices remain
unchanged; replay the order and verify no duplicate is created.

**Acceptance Scenarios**:

1. **Given** known products and a valid order with a customer reference, order
   timestamp, currency, and at least one line whose unit price matches the
   product's price effective at the order timestamp, **When** the order is
   submitted, **Then** the order and all lines are stored atomically with each
   line's unit price snapshot and the total equal to the sum of line net
   amounts.
2. **Given** an accepted order, **When** any product price changes later,
   **Then** retrieving the order returns the original line unit prices,
   discounts, and total unchanged.
3. **Given** an accepted order, **When** the same order identifier and identical
   content are submitted again, **Then** the original order is returned and no
   duplicate is created.
4. **Given** an existing order identifier, **When** different content is
   submitted under the same identifier, **Then** the request is rejected as a
   conflict and the original order is unchanged.
5. **Given** an invalid order, such as no lines, an unknown SKU, a non-positive
   quantity or unit price, a unit price different from the product's effective
   price at the order timestamp, a currency different from the configured shop
   currency, a discount greater than the line gross amount, a total that does
   not match the lines, or a timezone-naive timestamp, **When** it is submitted,
   **Then** it is rejected with field-level errors and no order or order line is
   persisted.

---

### User Story 3 - Record Partial and Full Line Refunds (Priority: P1)

A producer records refunds against specific lines of accepted orders. Multiple
partial refunds are allowed, and refunds can never exceed the amount remaining
on the line.

**Why this priority**: Refunds are required for accurate net revenue analysis
and product-level attribution in later pipeline stages.

**Independent Test**: Submit an order line, record two partial refunds that reach
the line total, attempt a third that exceeds the remainder, and verify refund
balances, idempotency, and rejection behavior.

**Acceptance Scenarios**:

1. **Given** an accepted order line with a positive net amount, **When** a valid
   partial refund for that line is recorded, **Then** the refund is stored and
   the line's remaining refundable amount decreases by the refund amount.
2. **Given** a line with prior partial refunds, **When** another refund is
   submitted within the remaining amount, **Then** it is accepted; **When** a
   refund would exceed the remaining amount, **Then** it is rejected and no
   state changes.
3. **Given** an accepted refund, **When** the same refund identifier and
   identical content are submitted again, **Then** the original result is
   returned and no duplicate is created; **When** different content reuses the
   identifier, **Then** the request is rejected as a conflict.
4. **Given** an unknown order or line, a non-positive amount, or a refund time
   earlier than the order time, **When** a refund is submitted, **Then** it is
   rejected with field-level errors and no state changes.

---

### User Story 4 - Generate Deterministic Seeded Source Data (Priority: P1)

A developer runs a local generation command to populate a reproducible
multi-month dataset containing products, price changes, orders, lines, and
refunds, plus a small, documented set of anomalies for downstream quarantine
testing.

**Why this priority**: Every later pipeline epic needs stable, realistic input
data and known bad records to verify quarantine and idempotency.

**Independent Test**: Run the generator twice with the same seed, date range,
and volume profile; compare counts, content checksums, and manifests; verify
the anomalies and the absence of duplicate rows.

**Acceptance Scenarios**:

1. **Given** a seed, date range, and volume profile, **When** the generator is
   run, **Then** it creates products, price changes, orders, order lines, and
   refunds spanning the requested period and reports a machine-readable
   manifest with counts and content checksums.
2. **Given** the same generator parameters, **When** generation is run twice,
   **Then** the resulting row counts and content checksums are identical and
   the second run creates no duplicate records.
3. **Given** the default profile, **When** generation runs, **Then** the clean
   records satisfy all normal contract rules, a deterministic set of documented
   anomalies is persisted in the same source tables and returned by the
   incremental feeds, and every anomaly is listed in the manifest.
4. **Given** the documented anomaly cases, **When** the same invalid content is
   submitted through the normal ingestion interface, **Then** the normal
   contracts reject it; the anomaly-writing path is available only through the
   local developer command and is never exposed by the source service.

---

### User Story 5 - Read Incremental Changes for Extraction (Priority: P2)

A pipeline consumer retrieves source records created or changed after a cursor,
page by page, without duplicates or gaps so extraction can be rerun safely.

**Why this priority**: Incremental extraction in E2 depends on a stable,
resumable read contract, but core ingestion remains the first priority.

**Independent Test**: Create and update records around cursor boundaries, page
through each collection with a small page size, and verify every matching
record is returned exactly once in stable order.

**Acceptance Scenarios**:

1. **Given** a collection of products, price changes, orders, or refunds,
   **When** a consumer requests records after a cursor with a page size,
   **Then** only matching later records are returned in a stable ascending
   order with a next cursor.
2. **Given** multiple records sharing the same change timestamp, **When** the
   consumer pages through the results, **Then** the tie-break ordering returns
   each record exactly once with no duplicates or gaps.
3. **Given** no records have changed since the cursor, **When** the consumer
   requests the next page, **Then** an empty page is returned with no next
   cursor.

---

### Edge Cases

- Reusing an existing identifier with identical content is an idempotent replay;
  reusing it with different content is a conflict, including duplicate SKUs,
  price-change identifiers, order identifiers, and refund identifiers.
- Price changes may arrive out of effective-time order; history order and
  current price selection must remain deterministic, with recording order as
  the tie-breaker for equal effective timestamps.
- Money values with more than two decimal places, non-finite values, or
  negative amounts where positivity is required are rejected.
- Timestamps without timezone information are rejected; timestamps with offsets
  are normalized and returned in UTC.
- An order whose timestamp precedes the product's first effective price has no
  effective price and is rejected.
- Future-dated price changes are rejected; backdated price changes are accepted
  as long as they are not earlier than the product's creation time.
- An order line with discount equal to its gross amount is valid and has a zero
  net amount; such a line cannot receive a positive refund.
- A failure partway through an order or refund write leaves no partial rows,
  and concurrent writes targeting the same identifier or order line MUST NOT
  violate idempotency or over-refund invariants.
- Generator reruns on a database containing the same seeded data are safe and
  idempotent; incompatible existing data with the same seeded identifiers fails
  clearly instead of being silently overwritten.
- Controlled generator anomalies may violate business validation rules but must
  not violate structural integrity such as required columns or product/order
  references.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The source MUST maintain a product catalog where each product has
  a unique, trimmed, case-insensitive SKU, a name, a category, and a creation
  timestamp; SKU, name, and category are immutable after creation and products
  are never deleted in v1.
- **FR-002**: Creating a product MUST record its positive initial price as the
  first entry in that product's price history.
- **FR-003**: The source MUST store price changes as immutable, append-only
  history entries with a unique client-supplied change identifier, product SKU,
  positive price, effective timestamp, recorded timestamp, and optional reason.
  A price change whose effective timestamp is later than its recording time or
  earlier than the product's creation time MUST be rejected.
- **FR-004**: Price history MUST be retrievable in deterministic order, and the
  current price MUST be derived from the latest effective price change with
  recording order as the tie-breaker; edits and deletions of history are
  prohibited.
- **FR-005**: The source MUST accept orders with a unique client-supplied order
  identifier, non-PII customer reference, order timestamp, currency, and one or
  more lines; each line has a line number unique within the order, product SKU,
  positive integer quantity, positive unit price, and non-negative discount not
  exceeding its gross amount.
- **FR-006**: An order's total amount MUST be provided and MUST equal the sum of
  its line net amounts (`quantity × unit_price − discount`); each line's unit
  price MUST equal the product's price effective at the order timestamp (the
  latest effective change at or before that timestamp, using recording order
  for ties). Price mismatches, total mismatches, duplicate line numbers, empty
  orders, and unknown SKUs MUST be rejected.
- **FR-007**: Orders and their lines MUST be stored atomically and remain
  immutable after acceptance; order lines preserve the unit-price snapshot at
  order time and MUST NOT change when product prices change later.
- **FR-008**: The source MUST accept line-level refunds with a unique
  client-supplied refund identifier, existing order and line reference,
  positive amount, refund timestamp not earlier than the order timestamp, and
  optional reason.
- **FR-009**: The sum of accepted refunds for a line MUST NOT exceed that line's
  net amount; multiple partial refunds are allowed, and every over-refund or
  unknown-order/line request MUST be rejected without persisting anything.
- **FR-010**: Product creation, price-change recording, order creation, and
  refund recording MUST be idempotent by their respective identifiers:
  identical replays return the original result without duplicating data, while
  conflicting payloads for an existing identifier are rejected.
- **FR-011**: All accepted writes MUST be validated by shared data contracts
  that reject invalid field values and produce clear field-level errors, with
  no partial persistence on failure.
- **FR-012**: All monetary amounts MUST use exact decimal values with two
  fractional digits and no floating-point representation. The deployment MUST
  use one shop-wide ISO 4217 currency configured through environment settings
  with a default of USD; every order currency MUST match it, mismatches MUST be
  rejected, and no currency conversion is supported in v1.
- **FR-013**: All timestamps MUST be timezone-aware on input, stored and
  returned in UTC, and recording timestamps MUST be assigned by the source.
- **FR-014**: The source interface MUST allow creating and retrieving products
  and their price history, creating and retrieving orders, creating and
  retrieving refunds, and listing refunds for an order or line, while
  distinguishing validation failures, not-found resources, and identifier
  conflicts.
- **FR-015**: The source MUST expose incremental change feeds for products,
  price changes, orders, and refunds using an opaque cursor and page limit,
  returning stable, duplicate-free, gap-free ascending pages and an empty page
  when no later changes exist.
- **FR-016**: The persistence schema MUST be reproducible from a fresh local
  database through documented versioned migrations and one initialization
  command, without manual SQL steps.
- **FR-017**: A local developer generation command MUST accept a seed, a date
  range (default 180 days), and a volume profile, and MUST NOT be exposed
  through any service endpoint.
- **FR-018**: With identical seed, date range, and volume profile, generation
  MUST be reproducible across runs: identical records, counts, and content
  checksums, with reruns safe against duplicates and conflicting existing
  seeded data failing clearly.
- **FR-019**: The default 180-day generation profile MUST produce at least 100
  products, 2,000 orders, 5,000 order lines, 400 refunds, and 600 price changes,
  including multi-line orders and partial and full line refunds; clean records
  MUST obey all normal business rules, including price snapshots matching the
  effective product price at the order time.
- **FR-020**: The generator MUST support a deterministic, documented anomaly
  subset covering at least non-positive line quantity, non-positive line unit
  price, order total mismatch, refund exceeding line net amount, refund
  timestamp before order timestamp, and non-positive price change. Anomalies
  MUST be persisted in the same source tables and returned by the incremental
  feeds so normal extraction sees them, and the manifest MUST list every
  injected anomaly's record identifier and anomaly type.
- **FR-021**: The generator MUST produce a machine-readable manifest containing
  seed, date range, profile, row counts, content checksums, and anomaly
  descriptors.
- **FR-022**: The anomaly-writing path MUST be reachable only through the local
  developer command and MUST NOT weaken validation on the normal source
  interface.
- **FR-023**: Source configuration such as connection settings MUST come from
  environment variables with local development defaults matching the existing
  local stack; secrets MUST NOT be committed.
- **FR-024**: E1 MUST NOT add orchestration, Bronze/Silver/Gold pipeline logic,
  or AI functionality, and MUST use synthetic customer references only.

### Key Entities

- **Product**: A sellable item identified by SKU, with name, category, and
  creation timestamp; its current price is derived from price history.
- **Price Change**: An immutable event for one product carrying a unique change
  identifier, new price, effective timestamp, recorded timestamp, and optional
  reason.
- **Order**: An immutable customer purchase header with unique order identifier,
  non-PII customer reference, order timestamp, currency, total amount, and
  recording timestamp.
- **Order Line**: One product line within an order (the declared fact grain is
  one row per order line), carrying line number, SKU, quantity, unit-price
  snapshot, discount amount, and net amount.
- **Refund**: An immutable line-level reversal with unique refund identifier,
  order and line reference, positive amount, refund timestamp, optional reason,
  and recording timestamp.
- **Seed Manifest**: A machine-readable generation report containing parameters,
  row counts, content checksums, and the identifiers and types of controlled
  anomalies.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A developer can initialize a fresh local database and start the
  source service using only the documented commands, with no manual SQL steps.
- **SC-002**: Every acceptance scenario for product/price, order, and refund
  stories is covered by automated tests, and every rejected mutation leaves
  zero partial records in 100% of those tests.
- **SC-003**: Replaying an identical write 100% of the time returns the original
  result with no duplicate rows, and 100% of conflicting identifier reuse
  attempts are rejected without modifying stored data.
- **SC-004**: After any number of subsequent product price changes, previously
  accepted order line prices, discounts, and totals remain exactly unchanged.
- **SC-005**: Paging through an incremental feed returns every matching record
  exactly once in stable order with no duplicates or gaps across all tested
  cursors and tie-break boundaries.
- **SC-006**: With identical parameters, two default seed runs produce
  identical row counts and content checksums, no duplicate records, and each
  run completes in under 60 seconds on a normal developer machine.
- **SC-007**: The default seed run includes every required anomaly type, its
  manifest accounts for 100% of injected anomalies, and the normal ingestion
  interface rejects those same invalid payloads.
- **SC-008**: Automated lint, formatting, strict type checking, unit tests, and
  integration tests against the local stack all pass locally and in CI.
- **SC-009**: E1 introduces no orchestration, lake, warehouse, or AI code.

## Assumptions

- E1 is a local, single-tenant development source with no authentication or
  authorization and no real customer data; customer references are synthetic.
- All amounts use one shop-wide currency configured per deployment (default
  USD) with two decimal places and no foreign exchange conversion.
- Full-order refunds are represented as line-level refunds across the affected
  order lines; partial line refunds are the primitive refund operation.
- The generator writes clean records under normal contracts and writes its
  controlled anomalies only through a privileged local seeding path that is not
  exposed by the service.
- Existing E0 local services, port conventions, and environment-variable
  configuration are reused; integration tests require the local Postgres
  service while unit tests do not require external services.
- The default generation range is 180 days; callers may choose other positive
  ranges or smaller volume profiles for fast tests.
