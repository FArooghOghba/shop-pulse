"""Application settings loaded from environment variables and ``.env``."""

from functools import lru_cache
from typing import Any, Self

from pydantic import Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    """Immutable runtime settings for the ShopPulse OLTP source and seed CLI."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    postgres_user: str = ""
    postgres_password: SecretStr = SecretStr("")
    postgres_db: str = ""
    postgres_host: str = "127.0.0.1"
    postgres_port: int = Field(default=5433, ge=1, le=65535)
    database_url: str | None = None
    shop_currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")

    def __setattr__(self, name: str, value: Any) -> None:
        """Reject attribute mutation to keep settings immutable."""
        raise ValidationError.from_exception_data(
            type(self).__name__,
            [{"type": "frozen_instance", "loc": (name,), "input": value}],
        )

    @model_validator(mode="after")
    def _validate_postgres_settings(self) -> Self:
        """Require Postgres components unless a full ``DATABASE_URL`` is supplied."""
        if self.database_url:
            return self

        missing: list[str] = []
        if not self.postgres_user:
            missing.append("POSTGRES_USER")
        if not self.postgres_password.get_secret_value():
            missing.append("POSTGRES_PASSWORD")
        if not self.postgres_db:
            missing.append("POSTGRES_DB")

        if missing:
            names = ", ".join(missing)
            raise ValueError(f"Missing required PostgreSQL settings: {names}")
        return self

    @property
    def sqlalchemy_url(self) -> str:
        """Return ``DATABASE_URL`` if set, otherwise a composed psycopg 3 DSN."""
        if self.database_url:
            return self.database_url

        if not self.postgres_user or not self.postgres_db:
            raise RuntimeError("PostgreSQL settings are required when DATABASE_URL is not set")

        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        ).render_as_string(hide_password=False)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide cached :class:`Settings` instance."""
    return Settings()
