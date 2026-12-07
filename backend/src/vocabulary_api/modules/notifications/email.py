import smtplib
from email.message import EmailMessage

from starlette.concurrency import run_in_threadpool

from vocabulary_api.core.config import Settings
from vocabulary_api.modules.notifications.templates import verification_email


class NotificationConfigurationError(Exception):
    """Raised when SMTP delivery is not configured correctly."""


class NotificationDeliveryError(Exception):
    """Raised when the configured email provider cannot deliver a message."""


class SMTPEmailNotifier:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def send_verification_code(self, email: str, code: str) -> None:
        settings = self._settings
        if not settings.SMTP_HOST or not settings.SMTP_FROM_EMAIL:
            raise NotificationConfigurationError

        try:
            await run_in_threadpool(self._send_sync, email, code)
        except OSError, smtplib.SMTPException:
            raise NotificationDeliveryError from None

    def _send_sync(self, email: str, code: str) -> None:
        settings = self._settings
        assert settings.SMTP_HOST is not None
        assert settings.SMTP_FROM_EMAIL is not None
        sender = str(settings.SMTP_FROM_EMAIL)
        subject, body = verification_email(
            code,
            max(1, settings.VERIFICATION_CODE_TTL_SECONDS // 60),
        )
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = sender
        message["To"] = email
        message.set_content(body)

        if settings.SMTP_USE_SSL:
            with smtplib.SMTP_SSL(
                settings.SMTP_HOST, settings.SMTP_PORT, timeout=10
            ) as smtp:
                self._authenticate_and_send(smtp, message)
            return

        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
            if settings.SMTP_USE_TLS:
                smtp.starttls()
            self._authenticate_and_send(smtp, message)

    def _authenticate_and_send(
        self,
        smtp: smtplib.SMTP | smtplib.SMTP_SSL,
        message: EmailMessage,
    ) -> None:
        settings = self._settings
        if settings.SMTP_USERNAME and settings.SMTP_PASSWORD is not None:
            smtp.login(
                settings.SMTP_USERNAME,
                settings.SMTP_PASSWORD.get_secret_value(),
            )
        smtp.send_message(message)
