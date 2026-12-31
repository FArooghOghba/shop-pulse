"""Integration tests for the reproducible Alembic baseline migration."""

from collections.abc import Callable, Mapping
from typing import Any, Literal

import pytest
from sqlalchemy import (
    CHAR,
    BigInteger,
    DateTime,
    Engine,
    Integer,
    Numeric,
    String,
    inspect,
    text,
)

pytestmark = pytest.mark.integration

type AlembicOperation = Literal["upgrade", "downgrade"]
type ColumnSignature = tuple[tuple[Any, ...], bool]
type ForeignKeyDefinition = tuple[tuple[str, ...], str, tuple[str, ...]]
type IndexDefinition = tuple[str, tuple[str, ...]]

_EXPECTED_COLUMNS: dict[str, dict[str, ColumnSignature]] = {
    "products": {
        "sku": (("string", 64), False),
        "name": (("string", 200), False),
        "category": (("string", 100), False),
        "created_at": (("datetime", True), False),
        "recorded_at": (("datetime", True), False),
        "recorded_seq": (("biginteger",), False),
    },
    "price_changes": {
        "change_id": (("string", 128), False),
        "product_sku": (("string", 64), False),
        "price": (("numeric", 14, 2), False),
        "effective_at": (("datetime", True), False),
        "reason": (("string", 500), True),
        "recorded_at": (("datetime", True), False),
        "recorded_seq": (("biginteger",), False),
    },
    "orders": {
        "order_id": (("string", 128), False),
        "customer_reference": (("string", 128), False),
        "ordered_at": (("datetime", True), False),
        "currency": (("char", 3), False),
        "total_amount": (("numeric", 14, 2), False),
        "recorded_at": (("datetime", True), False),
        "recorded_seq": (("biginteger",), False),
    },
    "order_lines": {
        "order_id": (("string", 128), False),
        "line_number": (("integer",), False),
        "product_sku": (("string", 64), False),
        "quantity": (("integer",), False),
        "unit_price": (("numeric", 14, 2), False),
        "discount_amount": (("numeric", 14, 2), False),
    },
    "refunds": {
        "refund_id": (("string", 128), False),
        "order_id": (("string", 128), False),
        "line_number": (("integer",), False),
        "amount": (("numeric", 14, 2), False),
        "refunded_at": (("datetime", True), False),
        "reason": (("string", 500), True),
        "recorded_at": (("datetime", True), False),
        "recorded_seq": (("biginteger",), False),
    },
}

_EXPECTED_PRIMARY_KEYS: dict[str, list[str]] = {
    "products": ["sku"],
    "price_changes": ["change_id"],
    "orders": ["order_id"],
    "order_lines": ["order_id", "line_number"],
    "refunds": ["refund_id"],
}

_EXPECTED_FOREIGN_KEYS: dict[str, set[ForeignKeyDefinition]] = {
    "products": set(),
    "price_changes": {(("product_sku",), "products", ("sku",))},
    "orders": set(),
    "order_lines": {
        (("order_id",), "orders", ("order_id",)),
        (("product_sku",), "products", ("sku",)),
    },
    "refunds": {
        (("order_id", "line_number"), "order_lines", ("order_id", "line_number")),
    },
}

_EXPECTED_INDEXES: dict[str, set[IndexDefinition]] = {
    "products": {("ix_products_feed", ("recorded_at", "recorded_seq"))},
    "price_changes": {
        (
            "ix_price_changes_product_effective",
            ("product_sku", "effective_at", "recorded_seq"),
        ),
        ("ix_price_changes_feed", ("recorded_at", "recorded_seq")),
    },
    "orders": {("ix_orders_feed", ("recorded_at", "recorded_seq"))},
    "order_lines": set(),
    "refunds": {
        ("ix_refunds_order_line", ("order_id", "line_number")),
        ("ix_refunds_feed", ("recorded_at", "recorded_seq")),
    },
}

_EXPECTED_IDENTITY_COLUMNS: dict[tuple[str, str], str] = {
    ("products", "recorded_seq"): "ALWAYS",
    ("price_changes", "recorded_seq"): "ALWAYS",
    ("orders", "recorded_seq"): "ALWAYS",
    ("refunds", "recorded_seq"): "ALWAYS",
}


def _column_type_signature(column: Mapping[str, Any]) -> tuple[Any, ...]:
    """Return a comparison-friendly signature for a reflected column type."""
    column_type = column["type"]
    if isinstance(column_type, CHAR):
        return ("char", column_type.length)
    if isinstance(column_type, String):
        return ("string", column_type.length)
    if isinstance(column_type, Numeric):
        return ("numeric", column_type.precision, column_type.scale)
    if isinstance(column_type, DateTime):
        return ("datetime", bool(column_type.timezone))
    if isinstance(column_type, BigInteger):
        return ("biginteger",)
    if isinstance(column_type, Integer):
        return ("integer",)
    return (type(column_type).__name__,)


def _actual_columns(engine: Engine, table: str) -> dict[str, ColumnSignature]:
    """Return reflected column names and signatures for a table."""
    inspector = inspect(engine)
    return {
        str(column["name"]): (
            _column_type_signature(column),
            bool(column["nullable"]),
        )
        for column in inspector.get_columns(table)
    }


def _actual_primary_key(engine: Engine, table: str) -> list[str]:
    """Return reflected primary-key columns in key order."""
    inspector = inspect(engine)
    constraint = inspector.get_pk_constraint(table)
    return [str(column) for column in constraint["constrained_columns"]]


