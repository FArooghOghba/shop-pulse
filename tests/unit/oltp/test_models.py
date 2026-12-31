"""Metadata unit tests for E1 OLTP SQLAlchemy models."""

from sqlalchemy import BigInteger, DateTime, Identity, Numeric, String, Table

from shop_pulse.oltp.models import Base, PriceChange, Product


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
