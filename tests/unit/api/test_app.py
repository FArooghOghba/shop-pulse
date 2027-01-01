"""Unit tests for the FastAPI app factory, dependencies, and error handling."""

from datetime import UTC, timedelta
from typing import Any

import pytest
from fastapi import FastAPI, status
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from shop_pulse.api.deps import get_clock, get_session
from shop_pulse.api.deps import get_settings as get_app_settings
from shop_pulse.contracts.common import ContractModel, PositiveMoney
from shop_pulse.core.config import Settings
from shop_pulse.oltp.errors import (
    ConflictError,
    DomainError,
    DomainValidationError,
    NotFoundError,
)


class _HealthySession:
    """Fake synchronous session whose health query succeeds."""

    def __init__(self) -> None:
        self.statements: list[object] = []

    def execute(self, statement: object) -> object:
        self.statements.append(statement)
        return None


class _FailingSession:
    """Fake synchronous session whose health query raises a database error."""

    def __init__(self) -> None:
        self.statements: list[object] = []

    def execute(self, statement: object) -> object:
        self.statements.append(statement)
        raise SQLAlchemyError("database unavailable")


class _SampleRequest(ContractModel):
    """Minimal strict body model for exercising FastAPI validation errors."""

    amount: PositiveMoney


def _assert_error_envelope(response: Any) -> dict[str, Any]:
    """Assert an error response uses only the shared envelope fields."""
    payload = response.json()
    assert isinstance(payload, dict)
    assert set(payload) == {"error"}
    error = payload["error"]
    assert isinstance(error, dict)
    assert set(error) <= {"code", "message", "details"}
    assert isinstance(error.get("code"), str)
    assert isinstance(error.get("message"), str)
    assert error["message"]
    if "details" in error:
        assert isinstance(error["details"], list)
    return error


def test_health_returns_ok_when_database_check_succeeds(app: FastAPI) -> None:
    """Health returns the healthy payload after executing a database probe."""
    # Given
    session = _HealthySession()
    app.dependency_overrides[get_session] = lambda: session

    try:
        # When
        with TestClient(app) as client:
            response = client.get("/health")
    finally:
        app.dependency_overrides.clear()

    # Then
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"status": "ok", "database": "ok"}
    assert len(session.statements) == 1


def test_health_returns_503_envelope_when_database_check_fails(app: FastAPI) -> None:
    """Health maps database failures to the shared 503 error envelope."""
    # Given
    session = _FailingSession()
    app.dependency_overrides[get_session] = lambda: session

    try:
        # When
        with TestClient(app) as client:
            response = client.get("/health")
    finally:
        app.dependency_overrides.clear()

    # Then
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert len(session.statements) == 1
    error = _assert_error_envelope(response)
    assert error["code"] == "database_unavailable"
    assert error.get("details", []) == []


@pytest.mark.parametrize(
    ("error", "expected_status", "expected_code", "expected_details"),
    [
        (
            DomainValidationError(
                "Request validation failed",
                details=[{"field": "amount", "message": "must be greater than 0.00"}],
            ),
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "validation_error",
            [{"field": "amount", "message": "must be greater than 0.00"}],
        ),
        (
            NotFoundError("Order ORD-404 was not found"),
            status.HTTP_404_NOT_FOUND,
            "not_found",
            [],
        ),
        (
            ConflictError("Order ORD-0001 already exists with different content"),
            status.HTTP_409_CONFLICT,
            "conflict",
            [],
        ),
    ],
    ids=["validation", "not_found", "conflict"],
)
def test_domain_errors_map_to_shared_error_envelopes(
    app: FastAPI,
    error: DomainError,
    expected_status: int,
    expected_code: str,
    expected_details: list[dict[str, str]],
) -> None:
    """Domain errors map to their documented status and shared error code."""

    @app.get("/_test/domain-error")
    def raise_domain_error() -> None:
        raise error

    # When
    with TestClient(app) as client:
        response = client.get("/_test/domain-error")

    # Then
    assert response.status_code == expected_status
    payload_error = _assert_error_envelope(response)
    assert payload_error["code"] == expected_code
    assert payload_error["message"] == str(error)
    assert payload_error.get("details", []) == expected_details


def test_request_validation_errors_map_to_field_level_details(app: FastAPI) -> None:
    """FastAPI/Pydantic validation failures use the shared 422 envelope."""

    @app.post("/_test/validation")
    def validate_payload(payload: _SampleRequest) -> dict[str, bool]:
        return {"ok": payload.amount > 0}

    # When
    with TestClient(app) as client:
        response = client.post(
            "/_test/validation",
            json={"amount": "0.00", "unexpected": "value"},
        )

    # Then
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    error = _assert_error_envelope(response)
    assert error["code"] == "validation_error"
    details = error["details"]
    assert isinstance(details, list)
    fields = {detail["field"] for detail in details}
    assert fields == {"amount", "unexpected"}
    assert all(isinstance(detail["message"], str) and detail["message"] for detail in details)


def test_unknown_routes_return_fastapi_404(app: FastAPI) -> None:
    """Unknown paths retain FastAPI's default 404 response."""
    # When
    with TestClient(app) as client:
        response = client.get("/not-a-real-route")

    # Then
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json() == {"detail": "Not Found"}


def test_dependencies_expose_configured_shop_currency_and_utc_clock(
    configured_settings: Settings,
) -> None:
    """Dependency accessors expose configured settings and a UTC clock."""
    # Given / When
    settings = get_app_settings()
    clock = get_clock()
    current = clock()

    # Then
    assert settings is configured_settings
    assert settings.shop_currency == "EUR"
    assert current.tzinfo is UTC
    assert current.utcoffset() == timedelta(0)
