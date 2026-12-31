"""Metadata unit tests for E1 OLTP SQLAlchemy models."""

from sqlalchemy import (
    CHAR,
    BigInteger,
    DateTime,
    Identity,
    Integer,
    Numeric,
    String,
    Table,
)

from shop_pulse.oltp.models import (
    Base,
    Order,
    OrderLine,
    PriceChange,
    Product,
    Refund,
)


def _index_column_sets(table: Table) -> set[tuple[str, ...]]:
    """Return index definitions as ordered column-name tuples."""
    return {tuple(column.name for column in index.columns) for index in table.indexes}


def test_product_table_metadata() -> None:
    """The products table has the canonical Product columns and structural rules."""
    # Given
    table = Product.__table__

    # Then
    assert table.name == "products"
    assert set(table.columns.keys()) == {
        "sku",
        "name",
        "category",
        "created_at",
        "recorded_at",
        "recorded_seq",
    }
    assert list(table.primary_key.columns.keys()) == ["sku"]

    sku = table.c.sku
    assert sku.nullable is False
    assert isinstance(sku.type, String)
    assert sku.type.length == 64

    name = table.c.name
    assert name.nullable is False
    assert isinstance(name.type, String)
    assert name.type.length == 200

    category = table.c.category
    assert category.nullable is False
    assert isinstance(category.type, String)
    assert category.type.length == 100

    created_at = table.c.created_at
    assert created_at.nullable is False
    assert isinstance(created_at.type, DateTime)
    assert created_at.type.timezone is True

    recorded_at = table.c.recorded_at
    assert recorded_at.nullable is False
    assert isinstance(recorded_at.type, DateTime)
    assert recorded_at.type.timezone is True

    recorded_seq = table.c.recorded_seq
    assert recorded_seq.nullable is False
    assert isinstance(recorded_seq.type, BigInteger)
    assert isinstance(recorded_seq.identity, Identity)
    assert recorded_seq.identity.always is True


def test_price_change_table_metadata() -> None:
    """The price_changes table has canonical price history columns and keys."""
    # Given
    table = PriceChange.__table__

    # Then
    assert table.name == "price_changes"
    assert set(table.columns.keys()) == {
        "change_id",
        "product_sku",
        "price",
        "effective_at",
        "reason",
        "recorded_at",
        "recorded_seq",
    }
    assert list(table.primary_key.columns.keys()) == ["change_id"]

    change_id = table.c.change_id
    assert change_id.nullable is False
    assert isinstance(change_id.type, String)
    assert change_id.type.length == 128

    product_sku = table.c.product_sku
    assert product_sku.nullable is False
    assert isinstance(product_sku.type, String)
    assert product_sku.type.length == 64
    assert {fk.target_fullname for fk in product_sku.foreign_keys} == {"products.sku"}

    price = table.c.price
    assert price.nullable is False
    assert isinstance(price.type, Numeric)
    assert price.type.precision == 14
    assert price.type.scale == 2

    effective_at = table.c.effective_at
    assert effective_at.nullable is False
    assert isinstance(effective_at.type, DateTime)
    assert effective_at.type.timezone is True

    reason = table.c.reason
    assert reason.nullable is True
    assert isinstance(reason.type, String)
    assert reason.type.length == 500

    recorded_at = table.c.recorded_at
    assert recorded_at.nullable is False
    assert isinstance(recorded_at.type, DateTime)
    assert recorded_at.type.timezone is True

    recorded_seq = table.c.recorded_seq
    assert recorded_seq.nullable is False
    assert isinstance(recorded_seq.type, BigInteger)
    assert isinstance(recorded_seq.identity, Identity)
    assert recorded_seq.identity.always is True


def test_product_and_price_change_metadata_and_indexes() -> None:
    """Both model tables are registered with feed and history indexes."""
    # Given
    product_indexes = _index_column_sets(Product.__table__)
    price_change_indexes = _index_column_sets(PriceChange.__table__)

    # Then
    assert {"products", "price_changes"} <= set(Base.metadata.tables)
    assert ("recorded_at", "recorded_seq") in product_indexes
    assert ("product_sku", "effective_at", "recorded_seq") in price_change_indexes
    assert ("recorded_at", "recorded_seq") in price_change_indexes


def test_order_table_metadata() -> None:
    """The orders table has the canonical Order columns and primary key."""
    # Given
    table = Order.__table__

    # Then
    assert table.name == "orders"
    assert set(table.columns.keys()) == {
        "order_id",
        "customer_reference",
        "ordered_at",
        "currency",
        "total_amount",
        "recorded_at",
        "recorded_seq",
    }
    assert list(table.primary_key.columns.keys()) == ["order_id"]

    order_id = table.c.order_id
    assert order_id.nullable is False
    assert isinstance(order_id.type, String)
    assert order_id.type.length == 128

    customer_reference = table.c.customer_reference
    assert customer_reference.nullable is False
    assert isinstance(customer_reference.type, String)
    assert customer_reference.type.length == 128

    ordered_at = table.c.ordered_at
    assert ordered_at.nullable is False
    assert isinstance(ordered_at.type, DateTime)
    assert ordered_at.type.timezone is True

    currency = table.c.currency
    assert currency.nullable is False
    assert isinstance(currency.type, CHAR)
    assert currency.type.length == 3

    total_amount = table.c.total_amount
    assert total_amount.nullable is False
    assert isinstance(total_amount.type, Numeric)
    assert total_amount.type.precision == 14
    assert total_amount.type.scale == 2

    recorded_at = table.c.recorded_at
    assert recorded_at.nullable is False
    assert isinstance(recorded_at.type, DateTime)
    assert recorded_at.type.timezone is True

    recorded_seq = table.c.recorded_seq
    assert recorded_seq.nullable is False
    assert isinstance(recorded_seq.type, BigInteger)
    assert isinstance(recorded_seq.identity, Identity)
    assert recorded_seq.identity.always is True


