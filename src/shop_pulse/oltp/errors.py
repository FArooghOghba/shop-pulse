"""Typed domain errors raised by OLTP services and translated by the API."""

from http import HTTPStatus
from typing import ClassVar


class DomainError(Exception):
    """Base class for expected OLTP domain failures."""

    code: ClassVar[str] = "domain_error"
    status_code: ClassVar[int] = HTTPStatus.BAD_REQUEST

    def __init__(
        self,
        message: str,
        *,
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = list(details) if details is not None else []


class DomainValidationError(DomainError):
    """Invalid request or business-rule violation."""

    code = "validation_error"
    status_code = HTTPStatus.UNPROCESSABLE_CONTENT


class NotFoundError(DomainError):
    """Requested resource does not exist."""

    code = "not_found"
    status_code = HTTPStatus.NOT_FOUND


class ConflictError(DomainError):
    """Identifier reuse with conflicting content."""

    code = "conflict"
    status_code = HTTPStatus.CONFLICT


class DatabaseUnavailableError(DomainError):
    """Persistence is unavailable for the requested operation."""

    code = "database_unavailable"
    status_code = HTTPStatus.SERVICE_UNAVAILABLE


__all__ = [
    "ConflictError",
    "DatabaseUnavailableError",
    "DomainError",
    "DomainValidationError",
    "NotFoundError",
]
