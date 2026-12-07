import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from vocabulary_api.core.config import Settings
from vocabulary_api.db.models import PendingRegistration, User
from vocabulary_api.modules.auth.security import PasswordHasher, password_hasher


class VerificationEmailSender(Protocol):
    async def send_verification_code(self, email: str, code: str) -> None: ...


class DuplicateEmailError(Exception):
    """Raised when an account or pending registration already exists."""


class InvalidCredentialsError(Exception):
    """Raised for any invalid or inactive account credentials."""


class InvalidVerificationCodeError(Exception):
    """Raised when the email/code pair is unknown, expired, or incorrect."""


class VerificationAttemptsExceededError(Exception):
    """Raised after the configured verification attempt limit is reached."""


class ResendCooldownError(Exception):
    """Raised when a new verification message is requested too soon."""


@dataclass(frozen=True)
class AuthenticatedUser:
    id: int
    email: str


class AuthService:
    def __init__(
        self,
        session: AsyncSession,
        notifier: VerificationEmailSender,
        settings: Settings,
        hasher: PasswordHasher = password_hasher,
        code_generator: Callable[[], str] | None = None,
    ) -> None:
        self._session = session
        self._notifier = notifier
        self._settings = settings
        self._hasher = hasher
        self._code_generator = code_generator or self._generate_code

    async def register(self, email: str, password: str) -> None:
        existing_user = await self._session.scalar(
            select(User.id).where(User.email == email)
        )
        existing_registration = await self._session.scalar(
            select(PendingRegistration.id).where(PendingRegistration.email == email)
        )
        if existing_user is not None or existing_registration is not None:
            raise DuplicateEmailError

        now = datetime.now(UTC)
        code = self._code_generator()
        password_hash, code_hash = await self._hash_credentials(password, code)
        pending = PendingRegistration(
            email=email,
            hashed_password=password_hash,
            verification_code_hash=code_hash,
            attempt_count=0,
            expires_at=now
            + timedelta(seconds=self._settings.VERIFICATION_CODE_TTL_SECONDS),
            last_sent_at=now,
        )
        self._session.add(pending)
        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            if self._constraint_name(exc) == "ix_pending_registrations_email":
                raise DuplicateEmailError from None
            raise

        await self._notifier.send_verification_code(email, code)

    async def verify_email(self, email: str, code: str) -> None:
        result: str | None = None
        now = datetime.now(UTC)
        try:
            async with self._session.begin():
                pending = await self._session.scalar(
                    select(PendingRegistration)
                    .where(PendingRegistration.email == email)
                    .with_for_update()
                )
                if pending is None:
                    result = "invalid"
                elif pending.expires_at <= now:
                    await self._session.delete(pending)
                    result = "invalid"
                elif pending.attempt_count >= self._settings.VERIFICATION_MAX_ATTEMPTS:
                    result = "attempts"
                else:
                    is_valid = await run_in_threadpool(
                        self._hasher.verify, code, pending.verification_code_hash
                    )
                    if not is_valid:
                        pending.attempt_count += 1
                        result = "invalid"
                    else:
                        self._session.add(
                            User(
                                email=pending.email,
                                hashed_password=pending.hashed_password,
                                is_active=True,
                            )
                        )
                        await self._session.flush()
                        await self._session.delete(pending)
        except IntegrityError as exc:
            if self._constraint_name(exc) == "ix_users_email":
                raise DuplicateEmailError from None
            raise

        if result == "attempts":
            raise VerificationAttemptsExceededError
        if result is not None:
            raise InvalidVerificationCodeError

    async def resend_verification(self, email: str) -> bool:
        code_to_send: str | None = None
        cooldown_expired = False
        now = datetime.now(UTC)
        async with self._session.begin():
            pending = await self._session.scalar(
                select(PendingRegistration)
                .where(PendingRegistration.email == email)
                .with_for_update()
            )
            if pending is not None:
                earliest_send = pending.last_sent_at + timedelta(
                    seconds=self._settings.VERIFICATION_RESEND_COOLDOWN_SECONDS
                )
                if now < earliest_send:
                    cooldown_expired = True
                else:
                    code_to_send = self._code_generator()
                    pending.verification_code_hash = await run_in_threadpool(
                        self._hasher.hash, code_to_send
                    )
                    pending.attempt_count = 0
                    pending.last_sent_at = now
                    pending.expires_at = now + timedelta(
                        seconds=self._settings.VERIFICATION_CODE_TTL_SECONDS
                    )

        if cooldown_expired:
            raise ResendCooldownError
        if code_to_send is None:
            return False
        await self._notifier.send_verification_code(email, code_to_send)
        return True

    async def login(self, email: str, password: str) -> AuthenticatedUser:
        user = await self._session.scalar(select(User).where(User.email == email))
        valid_password = False
        if user is not None:
            valid_password = await run_in_threadpool(
                self._hasher.verify, password, user.hashed_password
            )
        if user is None or not valid_password or not user.is_active:
            raise InvalidCredentialsError

        return AuthenticatedUser(id=user.id, email=user.email)

    async def _hash_credentials(self, password: str, code: str) -> tuple[str, str]:
        return await run_in_threadpool(self._hash_pair, password, code)

    def _hash_pair(self, password: str, code: str) -> tuple[str, str]:
        return self._hasher.hash(password), self._hasher.hash(code)

    @staticmethod
    def _generate_code() -> str:
        return f"{secrets.randbelow(100_000_000):08d}"

    @staticmethod
    def _constraint_name(error: IntegrityError) -> str | None:
        return getattr(getattr(error.orig, "diag", None), "constraint_name", None)
