"""Shared fixtures for PostgreSQL-backed integration tests."""

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

import pytest
from alembic import command as alembic_command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from shop_pulse.core.config import Settings, get_settings
from shop_pulse.oltp.db import create_engine_from_settings

type AlembicOperation = Literal["upgrade", "downgrade"]

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_ALEMBIC_CONFIG_PATH = _PROJECT_ROOT / "alembic.ini"
_DEFAULT_TEST_DATABASE = "shoppulse_test"
_UNSAFE_TEST_DATABASES = frozenset({"shoppulse", "postgres", "template0", "template1"})


def _test_database_name() -> str:
    """Return the isolated test database name, rejecting developer databases."""
    name = os.environ.get("TEST_POSTGRES_DB", _DEFAULT_TEST_DATABASE)
    if not name or name in _UNSAFE_TEST_DATABASES:
        raise RuntimeError(
            f"Refusing to use unsafe integration test database {name!r}; "
            "set TEST_POSTGRES_DB to a dedicated test database"
        )
    return name


def _build_test_settings() -> Settings:
    """Derive test settings from app configuration without touching the developer DB."""
    base_url = make_url(Settings().sqlalchemy_url)
    test_url = base_url.set(database=_test_database_name())
    return Settings(database_url=test_url.render_as_string(hide_password=False))


def _database_name(settings: Settings) -> str:
    """Extract and validate the dedicated test database name from settings."""
    name = make_url(settings.sqlalchemy_url).database
    if not name or name in _UNSAFE_TEST_DATABASES:
        raise RuntimeError(
            f"Refusing to use unsafe integration test database {name!r}; "
            "set TEST_POSTGRES_DB to a dedicated test database"
        )
    return name


def _admin_engine(settings: Settings) -> Engine:
    """Return an autocommit engine connected to the PostgreSQL maintenance DB."""
    admin_url = make_url(settings.sqlalchemy_url).set(database="postgres")
    return create_engine(admin_url, isolation_level="AUTOCOMMIT")


def _recreate_test_database(settings: Settings, database_name: str) -> None:
    """Drop and recreate the dedicated test database through an admin connection."""
    engine = _admin_engine(settings)
    try:
        quoted_name = engine.dialect.identifier_preparer.quote(database_name)
        with engine.connect() as connection:
            connection.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :database_name AND pid <> pg_backend_pid()"
                ),
                {"database_name": database_name},
            )
            connection.exec_driver_sql(f"DROP DATABASE IF EXISTS {quoted_name}")
            connection.exec_driver_sql(f"CREATE DATABASE {quoted_name}")
    finally:
        engine.dispose()


def _drop_test_database(settings: Settings, database_name: str) -> None:
    """Drop the dedicated test database through an admin connection."""
    engine = _admin_engine(settings)
    try:
        quoted_name = engine.dialect.identifier_preparer.quote(database_name)
        with engine.connect() as connection:
            connection.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :database_name AND pid <> pg_backend_pid()"
                ),
                {"database_name": database_name},
            )
            connection.exec_driver_sql(f"DROP DATABASE IF EXISTS {quoted_name}")
    finally:
        engine.dispose()


@contextmanager
def _alembic_environment(settings: Settings) -> Iterator[None]:
    """Temporarily point settings at the test DB and run Alembic from repo root."""
    previous_database_url = os.environ.get("DATABASE_URL")
    previous_cwd = Path.cwd()
    os.environ["DATABASE_URL"] = settings.sqlalchemy_url
    get_settings.cache_clear()
    os.chdir(_PROJECT_ROOT)
    try:
        yield
    finally:
        os.chdir(previous_cwd)
        if previous_database_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous_database_url
        get_settings.cache_clear()


def _run_alembic(settings: Settings, operation: AlembicOperation, revision: str) -> None:
    """Run an Alembic upgrade or downgrade against the isolated test database."""
    config = Config(str(_ALEMBIC_CONFIG_PATH))
    config.set_main_option("sqlalchemy.url", settings.sqlalchemy_url.replace("%", "%%"))
    with _alembic_environment(settings):
        if operation == "upgrade":
            alembic_command.upgrade(config, revision)
        else:
            alembic_command.downgrade(config, revision)


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    """Return settings isolated to the dedicated integration-test database."""
    return _build_test_settings()


@pytest.fixture(scope="session")
def test_database(test_settings: Settings) -> Iterator[Settings]:
    """Create, migrate, and finally drop the dedicated integration-test database."""
    database_name = _database_name(test_settings)
    _recreate_test_database(test_settings, database_name)
    try:
        _run_alembic(test_settings, "upgrade", "head")
        yield test_settings
    finally:
        _drop_test_database(test_settings, database_name)


@pytest.fixture(scope="session")
def db_engine(test_database: Settings) -> Iterator[Engine]:
    """Return a synchronous engine connected to the migrated test database."""
    engine = create_engine_from_settings(test_database)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def alembic_runner(
    test_database: Settings,
) -> Callable[[AlembicOperation, str], None]:
    """Return a callable running Alembic operations against the test database."""

    def _run(operation: AlembicOperation, revision: str) -> None:
        _run_alembic(test_database, operation, revision)

    return _run
