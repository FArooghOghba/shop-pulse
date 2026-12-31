"""Synchronous SQLAlchemy engine, session factory, and transaction helpers."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Protocol

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from shop_pulse.core.config import Settings, get_settings


class _ClosableTransactionalSession(Protocol):
    """Minimal session contract required by the transaction context manager."""

    def commit(self) -> None: ...

    def rollback(self) -> None: ...

    def close(self) -> None: ...


def create_engine_from_settings(settings: Settings | None = None) -> Engine:
    """Create a synchronous SQLAlchemy engine for the configured database."""
    resolved = settings if settings is not None else get_settings()
    return create_engine(resolved.sqlalchemy_url, pool_pre_ping=True)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a synchronous SQLAlchemy session factory bound to ``engine``."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@contextmanager
def session_scope[SessionT: _ClosableTransactionalSession](
    session_factory: Callable[[], SessionT],
) -> Iterator[SessionT]:
    """Yield a session, commit on success, rollback on failure, and always close."""
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
