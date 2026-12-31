"""Unit tests for E1 application settings and environment loading."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from shop_pulse.core.config import Settings, get_settings

_ENV_VARS = (
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DB",
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "DATABASE_URL",
    "SHOP_CURRENCY",
)


def _isolate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Clear shop environment variables and isolate from any local ``.env`` file."""
    monkeypatch.chdir(tmp_path)
    for name in _ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def _set_postgres_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Populate the required PostgreSQL environment variables for a test."""
    monkeypatch.setenv("POSTGRES_USER", "alice")
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret")
    monkeypatch.setenv("POSTGRES_DB", "shop")


def test_settings_default_host_port_currency_and_composed_url(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Settings use documented host/port/currency defaults and compose a psycopg URL."""
    # Given
    _isolate(monkeypatch, tmp_path)
    _set_postgres_env(monkeypatch)

    # When
    settings = Settings()

    # Then
    assert settings.postgres_host == "127.0.0.1"
    assert settings.postgres_port == 5433
    assert settings.shop_currency == "USD"
    assert settings.sqlalchemy_url == "postgresql+psycopg://alice:secret@127.0.0.1:5433/shop"


def test_settings_read_postgres_environment_and_compose_url(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Settings read ``POSTGRES_*`` and ``SHOP_CURRENCY`` environment values."""
    # Given
    _isolate(monkeypatch, tmp_path)
    _set_postgres_env(monkeypatch)
    monkeypatch.setenv("POSTGRES_HOST", "db.internal")
    monkeypatch.setenv("POSTGRES_PORT", "6543")
    monkeypatch.setenv("SHOP_CURRENCY", "EUR")

    # When
    settings = Settings()

    # Then
    assert settings.postgres_user == "alice"
    assert settings.postgres_password.get_secret_value() == "secret"
    assert settings.postgres_db == "shop"
    assert settings.postgres_host == "db.internal"
    assert settings.postgres_port == 6543
    assert settings.shop_currency == "EUR"
    assert settings.sqlalchemy_url == "postgresql+psycopg://alice:secret@db.internal:6543/shop"


def test_database_url_overrides_composed_postgres_url(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``DATABASE_URL`` overrides composed Postgres settings and can stand alone."""
    # Given
    _isolate(monkeypatch, tmp_path)
    override = "postgresql+psycopg://override:override@localhost:5555/shoppulse_test"
    monkeypatch.setenv("DATABASE_URL", override)

    # When
    settings = Settings()

    # Then
    assert settings.database_url == override
    assert settings.sqlalchemy_url == override


def test_settings_reject_missing_critical_postgres_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Missing critical Postgres variables fail validation with clear names."""
    # Given
    _isolate(monkeypatch, tmp_path)

    # When
    with pytest.raises(ValidationError) as exc_info:
        Settings()

    # Then
    message = str(exc_info.value)
    assert "POSTGRES_USER" in message
    assert "POSTGRES_PASSWORD" in message
    assert "POSTGRES_DB" in message


def test_missing_postgres_settings_error_does_not_leak_password(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Validation errors include missing field names but never the password value."""
    # Given
    _isolate(monkeypatch, tmp_path)
    monkeypatch.setenv("POSTGRES_USER", "shoppulse")
    monkeypatch.setenv("POSTGRES_PASSWORD", "super-secret-password")

    # When
    with pytest.raises(ValidationError) as exc_info:
        Settings()

    # Then
    message = str(exc_info.value)
    assert "POSTGRES_DB" in message
    assert "super-secret-password" not in message


@pytest.mark.parametrize(
    "currency",
    ["usd", "US", "USDD", "U1D", " USD", "EURO"],
)
def test_settings_reject_invalid_shop_currency(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, currency: str
) -> None:
    """Lowercase and malformed ``SHOP_CURRENCY`` values are rejected without normalization."""
    # Given
    _isolate(monkeypatch, tmp_path)
    _set_postgres_env(monkeypatch)
    monkeypatch.setenv("SHOP_CURRENCY", currency)

    # When
    with pytest.raises(ValidationError) as exc_info:
        Settings()

    # Then
    assert "shop_currency" in str(exc_info.value)


def test_settings_are_frozen_and_accept_injected_values(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Settings accept explicit constructor injection and reject mutation."""
    # Given
    _isolate(monkeypatch, tmp_path)

    # When
    settings = Settings(
        postgres_user="alice",
        postgres_password="secret",
        postgres_db="shop",
        postgres_host="db.internal",
        postgres_port=6543,
        shop_currency="EUR",
    )

    # Then
    assert settings.postgres_host == "db.internal"
    assert settings.shop_currency == "EUR"
    with pytest.raises(ValidationError):
        settings.postgres_host = "other"


def test_get_settings_is_cached_and_clearable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``get_settings`` returns a cached instance and supports cache clearing."""
    # Given
    _isolate(monkeypatch, tmp_path)
    _set_postgres_env(monkeypatch)
    monkeypatch.setenv("SHOP_CURRENCY", "EUR")
    get_settings.cache_clear()

    try:
        # When
        first = get_settings()
        monkeypatch.setenv("SHOP_CURRENCY", "GBP")
        second = get_settings()

        # Then
        assert first is second
        assert second.shop_currency == "EUR"

        # When
        get_settings.cache_clear()
        third = get_settings()

        # Then
        assert third is not first
        assert third.shop_currency == "GBP"
    finally:
        get_settings.cache_clear()