def _actual_foreign_keys(engine: Engine, table: str) -> set[ForeignKeyDefinition]:
    """Return reflected foreign keys as constrained/referred column tuples."""
    inspector = inspect(engine)
    return {
        (
            tuple(str(column) for column in foreign_key["constrained_columns"]),
            str(foreign_key["referred_table"]),
            tuple(str(column) for column in foreign_key["referred_columns"]),
        )
        for foreign_key in inspector.get_foreign_keys(table)
    }


def _actual_indexes(engine: Engine, table: str) -> set[IndexDefinition]:
    """Return reflected index names and ordered columns."""
    inspector = inspect(engine)
    return {
        (
            str(index["name"]),
            tuple(str(column) for column in index["column_names"]),
        )
        for index in inspector.get_indexes(table)
    }


def _check_constraint_names(engine: Engine, table: str) -> list[str]:
    """Return reflected CHECK constraint names for a table."""
    inspector = inspect(engine)
    return [str(constraint["name"]) for constraint in inspector.get_check_constraints(table)]


def _identity_columns(engine: Engine) -> dict[tuple[str, str], str]:
    """Return identity columns and their generation mode."""
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                """
                SELECT table_name, column_name, identity_generation
                FROM information_schema.columns
                WHERE table_schema = current_schema() AND is_identity = 'YES'
                """
            )
        ).all()
    return {(str(row[0]), str(row[1])): str(row[2]) for row in rows}


def _alembic_versions(engine: Engine) -> list[str]:
    """Return revision identifiers currently stored by Alembic."""
    with engine.connect() as connection:
        return [
            str(version)
            for version in connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalars()
        ]


def _schema_snapshot(engine: Engine) -> dict[str, Any]:
    """Capture all application schema details relevant to migration checks."""
    inspector = inspect(engine)
    tables = sorted(set(inspector.get_table_names()) - {"alembic_version"})
    table_snapshots: dict[str, Any] = {}
    for table in tables:
        table_snapshots[table] = {
            "columns": sorted(
                (str(column["name"]), _column_type_signature(column), bool(column["nullable"]))
                for column in inspector.get_columns(table)
            ),
            "primary_key": _actual_primary_key(engine, table),
            "foreign_keys": sorted(
                (
                    tuple(str(column) for column in fk["constrained_columns"]),
                    str(fk["referred_table"]),
                    tuple(str(column) for column in fk["referred_columns"]),
                )
                for fk in inspector.get_foreign_keys(table)
            ),
            "indexes": sorted(
                (
                    str(index["name"]),
                    tuple(str(column) for column in index["column_names"]),
                )
                for index in inspector.get_indexes(table)
            ),
            "check_constraints": sorted(
                (str(check["name"]), str(check["sqltext"]))
                for check in inspector.get_check_constraints(table)
            ),
        }
    return {
        "tables": table_snapshots,
        "identity_columns": _identity_columns(engine),
    }


def test_upgrade_head_creates_complete_schema(db_engine: Engine) -> None:
    """Upgrading a fresh test database creates all tables, keys, and indexes."""
    # Given
    expected_tables = set(_EXPECTED_COLUMNS) | {"alembic_version"}

    # When
    inspector = inspect(db_engine)

    # Then
    assert set(inspector.get_table_names()) == expected_tables
    assert len(_alembic_versions(db_engine)) == 1
    assert _identity_columns(db_engine) == _EXPECTED_IDENTITY_COLUMNS

    for table, expected_columns in _EXPECTED_COLUMNS.items():
        assert _actual_columns(db_engine, table) == expected_columns
        assert _actual_primary_key(db_engine, table) == _EXPECTED_PRIMARY_KEYS[table]
        assert _actual_foreign_keys(db_engine, table) == _EXPECTED_FOREIGN_KEYS[table]
        assert _actual_indexes(db_engine, table) == _EXPECTED_INDEXES[table]
        assert _check_constraint_names(db_engine, table) == []


def test_upgrade_head_is_noop_when_schema_is_current(
    db_engine: Engine,
    alembic_runner: Callable[[AlembicOperation, str], None],
) -> None:
    """Re-running ``upgrade head`` leaves the schema and revision unchanged."""
    # Given
    before_schema = _schema_snapshot(db_engine)
    before_versions = _alembic_versions(db_engine)

    # When
    alembic_runner("upgrade", "head")

    # Then
    assert _schema_snapshot(db_engine) == before_schema
    assert _alembic_versions(db_engine) == before_versions


def test_downgrade_base_and_upgrade_head_restores_working_schema(
    db_engine: Engine,
    alembic_runner: Callable[[AlembicOperation, str], None],
) -> None:
    """A full downgrade/upgrade cycle returns to the same working head schema."""
    # Given
    expected_schema = _schema_snapshot(db_engine)
    expected_versions = _alembic_versions(db_engine)

    try:
        # When
        alembic_runner("downgrade", "base")

        # Then
        remaining_tables = set(inspect(db_engine).get_table_names()) - {"alembic_version"}
        assert remaining_tables == set()
        assert _alembic_versions(db_engine) == []

        # When
        alembic_runner("upgrade", "head")

        # Then
        assert _schema_snapshot(db_engine) == expected_schema
        assert _alembic_versions(db_engine) == expected_versions
    finally:
        # Leave the shared session database at head for any subsequent tests.
        alembic_runner("upgrade", "head")
