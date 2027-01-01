"""Reusable Pydantic contract primitives for money, timestamps, and text fields."""

import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
)

_MONEY_PATTERN = re.compile(r"^-?\d{1,12}\.\d{2}$")
_REASON_MAX_LENGTH = 500


def _parse_money(value: object) -> Decimal:
    """Parse a strict canonical two-decimal JSON money string."""
    if not isinstance(value, str):
        raise ValueError("must be a string with exactly two decimal places")
    if _MONEY_PATTERN.fullmatch(value) is None:
        raise ValueError("must be a canonical two-decimal string with at most 14 digits")
    return Decimal(value)


def _serialize_money(value: Decimal) -> str:
    """Serialize money as a canonical two-decimal string."""
    return format(value, ".2f")


def _to_utc(value: datetime) -> datetime:
    """Normalize a timezone-aware timestamp to UTC."""
    return value.astimezone(UTC)


def _serialize_timestamp(value: datetime) -> str:
    """Serialize a timestamp as normalized UTC ISO-8601 with a ``Z`` suffix."""
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _validate_reason(value: object) -> str | None:
    """Trim optional text, map blank values to null, and enforce 500 characters."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("reason must be a string or null")
    normalized = value.strip()
    if not normalized:
        return None
    if len(normalized) > _REASON_MAX_LENGTH:
        raise ValueError(f"reason must be at most {_REASON_MAX_LENGTH} characters")
    return normalized


class ContractModel(BaseModel):
    """Base model for strict request and response contracts."""

    model_config = ConfigDict(extra="forbid")


Money = Annotated[
    Decimal,
    BeforeValidator(_parse_money),
    PlainSerializer(_serialize_money, return_type=str, when_used="json"),
]
"""Format-only money type for reads; accepts finite anomaly values."""

PositiveMoney = Annotated[Money, Field(gt=0)]
"""Write money type requiring a strictly positive amount."""

UtcTimestamp = Annotated[
    AwareDatetime,
    AfterValidator(_to_utc),
    PlainSerializer(_serialize_timestamp, return_type=str, when_used="json"),
]
"""Timezone-aware timestamp normalized to UTC and serialized with ``Z``."""

Identifier = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=128),
]
Sku = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=64),
]
Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
]
Category = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
]
Reason = Annotated[str | None, BeforeValidator(_validate_reason)]

__all__ = [
    "Category",
    "ContractModel",
    "Identifier",
    "Money",
    "Name",
    "PositiveMoney",
    "Reason",
    "Sku",
    "UtcTimestamp",
]
