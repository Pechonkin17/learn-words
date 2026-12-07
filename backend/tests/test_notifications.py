import smtplib
from email.message import EmailMessage
from typing import Any, Self

import pytest
from pydantic import ValidationError

import vocabulary_api.modules.notifications.email as email_module
from vocabulary_api.core.config import Settings
from vocabulary_api.modules.notifications.email import (
    NotificationConfigurationError,
    NotificationDeliveryError,
    SMTPEmailNotifier,
)

pytestmark = pytest.mark.asyncio


class SMTPStub:
    def __init__(self) -> None:
        self.started_tls = False
        self.login_args: tuple[str, str] | None = None
        self.message: EmailMessage | None = None
        self.fail_starttls = False

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def starttls(self) -> None:
        if self.fail_starttls:
            raise smtplib.SMTPException("provider failure")
        self.started_tls = True

    def login(self, username: str, password: str) -> None:
        self.login_args = (username, password)

    def send_message(self, message: EmailMessage) -> None:
        self.message = message


def settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "_env_file": None,
        "DATABASE_URL": "postgresql+asyncpg://test:test@localhost/test",
        "DEBUG": False,
        "SMTP_HOST": "smtp.example.com",
        "SMTP_PORT": 587,
        "SMTP_FROM_EMAIL": "noreply@example.com",
        "SMTP_USERNAME": "smtp-user",
        "SMTP_PASSWORD": "smtp-password",
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture(autouse=True)
def run_smtp_inline(monkeypatch: pytest.MonkeyPatch) -> None:
    async def execute_inline(function: Any, *args: Any, **kwargs: Any) -> Any:
        return function(*args, **kwargs)

    monkeypatch.setattr(email_module, "run_in_threadpool", execute_inline)


async def test_smtp_email_is_sent_with_tls_and_authentication(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    smtp = SMTPStub()
    monkeypatch.setattr(email_module.smtplib, "SMTP", lambda *args, **kwargs: smtp)

    await SMTPEmailNotifier(settings()).send_verification_code(
        "person@example.com", "12345678"
    )

    assert smtp.started_tls
    assert smtp.login_args == ("smtp-user", "smtp-password")
    assert smtp.message is not None
    assert smtp.message["To"] == "person@example.com"
    assert "12345678" in smtp.message.get_content()


async def test_smtp_provider_failure_is_reported_without_provider_details(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    smtp = SMTPStub()
    smtp.fail_starttls = True
    monkeypatch.setattr(email_module.smtplib, "SMTP", lambda *args, **kwargs: smtp)

    with pytest.raises(NotificationDeliveryError) as error:
        await SMTPEmailNotifier(settings()).send_verification_code(
            "person@example.com", "12345678"
        )

    assert "provider failure" not in str(error.value)


async def test_smtp_requires_host_and_sender_configuration() -> None:
    notifier = SMTPEmailNotifier(settings(SMTP_HOST=None, SMTP_FROM_EMAIL=None))

    with pytest.raises(NotificationConfigurationError):
        await notifier.send_verification_code("person@example.com", "12345678")


async def test_smtp_tls_modes_cannot_both_be_enabled() -> None:
    with pytest.raises(ValidationError):
        settings(SMTP_USE_TLS=True, SMTP_USE_SSL=True)


async def test_smtp_authentication_requires_both_credentials() -> None:
    with pytest.raises(ValidationError):
        settings(SMTP_USERNAME="smtp-user", SMTP_PASSWORD=None)
