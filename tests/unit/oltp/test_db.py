"""Unit tests for synchronous SQLAlchemy engine and transaction helpers."""

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from shop_pulse.core.config import Settings
from shop_pulse.oltp.db import create_engine_from_settings, create_session_factory, session_scope


class _FakeSession:
    """Minimal session double recording transaction lifecycle calls."""

    def __init__(self) -> None:
        self.events: list[str] = []
        self.fail_on_commit = False

    def commit(self) -> None:
        self.events.append("commit")
        if self.fail_on_commit:
            raise RuntimeError("commit failed")

    def rollback(self) -> None:
        self.events.append("rollback")

    def close(self) -> None:
        self.events.append("close")


def test_create_engine_from_composed_postgres_settings() -> None:
    """An engine is built from the composed ``postgresql+psycopg`` DSN."""
    # Given
    settings = Settings(
        postgres_user="alice",
        postgres_password="secret",
        postgres_db="shop",
        postgres_host="db.internal",
        postgres_port=6543,
    )

    # When
    engine = create_engine_from_settings(settings)

    try:
        # Then
        assert isinstance(engine, Engine)
        assert engine.url.drivername == "postgresql+psycopg"
        assert engine.url.username == "alice"
        assert engine.url.password == "secret"
        assert engine.url.host == "db.internal"
        assert engine.url.port == 6543
        assert engine.url.database == "shop"
    finally:
        engine.dispose()


def test_create_engine_from_override_database_url() -> None:
    """An explicit ``DATABASE_URL`` override is used for the synchronous engine."""
    # Given
    settings = Settings(
        database_url="postgresql+psycopg://override:override@localhost:5555/shoppulse_test"
    )

    # When
    engine = create_engine_from_settings(settings)

    try:
        # Then
        assert isinstance(engine, Engine)
        assert engine.url.drivername == "postgresql+psycopg"
        assert engine.url.username == "override"
        assert engine.url.password == "override"
        assert engine.url.host == "localhost"
        assert engine.url.port == 5555
        assert engine.url.database == "shoppulse_test"
    finally:
        engine.dispose()


def test_create_session_factory_binds_sync_engine_without_connecting() -> None:
    """The session factory creates synchronous sessions bound to the engine."""
    # Given
    settings = Settings(
        postgres_user="alice",
        postgres_password="secret",
        postgres_db="shop",
    )
    engine = create_engine_from_settings(settings)

    try:
        # When
        factory = create_session_factory(engine)
        session = factory()

        try:
            # Then
            assert isinstance(factory, sessionmaker)
            assert isinstance(session, Session)
            assert session.get_bind() is engine
        finally:
            session.close()
    finally:
        engine.dispose()


def test_session_scope_commits_and_closes_on_success() -> None:
    """A successful transaction commits and always closes its session."""
    # Given
    fake = _FakeSession()

    # When
    with session_scope(lambda: fake) as session:
        assert session is fake
        fake.events.append("work")

    # Then
    assert fake.events == ["work", "commit", "close"]


def test_session_scope_rolls_back_closes_and_reraises_on_body_error() -> None:
    """An exception inside the transaction rolls back, closes, and propagates."""
    # Given
    fake = _FakeSession()

    # When
    with pytest.raises(ValueError, match="boom"):
        with session_scope(lambda: fake):
            fake.events.append("work")
            raise ValueError("boom")

    # Then
    assert fake.events == ["work", "rollback", "close"]


def test_session_scope_rolls_back_and_closes_when_commit_fails() -> None:
    """A commit failure rolls back, closes, and propagates the error."""
    # Given
    fake = _FakeSession()
    fake.fail_on_commit = True

    # When
    with pytest.raises(RuntimeError, match="commit failed"):
        with session_scope(lambda: fake):
            fake.events.append("work")

    # Then
    assert fake.events == ["work", "commit", "rollback", "close"]
