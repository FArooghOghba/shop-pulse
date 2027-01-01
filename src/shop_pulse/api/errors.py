"""Exception handlers translating domain, validation, and DB errors to JSON."""

from collections.abc import Sequence
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.exc import SQLAlchemyError

from shop_pulse.oltp.errors import DomainError

_VALIDATION_LOCATIONS = frozenset({"body", "query", "path", "header", "cookie"})


def _error_response(
    status_code: int,
    *,
    code: str,
    message: str,
    details: list[dict[str, str]] | None = None,
) -> JSONResponse:
    """Build the shared ShopPulse error envelope."""
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": [] if details is None else details,
            }
        },
    )


def _field_path(location: object) -> str:
    """Convert a Pydantic error location tuple into a field path string."""
    if not isinstance(location, (list, tuple)):
        return "request"

    parts = list(location)
    if parts and parts[0] in _VALIDATION_LOCATIONS:
        parts = parts[1:]

    field = ""
    for part in parts:
        if isinstance(part, int):
            field = f"{field}[{part}]"
        elif field:
            field = f"{field}.{part}"
        else:
            field = str(part)
    return field or "request"


def _validation_details(errors: Sequence[Any]) -> list[dict[str, str]]:
    """Normalize Pydantic error entries into field/message detail objects."""
    return [
        {
            "field": _field_path(error.get("loc", ())),
            "message": str(error.get("msg", "Invalid value")),
        }
        for error in errors
    ]


def _validation_response(errors: Sequence[Any]) -> JSONResponse:
    """Build the standard 422 validation error response."""
    return _error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        code="validation_error",
        message="Request validation failed",
        details=_validation_details(errors),
    )


async def _handle_domain_error(_request: Request, exc: Exception) -> JSONResponse:
    """Translate a domain error using its declared code and status."""
    if not isinstance(exc, DomainError):
        raise exc
    return _error_response(
        exc.status_code,
        code=exc.code,
        message=exc.message,
        details=exc.details,
    )


async def _handle_request_validation_error(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    """Translate FastAPI request validation failures to field-level details."""
    if not isinstance(exc, RequestValidationError):
        raise exc
    return _validation_response(exc.errors())


async def _handle_pydantic_validation_error(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    """Translate direct Pydantic validation failures to the shared envelope."""
    if not isinstance(exc, PydanticValidationError):
        raise exc
    return _validation_response(exc.errors())


async def _handle_database_error(
    _request: Request,
    _exc: Exception,
) -> JSONResponse:
    """Return a safe 503 envelope when persistence is unavailable."""
    return _error_response(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        code="database_unavailable",
        message="Database unavailable",
    )


def install_error_handlers(app: FastAPI) -> None:
    """Register the shared API exception handlers on an application."""
    app.add_exception_handler(DomainError, _handle_domain_error)
    app.add_exception_handler(RequestValidationError, _handle_request_validation_error)
    app.add_exception_handler(PydanticValidationError, _handle_pydantic_validation_error)
    app.add_exception_handler(SQLAlchemyError, _handle_database_error)


__all__ = ["install_error_handlers"]
