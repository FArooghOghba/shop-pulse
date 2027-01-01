"""Shared fixtures for API unit tests."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI

from shop_pulse.api.app import create_app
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


@pytest.fixture
def configured_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Settings]:
    """Isolate settings and configure a deterministic shop currency."""
    monkeypatch.chdir(tmp_path)
    for name in _ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(name="POSTGRES_USER", value="test")
    monkeypatch.setenv(name="POSTGRES_PASSWORD", value="test")
    monkeypatch.setenv(name="POSTGRES_DB", value="shoppulse_test")
    monkeypatch.setenv(name="SHOP_CURRENCY", value="EUR")
    get_settings.cache_clear()
    try:
        yield get_settings()
    finally:
        get_settings.cache_clear()


@pytest.fixture
def app(configured_settings: Settings) -> FastAPI:
    """Create a FastAPI app with isolated settings."""
    return create_app()
