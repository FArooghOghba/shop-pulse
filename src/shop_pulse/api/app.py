"""FastAPI application factory for the ShopPulse OLTP source."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from shop_pulse.api.errors import install_error_handlers
from shop_pulse.api.routes.health import router as health_router
from shop_pulse.core.config import Settings, get_settings
from shop_pulse.oltp.db import create_engine_from_settings, create_session_factory


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create the configured FastAPI application."""
    resolved_settings = settings if settings is not None else get_settings()
    engine = create_engine_from_settings(resolved_settings)
    session_factory = create_session_factory(engine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            engine.dispose()

    application = FastAPI(
        title="ShopPulse OLTP Source",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    application.state.engine = engine
    application.state.session_factory = session_factory

    install_error_handlers(application)
    application.include_router(health_router)
    return application


__all__ = ["create_app"]
