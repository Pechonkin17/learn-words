from pydantic import SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


class ConfigurationError(RuntimeError):
    """Raised when required application settings are missing or invalid."""


class Settings(BaseSettings):
    """Required async PostgreSQL URL plus optional false-by-default flags."""

    DATABASE_URL: SecretStr
    DEBUG: bool = False
    SQL_ECHO: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, value: SecretStr) -> SecretStr:
        try:
            parsed_url = make_url(value.get_secret_value())
        except (ArgumentError, ValueError):
            raise ValueError("must be a valid SQLAlchemy URL") from None

        if parsed_url.drivername != "postgresql+asyncpg":
            raise ValueError("must use the postgresql+asyncpg driver")

        return value


def load_settings() -> Settings:
    """Load settings and raise a concise error without including input values."""
    try:
        return Settings()
    except ValidationError as exc:
        fields = sorted(
            {
                str(error["loc"][0])
                for error in exc.errors(
                    include_input=False,
                    include_context=False,
                    include_url=False,
                )
                if error.get("loc")
            }
        )
        invalid_fields = ", ".join(fields) if fields else "application settings"
        raise ConfigurationError(
            f"Invalid application configuration: {invalid_fields}"
        ) from None
