"""FastAPI dependency providers for settings, clock, and database sessions."""

from collections.abc import Iterator
from typing import cast

from fastapi import Request
from sqlalchemy.orm import Session, sessionmaker

from shop_pulse.core.config import Settings, get_settings
from shop_pulse.core.time import Clock, utcnow


def get_clock() -> Clock:
    """Return the configured UTC clock callable for source timestamps."""
    return utcnow


def get_session(request: Request) -> Iterator[Session]:
    """Yield a synchronous SQLAlchemy session and always close it."""
    session_factory = cast(sessionmaker[Session], request.app.state.session_factory)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


__all__ = ["Settings", "get_clock", "get_session", "get_settings"]
