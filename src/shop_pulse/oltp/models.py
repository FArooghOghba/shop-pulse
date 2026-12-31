"""SQLAlchemy ORM models for the E1 OLTP source."""

from datetime import datetime
from decimal import Decimal
from typing import ClassVar

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Numeric,
    String,
    Table,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Declarative base for all ShopPulse OLTP tables."""


class Product(Base):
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

    price_changes: Mapped[list["PriceChange"]] = relationship(back_populates="product")


class PriceChange(Base):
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

    product: Mapped[Product] = relationship(back_populates="price_changes")
