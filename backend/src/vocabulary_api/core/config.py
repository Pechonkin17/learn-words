from pydantic import (
    EmailStr,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)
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
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_FROM_EMAIL: EmailStr | None = None
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: SecretStr | None = None
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False
    VERIFICATION_CODE_TTL_SECONDS: int = 900
    VERIFICATION_MAX_ATTEMPTS: int = 5
    VERIFICATION_RESEND_COOLDOWN_SECONDS: int = 60

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, value: SecretStr) -> SecretStr:
        try:
            parsed_url = make_url(value.get_secret_value())
        except ArgumentError, ValueError:
            raise ValueError("must be a valid SQLAlchemy URL") from None

        if parsed_url.drivername != "postgresql+asyncpg":
            raise ValueError("must use the postgresql+asyncpg driver")

        return value

    @model_validator(mode="after")
    def validate_auth_settings(self) -> Settings:
        if self.SMTP_USE_TLS and self.SMTP_USE_SSL:
            raise ValueError("SMTP_USE_TLS and SMTP_USE_SSL cannot both be enabled")
        if self.SMTP_PORT < 1 or self.SMTP_PORT > 65535:
            raise ValueError("SMTP_PORT must be between 1 and 65535")
        if bool(self.SMTP_USERNAME) != (self.SMTP_PASSWORD is not None):
            raise ValueError(
                "SMTP_USERNAME and SMTP_PASSWORD must be configured together"
            )
        if self.VERIFICATION_CODE_TTL_SECONDS < 1:
            raise ValueError("VERIFICATION_CODE_TTL_SECONDS must be positive")
        if self.VERIFICATION_MAX_ATTEMPTS < 1:
            raise ValueError("VERIFICATION_MAX_ATTEMPTS must be positive")
        if self.VERIFICATION_RESEND_COOLDOWN_SECONDS < 1:
            raise ValueError("VERIFICATION_RESEND_COOLDOWN_SECONDS must be positive")
        return self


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
