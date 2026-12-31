"""SQLAlchemy ORM models for the E1 OLTP source."""

from datetime import datetime
from decimal import Decimal
from typing import ClassVar

from sqlalchemy import (
    CHAR,
    BigInteger,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Table,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Declarative base for all ShopPulse OLTP tables."""


class RecordedEntity(Base):
    """Abstract base for immutable source tables with recording metadata."""

    __abstract__ = True

    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="Source-assigned recording timestamp in UTC",
    )
    recorded_seq: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        nullable=False,
        comment="Source-assigned per-table recording sequence",
    )


class Product(RecordedEntity):
    """Immutable product catalog entry."""

    __tablename__ = "products"
    __table__: ClassVar[Table]
    __table_args__ = (Index("ix_products_feed", "recorded_at", "recorded_seq"),)

    sku: Mapped[str] = mapped_column(
        String(64), primary_key=True, nullable=False, comment="Canonical uppercase product SKU"
    )
    name: Mapped[str] = mapped_column(
        String(200), nullable=False, comment="Immutable product display name"
    )
    category: Mapped[str] = mapped_column(
        String(100), nullable=False, comment="Immutable product category"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, comment="Business creation timestamp in UTC"
    )

    price_changes: Mapped[list["PriceChange"]] = relationship(back_populates="product")
    order_lines: Mapped[list["OrderLine"]] = relationship(back_populates="product")


class PriceChange(RecordedEntity):
    """Immutable product price history entry."""

    __tablename__ = "price_changes"
    __table__: ClassVar[Table]
    __table_args__ = (
        Index(
            "ix_price_changes_product_effective",
            "product_sku",
            "effective_at",
            "recorded_seq",
        ),
        Index("ix_price_changes_feed", "recorded_at", "recorded_seq"),
    )

    change_id: Mapped[str] = mapped_column(
        String(128),
        primary_key=True,
        nullable=False,
        comment="Globally unique price change identifier",
    )
    product_sku: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("products.sku"),
        nullable=False,
        comment="Product SKU this price applies to",
    )
    price: Mapped[Decimal] = mapped_column(
        Numeric(precision=14, scale=2),
        nullable=False,
        comment="Effective product price in shop currency",
    )
    effective_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="Business timestamp when the price takes effect",
    )
    reason: Mapped[str | None] = mapped_column(
        String(500), nullable=True, comment="Optional reason for the price change"
    )

    product: Mapped[Product] = relationship(back_populates="price_changes")


class Order(RecordedEntity):
    """Immutable customer order header."""

    __tablename__ = "orders"
    __table__: ClassVar[Table]
    __table_args__ = (Index("ix_orders_feed", "recorded_at", "recorded_seq"),)

    order_id: Mapped[str] = mapped_column(
        String(128),
        primary_key=True,
        nullable=False,
        comment="Globally unique client-supplied order identifier",
    )
    customer_reference: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="Synthetic non-PII customer reference",
    )
    ordered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="Business order timestamp in UTC",
    )
    currency: Mapped[str] = mapped_column(
        CHAR(3),
        nullable=False,
        comment="ISO 4217 uppercase order currency code",
    )
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=14, scale=2),
        nullable=False,
        comment="Order total amount in shop currency",
    )

    lines: Mapped[list["OrderLine"]] = relationship(back_populates="order")


class OrderLine(Base):
    """Immutable product line belonging to an order."""

    __tablename__ = "order_lines"
    __table__: ClassVar[Table]

    order_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("orders.order_id"),
        primary_key=True,
        nullable=False,
        comment="Parent order identifier",
    )
    line_number: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        nullable=False,
        comment="Positive line number within the order",
    )
    product_sku: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("products.sku"),
        nullable=False,
        comment="Product SKU referenced by this line",
    )
    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Ordered quantity of the product",
    )
    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(precision=14, scale=2),
        nullable=False,
        comment="Unit price snapshot at order time in shop currency",
    )
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=14, scale=2),
        nullable=False,
        comment="Line discount amount in shop currency",
    )

    order: Mapped[Order] = relationship(back_populates="lines")
    product: Mapped[Product] = relationship(back_populates="order_lines")
    refunds: Mapped[list["Refund"]] = relationship(back_populates="order_line")


class Refund(RecordedEntity):
    """Immutable refund issued against an order line."""

    __tablename__ = "refunds"
    __table__: ClassVar[Table]
    __table_args__ = (
        ForeignKeyConstraint(
            ["order_id", "line_number"],
            ["order_lines.order_id", "order_lines.line_number"],
        ),
        Index("ix_refunds_order_line", "order_id", "line_number"),
        Index("ix_refunds_feed", "recorded_at", "recorded_seq"),
    )

    refund_id: Mapped[str] = mapped_column(
        String(128),
        primary_key=True,
        nullable=False,
        comment="Globally unique client-supplied refund identifier",
    )
    order_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="Order identifier targeted by this refund",
    )
    line_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Order line number targeted by this refund",
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=14, scale=2),
        nullable=False,
        comment="Refunded amount in shop currency",
    )
    refunded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="Business timestamp when the refund occurred in UTC",
    )
    reason: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
        comment="Optional reason for the refund",
    )

    order_line: Mapped[OrderLine] = relationship(back_populates="refunds")