def test_order_line_table_metadata() -> None:
    """The order_lines table has canonical columns, composite PK, and FKs."""
    # Given
    table = OrderLine.__table__

    # Then
    assert table.name == "order_lines"
    assert set(table.columns.keys()) == {
        "order_id",
        "line_number",
        "product_sku",
        "quantity",
        "unit_price",
        "discount_amount",
    }
    assert list(table.primary_key.columns.keys()) == ["order_id", "line_number"]

    order_id = table.c.order_id
    assert order_id.nullable is False
    assert isinstance(order_id.type, String)
    assert order_id.type.length == 128
    assert {fk.target_fullname for fk in order_id.foreign_keys} == {"orders.order_id"}

    line_number = table.c.line_number
    assert line_number.nullable is False
    assert isinstance(line_number.type, Integer)
    assert not isinstance(line_number.type, BigInteger)

    product_sku = table.c.product_sku
    assert product_sku.nullable is False
    assert isinstance(product_sku.type, String)
    assert product_sku.type.length == 64
    assert {fk.target_fullname for fk in product_sku.foreign_keys} == {"products.sku"}

    quantity = table.c.quantity
    assert quantity.nullable is False
    assert isinstance(quantity.type, Integer)
    assert not isinstance(quantity.type, BigInteger)

    unit_price = table.c.unit_price
    assert unit_price.nullable is False
    assert isinstance(unit_price.type, Numeric)
    assert unit_price.type.precision == 14
    assert unit_price.type.scale == 2

    discount_amount = table.c.discount_amount
    assert discount_amount.nullable is False
    assert isinstance(discount_amount.type, Numeric)
    assert discount_amount.type.precision == 14
    assert discount_amount.type.scale == 2


def test_order_and_order_line_metadata_and_feed_index() -> None:
    """Order tables are registered and orders expose the feed index."""
    # Given
    order_indexes = _index_column_sets(Order.__table__)

    # Then
    assert {"orders", "order_lines"} <= set(Base.metadata.tables)
    assert ("recorded_at", "recorded_seq") in order_indexes


def test_refund_table_metadata() -> None:
    """The refunds table has canonical columns, primary key, and composite FK."""
    # Given
    table = Refund.__table__

    # Then
    assert table.name == "refunds"
    assert set(table.columns.keys()) == {
        "refund_id",
        "order_id",
        "line_number",
        "amount",
        "refunded_at",
        "reason",
        "recorded_at",
        "recorded_seq",
    }
    assert list(table.primary_key.columns.keys()) == ["refund_id"]

    refund_id = table.c.refund_id
    assert refund_id.nullable is False
    assert isinstance(refund_id.type, String)
    assert refund_id.type.length == 128

    order_id = table.c.order_id
    assert order_id.nullable is False
    assert isinstance(order_id.type, String)
    assert order_id.type.length == 128

    line_number = table.c.line_number
    assert line_number.nullable is False
    assert isinstance(line_number.type, Integer)
    assert not isinstance(line_number.type, BigInteger)

    assert len(table.foreign_key_constraints) == 1
    foreign_key = next(iter(table.foreign_key_constraints))
    assert {(element.parent.name, element.target_fullname) for element in foreign_key.elements} == {
        ("order_id", "order_lines.order_id"),
        ("line_number", "order_lines.line_number"),
    }

    amount = table.c.amount
    assert amount.nullable is False
    assert isinstance(amount.type, Numeric)
    assert amount.type.precision == 14
    assert amount.type.scale == 2

    refunded_at = table.c.refunded_at
    assert refunded_at.nullable is False
    assert isinstance(refunded_at.type, DateTime)
    assert refunded_at.type.timezone is True

    reason = table.c.reason
    assert reason.nullable is True
    assert isinstance(reason.type, String)
    assert reason.type.length == 500

    recorded_at = table.c.recorded_at
    assert recorded_at.nullable is False
    assert isinstance(recorded_at.type, DateTime)
    assert recorded_at.type.timezone is True

    recorded_seq = table.c.recorded_seq
    assert recorded_seq.nullable is False
    assert isinstance(recorded_seq.type, BigInteger)
    assert isinstance(recorded_seq.identity, Identity)
    assert recorded_seq.identity.always is True


def test_refund_metadata_and_indexes() -> None:
    """Refund table is registered with lookup and feed indexes."""
    # Given
    refund_indexes = _index_column_sets(Refund.__table__)

    # Then
    assert "refunds" in Base.metadata.tables
    assert ("order_id", "line_number") in refund_indexes
    assert ("recorded_at", "recorded_seq") in refund_indexes
