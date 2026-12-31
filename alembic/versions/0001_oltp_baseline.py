"""Create the E1 OLTP source baseline schema.

Revision ID: 0001_oltp_baseline
Revises:
Create Date: 2026-12-31

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_oltp_baseline"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create all five E1 OLTP tables, constraints, and indexes."""
    op.create_table(
        "products",
        sa.Column(
            "sku",
            sa.String(length=64),
            nullable=False,
            comment="Canonical uppercase product SKU",
        ),
        sa.Column(
            "name",
            sa.String(length=200),
            nullable=False,
            comment="Immutable product display name",
        ),
        sa.Column(
            "category",
            sa.String(length=100),
            nullable=False,
            comment="Immutable product category",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="Business creation timestamp in UTC",
        ),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="Source-assigned recording timestamp in UTC",
        ),
        sa.Column(
            "recorded_seq",
            sa.BigInteger(),
            sa.Identity(always=True),
            nullable=False,
            comment="Source-assigned per-table recording sequence",
        ),
        sa.PrimaryKeyConstraint("sku"),
    )
    op.create_index(
        "ix_products_feed",
        "products",
        ["recorded_at", "recorded_seq"],
        unique=False,
    )

    op.create_table(
        "price_changes",
        sa.Column(
            "change_id",
            sa.String(length=128),
            nullable=False,
            comment="Globally unique price change identifier",
        ),
        sa.Column(
            "product_sku",
            sa.String(length=64),
            nullable=False,
            comment="Product SKU this price applies to",
        ),
        sa.Column(
            "price",
            sa.Numeric(precision=14, scale=2),
            nullable=False,
            comment="Effective product price in shop currency",
        ),
        sa.Column(
            "effective_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="Business timestamp when the price takes effect",
        ),
        sa.Column(
            "reason",
            sa.String(length=500),
            nullable=True,
            comment="Optional reason for the price change",
        ),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="Source-assigned recording timestamp in UTC",
        ),
        sa.Column(
            "recorded_seq",
            sa.BigInteger(),
            sa.Identity(always=True),
            nullable=False,
            comment="Source-assigned per-table recording sequence",
        ),
        sa.ForeignKeyConstraint(["product_sku"], ["products.sku"]),
        sa.PrimaryKeyConstraint("change_id"),
    )
    op.create_index(
        "ix_price_changes_product_effective",
        "price_changes",
        ["product_sku", "effective_at", "recorded_seq"],
        unique=False,
    )
    op.create_index(
        "ix_price_changes_feed",
        "price_changes",
        ["recorded_at", "recorded_seq"],
        unique=False,
    )

    op.create_table(
        "orders",
        sa.Column(
            "order_id",
            sa.String(length=128),
            nullable=False,
            comment="Globally unique client-supplied order identifier",
        ),
        sa.Column(
            "customer_reference",
            sa.String(length=128),
            nullable=False,
            comment="Synthetic non-PII customer reference",
        ),
        sa.Column(
            "ordered_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="Business order timestamp in UTC",
        ),
        sa.Column(
            "currency",
            sa.CHAR(length=3),
            nullable=False,
            comment="ISO 4217 uppercase order currency code",
        ),
        sa.Column(
            "total_amount",
            sa.Numeric(precision=14, scale=2),
            nullable=False,
            comment="Order total amount in shop currency",
        ),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="Source-assigned recording timestamp in UTC",
        ),
        sa.Column(
            "recorded_seq",
            sa.BigInteger(),
            sa.Identity(always=True),
            nullable=False,
            comment="Source-assigned per-table recording sequence",
        ),
        sa.PrimaryKeyConstraint("order_id"),
    )
    op.create_index(
        "ix_orders_feed",
        "orders",
        ["recorded_at", "recorded_seq"],
        unique=False,
    )

    op.create_table(
        "order_lines",
        sa.Column(
            "order_id",
            sa.String(length=128),
            nullable=False,
            comment="Parent order identifier",
        ),
        sa.Column(
            "line_number",
            sa.Integer(),
            nullable=False,
            comment="Positive line number within the order",
        ),
        sa.Column(
            "product_sku",
            sa.String(length=64),
            nullable=False,
            comment="Product SKU referenced by this line",
        ),
        sa.Column(
            "quantity",
            sa.Integer(),
            nullable=False,
            comment="Ordered quantity of the product",
        ),
        sa.Column(
            "unit_price",
            sa.Numeric(precision=14, scale=2),
            nullable=False,
            comment="Unit price snapshot at order time in shop currency",
        ),
        sa.Column(
            "discount_amount",
            sa.Numeric(precision=14, scale=2),
            nullable=False,
            comment="Line discount amount in shop currency",
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.order_id"]),
        sa.ForeignKeyConstraint(["product_sku"], ["products.sku"]),
        sa.PrimaryKeyConstraint("order_id", "line_number"),
    )

    op.create_table(
        "refunds",
        sa.Column(
            "refund_id",
            sa.String(length=128),
            nullable=False,
            comment="Globally unique client-supplied refund identifier",
        ),
        sa.Column(
            "order_id",
            sa.String(length=128),
            nullable=False,
            comment="Order identifier targeted by this refund",
        ),
        sa.Column(
            "line_number",
            sa.Integer(),
            nullable=False,
            comment="Order line number targeted by this refund",
        ),
        sa.Column(
            "amount",
            sa.Numeric(precision=14, scale=2),
            nullable=False,
            comment="Refunded amount in shop currency",
        ),
        sa.Column(
            "refunded_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="Business timestamp when the refund occurred in UTC",
        ),
        sa.Column(
            "reason",
            sa.String(length=500),
            nullable=True,
            comment="Optional reason for the refund",
        ),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="Source-assigned recording timestamp in UTC",
        ),
        sa.Column(
            "recorded_seq",
            sa.BigInteger(),
            sa.Identity(always=True),
            nullable=False,
            comment="Source-assigned per-table recording sequence",
        ),
        sa.ForeignKeyConstraint(
            ["order_id", "line_number"],
            ["order_lines.order_id", "order_lines.line_number"],
        ),
        sa.PrimaryKeyConstraint("refund_id"),
    )
    op.create_index(
        "ix_refunds_order_line",
        "refunds",
        ["order_id", "line_number"],
        unique=False,
    )
    op.create_index(
        "ix_refunds_feed",
        "refunds",
        ["recorded_at", "recorded_seq"],
        unique=False,
    )


def downgrade() -> None:
    """Drop all E1 OLTP tables and their indexes."""
    op.drop_table("refunds")
    op.drop_table("order_lines")
    op.drop_table("orders")
    op.drop_table("price_changes")
    op.drop_table("products")
