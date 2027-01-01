"""Unit tests for shared Pydantic contract primitives."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from shop_pulse.contracts.common import (
    Category,
    ContractModel,
    Identifier,
    Money,
    Name,
    PositiveMoney,
    Reason,
    Sku,
    UtcTimestamp,
)


class MoneyModel(ContractModel):
    """Contract model exposing a general format-only money field."""

    amount: Money


class PositiveMoneyModel(ContractModel):
    """Contract model exposing a positive write money field."""

    amount: PositiveMoney


class TimestampModel(ContractModel):
    """Contract model exposing a UTC-normalized timestamp field."""

    at: UtcTimestamp


class IdentifierModel(ContractModel):
    """Contract model exposing a general identifier field."""

    identifier: Identifier


class ProductTextModel(ContractModel):
    """Contract model exposing product and reason text fields."""

    sku: Sku
    name: Name
    category: Category
    reason: Reason = None


def _assert_field_error(
    model_type: type[ContractModel],
    field: str,
    value: Any,
) -> ValidationError:
    """Validate a single field and return the expected field-level error."""
    # When
    with pytest.raises(ValidationError) as exc_info:
        model_type(**{field: value})

    # Then
    assert any(error["loc"] == (field,) for error in exc_info.value.errors())
    return exc_info.value


@pytest.mark.parametrize(
    ("raw", "expected_value", "expected_json"),
    [
        ("19.99", Decimal("19.99"), "19.99"),
        ("0.00", Decimal("0.00"), "0.00"),
        ("100.50", Decimal("100.50"), "100.50"),
        ("123456789012.34", Decimal("123456789012.34"), "123456789012.34"),
        ("-5.25", Decimal("-5.25"), "-5.25"),
    ],
)
def test_money_accepts_two_decimal_strings_and_serializes_canonically(
    raw: str, expected_value: Decimal, expected_json: str
) -> None:
    """General money accepts canonical strings and emits canonical JSON strings."""
    # Given
    model = MoneyModel(amount=raw)

    # When
    dumped = model.model_dump(mode="json")

    # Then
    assert model.amount == expected_value
    assert dumped == {"amount": expected_json}
    assert f'{{"amount":"{expected_json}"}}' == model.model_dump_json()


@pytest.mark.parametrize(
    "raw",
    [
        19.99,
        19,
        float("nan"),
        float("inf"),
        "19.9",
        "19.999",
        "1234567890123.45",
        "NaN",
        "Infinity",
        "1e2",
        "",
    ],
)
def test_money_rejects_numbers_non_finite_and_over_precision_values(raw: object) -> None:
    """Money rejects JSON numbers, non-finite values, and invalid precision."""
    _assert_field_error(model_type=MoneyModel, field="amount", value=raw)


@pytest.mark.parametrize("raw", ["0.01", "19.99", "123456789012.34"])
def test_positive_money_accepts_positive_canonical_strings(raw: str) -> None:
    """Positive write money accepts strictly positive canonical strings."""
    # When
    model = PositiveMoneyModel(amount=raw)

    # Then
    assert model.amount == Decimal(raw)
    assert model.model_dump(mode="json") == {"amount": raw}


@pytest.mark.parametrize("raw", ["0.00", "-0.01", "-5.00"])
def test_positive_money_rejects_zero_and_negative_values(raw: str) -> None:
    """Positive write money rejects zero and negative amounts."""
    _assert_field_error(model_type=PositiveMoneyModel, field="amount", value=raw)


@pytest.mark.parametrize(
    "raw",
    [19.99, 0, "1.5", "1.234", "1234567890123.00", "NaN", ""],
)
def test_positive_money_rejects_malformed_values(raw: object) -> None:
    """Positive write money enforces the same format rules as general money."""
    _assert_field_error(model_type=PositiveMoneyModel, field="amount", value=raw)


@pytest.mark.parametrize(
    ("raw", "expected_value", "expected_json"),
    [
        (
            "2026-12-30T12:00:00Z",
            datetime(year=2026, month=12, day=30, hour=12, minute=0, tzinfo=UTC),
            "2026-12-30T12:00:00Z",
        ),
        (
            "2026-12-30T15:30:00+03:30",
            datetime(year=2026, month=12, day=30, hour=12, minute=0, tzinfo=UTC),
            "2026-12-30T12:00:00Z",
        ),
        (
            "2026-12-30T07:00:00-05:00",
            datetime(year=2026, month=12, day=30, hour=12, minute=0, tzinfo=UTC),
            "2026-12-30T12:00:00Z",
        ),
    ],
)
def test_timestamp_requires_offset_normalizes_utc_and_serializes_z(
    raw: str, expected_value: datetime, expected_json: str
) -> None:
    """Timestamps normalize timezone-aware inputs to UTC with a ``Z`` suffix."""
    # Given
    model = TimestampModel(at=raw)

    # When
    dumped = model.model_dump(mode="json")

    # Then
    assert model.at == expected_value
    assert model.at.tzinfo is UTC
    assert model.at.utcoffset() == expected_value.utcoffset()
    assert dumped == {"at": expected_json}
    assert f'{{"at":"{expected_json}"}}' == model.model_dump_json()


@pytest.mark.parametrize(
    "raw",
    [
        "2026-12-30T12:00:00",
        "2026-12-30T12:00:00.123456",
        "2026-12-30",
        "not-a-timestamp",
        "",
    ],
)
def test_timestamp_rejects_naive_and_invalid_inputs(raw: str) -> None:
    """Timestamps without timezone information and invalid strings are rejected."""
    _assert_field_error(model_type=TimestampModel, field="at", value=raw)


def test_identifier_trims_and_enforces_non_empty_bounds() -> None:
    """General identifiers are trimmed and bounded to 128 characters."""
    # Given / When
    trimmed = IdentifierModel(identifier="  ORD-0001  ")
    max_length = "A" * 128
    max_model = IdentifierModel(identifier=f"  {max_length}  ")

    # Then
    assert trimmed.identifier == "ORD-0001"
    assert max_model.identifier == max_length
    _assert_field_error(model_type=IdentifierModel, field="identifier", value="   ")
    _assert_field_error(model_type=IdentifierModel, field="identifier", value="A" * 129)


def test_sku_trims_and_uppercases_to_canonical_bounded_form() -> None:
    """SKUs are trimmed, uppercased, and bounded to 64 canonical characters."""
    # Given / When
    canonical = ProductTextModel(
        sku="  sku-001  ",
        name="Widget",
        category="widgets",
    )
    max_length = "S" * 64
    max_model = ProductTextModel(
        sku=f"  {'s' * 64}  ",
        name="Widget",
        category="widgets",
    )

    # Then
    assert canonical.sku == "SKU-001"
    assert max_model.sku == max_length
    _assert_field_error(
        model_type=ProductTextModel,
        field="sku",
        value="   ",
    )
    _assert_field_error(
        model_type=ProductTextModel,
        field="sku",
        value="S" * 65,
    )


def test_name_and_category_trim_and_enforce_bounds() -> None:
    """Product name and category are trimmed, non-empty, and bounded."""
    # Given / When
    trimmed = ProductTextModel(
        sku="SKU-001",
        name="  Widget  ",
        category="  widgets  ",
    )
    max_model = ProductTextModel(
        sku="SKU-001",
        name="N" * 200,
        category="C" * 100,
    )

    # Then
    assert trimmed.name == "Widget"
    assert trimmed.category == "widgets"
    assert max_model.name == "N" * 200
    assert max_model.category == "C" * 100
    _assert_field_error(model_type=ProductTextModel, field="name", value="   ")
    _assert_field_error(model_type=ProductTextModel, field="name", value="N" * 201)
    _assert_field_error(model_type=ProductTextModel, field="category", value="   ")
    _assert_field_error(model_type=ProductTextModel, field="category", value="C" * 101)


def test_reason_trims_normalizes_blank_to_null_and_enforces_bound() -> None:
    """Optional reasons trim, convert blank values to null, and enforce length."""
    # Given / When
    trimmed = ProductTextModel(
        sku="SKU-001",
        name="Widget",
        category="widgets",
        reason="  damaged item  ",
    )
    blank = ProductTextModel(
        sku="SKU-001",
        name="Widget",
        category="widgets",
        reason="   ",
    )
    empty = ProductTextModel(
        sku="SKU-001",
        name="Widget",
        category="widgets",
        reason="",
    )
    explicit_null = ProductTextModel(
        sku="SKU-001",
        name="Widget",
        category="widgets",
        reason=None,
    )
    omitted = ProductTextModel(
        sku="SKU-001",
        name="Widget",
        category="widgets",
    )
    max_model = ProductTextModel(
        sku="SKU-001",
        name="Widget",
        category="widgets",
        reason="R" * 500,
    )

    # Then
    assert trimmed.reason == "damaged item"
    assert blank.reason is None
    assert empty.reason is None
    assert explicit_null.reason is None
    assert omitted.reason is None
    assert max_model.reason == "R" * 500
    _assert_field_error(model_type=ProductTextModel, field="reason", value="R" * 501)


def test_contract_model_forbids_unknown_fields_with_field_level_errors() -> None:
    """Contract models reject unknown fields and report the offending location."""
    # When
    with pytest.raises(ValidationError) as exc_info:
        IdentifierModel.model_validate({"identifier": "ORD-0001", "unexpected": "value"})

    # Then
    errors = exc_info.value.errors()
    assert len(errors) == 1
    assert errors[0]["loc"] == ("unexpected",)
    assert errors[0]["type"] == "extra_forbidden"


def test_validation_errors_expose_field_locations_for_multiple_invalid_fields() -> None:
    """Multiple invalid fields produce field-level errors for each field."""
    # When
    with pytest.raises(ValidationError) as exc_info:
        ProductTextModel(sku="   ", name="N" * 201, category="")

    # Then
    locations = {error["loc"] for error in exc_info.value.errors()}
    assert locations == {("sku",), ("name",), ("category",)}
