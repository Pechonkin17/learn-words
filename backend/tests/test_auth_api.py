import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any, Self

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import IntegrityError

from vocabulary_api.core.config import Settings
from vocabulary_api.core.dependencies import get_settings
from vocabulary_api.db.models import PendingRegistration, User
from vocabulary_api.db.runtime import get_session
from vocabulary_api.main import validation_error_handler
from vocabulary_api.modules.auth.dependencies import get_email_notifier
from vocabulary_api.modules.auth.routes import router

pytestmark = pytest.mark.asyncio


class FakeNotifier:
    def __init__(self) -> None:
        self.sent_codes: list[tuple[str, str]] = []
        self.fail_delivery = False

    async def send_verification_code(self, email: str, code: str) -> None:
        if self.fail_delivery:
            from vocabulary_api.modules.notifications.email import (
                NotificationDeliveryError,
            )

            raise NotificationDeliveryError
        self.sent_codes.append((email, code))


class FakeSession:
    def __init__(self) -> None:
        self.users: dict[str, User] = {}
        self.registrations: dict[str, PendingRegistration] = {}
        self.pending_user: User | None = None
        self.pending_registration: PendingRegistration | None = None
        self.deleted_registration: PendingRegistration | None = None
        self.duplicate_on_commit = False
        self.next_id = 1
        self._lock = asyncio.Lock()

    async def scalar(self, statement: Any) -> User | PendingRegistration | int | None:
        email = statement._where_criteria[0].right.value
        expression = statement.column_descriptions[0]["expr"]
        if expression is User.id:
            user = self.users.get(email)
            return None if user is None else user.id
        if expression is PendingRegistration.id:
            registration = self.registrations.get(email)
            return None if registration is None else registration.id
        if expression is User:
            return self.users.get(email)
        return self.registrations.get(email)

    def add(self, item: User | PendingRegistration) -> None:
        if isinstance(item, User):
            self.pending_user = item
        else:
            self.pending_registration = item

    async def delete(self, registration: PendingRegistration) -> None:
        self.deleted_registration = registration

    async def flush(self) -> None:
        if self.pending_user is not None:
            self.pending_user.id = self.next_id

    async def commit(self) -> None:
        if self.duplicate_on_commit:
            raise IntegrityError("insert", {}, Exception("duplicate"))
        if self.pending_user is not None:
            self.pending_user.id = self.next_id
            self.pending_user.is_active = True
            self.users[self.pending_user.email] = self.pending_user
            self.next_id += 1
            self.pending_user = None
        if self.pending_registration is not None:
            self.pending_registration.id = self.next_id
            self.registrations[self.pending_registration.email] = (
                self.pending_registration
            )
            self.next_id += 1
            self.pending_registration = None
        if self.deleted_registration is not None:
            self.registrations.pop(self.deleted_registration.email, None)
            self.deleted_registration = None

    async def rollback(self) -> None:
        self.pending_user = None
        self.pending_registration = None
        self.deleted_registration = None

    async def refresh(self, user: User) -> None:
        assert user.id is not None

    def begin(self) -> FakeSession:
        return self

    async def __aenter__(self) -> Self:
        await self._lock.acquire()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        try:
            if exc_info[0] is None:
                await self.commit()
            else:
                await self.rollback()
        finally:
            self._lock.release()


class AuthTestState:
    def __init__(self) -> None:
        self.session = FakeSession()
        self.notifier = FakeNotifier()
        self.settings = Settings(
            _env_file=None,
            DATABASE_URL="postgresql+asyncpg://test:test@localhost/test",
            DEBUG=False,
            SMTP_HOST="smtp.example.com",
            SMTP_FROM_EMAIL="noreply@example.com",
            VERIFICATION_CODE_TTL_SECONDS=900,
            VERIFICATION_MAX_ATTEMPTS=3,
            VERIFICATION_RESEND_COOLDOWN_SECONDS=60,
        )


@pytest.fixture
def dependencies() -> AuthTestState:
    return AuthTestState()


@pytest.fixture(autouse=True)
def run_hashing_inline(monkeypatch: pytest.MonkeyPatch) -> None:
    async def execute_inline(function: Any, *args: Any, **kwargs: Any) -> Any:
        return function(*args, **kwargs)

    monkeypatch.setattr(
        "vocabulary_api.modules.auth.service.run_in_threadpool", execute_inline
    )


@pytest_asyncio.fixture
async def client(dependencies: AuthTestState) -> AsyncIterator[httpx.AsyncClient]:
    app = FastAPI()
    app.include_router(router)
    app.add_exception_handler(RequestValidationError, validation_error_handler)

    async def override_session() -> AsyncIterator[FakeSession]:
        yield dependencies.session

    async def override_settings() -> Settings:
        return dependencies.settings

    async def override_notifier() -> FakeNotifier:
        return dependencies.notifier

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_settings] = override_settings
    app.dependency_overrides[get_email_notifier] = override_notifier
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as test_client:
        yield test_client


def registration_payload() -> dict[str, str]:
    return {
        "email": "person@example.com",
        "password": "correct-horse-battery",
        "repeat_password": "correct-horse-battery",
    }


async def test_registration_saves_only_hashes_until_email_is_verified(
    client: httpx.AsyncClient,
    dependencies: AuthTestState,
) -> None:
    response = await client.post("/api/v1/auth/register", json=registration_payload())

    assert response.status_code == 202
    assert response.json() == {"message": "Verification email sent"}
    assert not dependencies.session.users
    pending = dependencies.session.registrations["person@example.com"]
    assert pending.hashed_password != "correct-horse-battery"
    assert pending.verification_code_hash != dependencies.notifier.sent_codes[0][1]
    assert pending.verification_code_hash.startswith("$argon2id$")
    assert "correct-horse-battery" not in response.text
    assert dependencies.notifier.sent_codes[0][0] == "person@example.com"


@pytest.mark.parametrize(
    "payload",
    [
        {
            "email": "invalid",
            "password": "correct-horse-battery",
            "repeat_password": "correct-horse-battery",
        },
        {"email": "person@example.com", "password": "", "repeat_password": ""},
        {
            "email": "person@example.com",
            "password": "short",
            "repeat_password": "short",
        },
        {
            "email": "person@example.com",
            "password": "a" * 129,
            "repeat_password": "a" * 129,
        },
        {
            "email": "person@example.com",
            "password": "correct-horse-battery",
            "repeat_password": "different-password",
        },
    ],
)
async def test_registration_rejects_invalid_payloads(
    client: httpx.AsyncClient,
    payload: dict[str, str],
) -> None:
    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 422
    assert "correct-horse-battery" not in response.text
    assert "different-password" not in response.text


async def test_duplicate_registration_returns_conflict(
    client: httpx.AsyncClient,
) -> None:
    assert (
        await client.post("/api/v1/auth/register", json=registration_payload())
    ).status_code == 202
    response = await client.post("/api/v1/auth/register", json=registration_payload())
    assert response.status_code == 409


async def test_verification_activates_account_and_code_is_single_use(
    client: httpx.AsyncClient,
    dependencies: AuthTestState,
) -> None:
    await client.post("/api/v1/auth/register", json=registration_payload())
    code = dependencies.notifier.sent_codes[-1][1]
    payload = {"email": "person@example.com", "code": code}

    response = await client.post("/api/v1/auth/verify-email", json=payload)
    reused = await client.post("/api/v1/auth/verify-email", json=payload)

    assert response.status_code == 200
    assert response.json() == {"verified": True}
    assert reused.status_code == 400
    assert dependencies.session.users["person@example.com"].is_active is True
    assert "hashed_password" not in response.text


async def test_login_accepts_verified_user_and_rejects_pending_user(
    client: httpx.AsyncClient,
    dependencies: AuthTestState,
) -> None:
    await client.post("/api/v1/auth/register", json=registration_payload())
    pending_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "person@example.com", "password": "correct-horse-battery"},
    )
    code = dependencies.notifier.sent_codes[-1][1]
    await client.post(
        "/api/v1/auth/verify-email",
        json={"email": "person@example.com", "code": code},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "PERSON@example.com", "password": "correct-horse-battery"},
    )

    assert pending_login.status_code == 401
    assert pending_login.json() == {"detail": "Invalid email or password"}
    assert login.status_code == 200
    assert login.json() == {
        "authenticated": True,
        "user": {"id": 2, "email": "person@example.com"},
    }


async def test_login_errors_are_consistent_and_payloads_are_strict(
    client: httpx.AsyncClient,
) -> None:
    invalid = await client.post(
        "/api/v1/auth/login",
        json={"email": "missing@example.com", "password": "wrong-password"},
    )
    malformed = await client.post(
        "/api/v1/auth/login", json={"email": "invalid", "password": ""}
    )

    assert invalid.status_code == 401
    assert invalid.json() == {"detail": "Invalid email or password"}
    assert malformed.status_code == 422
    assert "wrong-password" not in malformed.text


async def test_incorrect_code_increments_attempts_then_locks(
    client: httpx.AsyncClient,
    dependencies: AuthTestState,
) -> None:
    await client.post("/api/v1/auth/register", json=registration_payload())
    sent_code = dependencies.notifier.sent_codes[-1][1]
    wrong_code = "00000000" if sent_code != "00000000" else "00000001"
    invalid_payload = {"email": "person@example.com", "code": wrong_code}

    first = await client.post("/api/v1/auth/verify-email", json=invalid_payload)
    second = await client.post("/api/v1/auth/verify-email", json=invalid_payload)
    third = await client.post("/api/v1/auth/verify-email", json=invalid_payload)
    locked = await client.post("/api/v1/auth/verify-email", json=invalid_payload)

    assert [first.status_code, second.status_code, third.status_code] == [400, 400, 400]
    assert locked.status_code == 429
    assert not dependencies.session.users


async def test_expired_code_cannot_activate_an_account(
    client: httpx.AsyncClient,
    dependencies: AuthTestState,
) -> None:
    await client.post("/api/v1/auth/register", json=registration_payload())
    pending = dependencies.session.registrations["person@example.com"]
    pending.expires_at = datetime.now(UTC) - timedelta(seconds=1)

    response = await client.post(
        "/api/v1/auth/verify-email",
        json={
            "email": "person@example.com",
            "code": dependencies.notifier.sent_codes[-1][1],
        },
    )

    assert response.status_code == 400
    assert not dependencies.session.users
    assert "person@example.com" not in dependencies.session.registrations


async def test_resend_invalidates_previous_code_and_obeys_cooldown(
    client: httpx.AsyncClient,
    dependencies: AuthTestState,
) -> None:
    await client.post("/api/v1/auth/register", json=registration_payload())
    old_code = dependencies.notifier.sent_codes[-1][1]
    throttled = await client.post(
        "/api/v1/auth/resend-verification", json={"email": "person@example.com"}
    )
    dependencies.session.registrations["person@example.com"].last_sent_at -= timedelta(
        seconds=61
    )
    resent = await client.post(
        "/api/v1/auth/resend-verification", json={"email": "person@example.com"}
    )
    new_code = dependencies.notifier.sent_codes[-1][1]
    old_attempt = await client.post(
        "/api/v1/auth/verify-email",
        json={"email": "person@example.com", "code": old_code},
    )
    new_attempt = await client.post(
        "/api/v1/auth/verify-email",
        json={"email": "person@example.com", "code": new_code},
    )

    assert throttled.status_code == 429
    assert resent.status_code == 202
    assert new_code != old_code
    assert old_attempt.status_code == 400
    assert new_attempt.status_code == 200


async def test_resend_for_unknown_email_does_not_reveal_registration_state(
    client: httpx.AsyncClient,
    dependencies: AuthTestState,
) -> None:
    response = await client.post(
        "/api/v1/auth/resend-verification", json={"email": "missing@example.com"}
    )
    assert response.status_code == 202
    assert not dependencies.notifier.sent_codes


async def test_concurrent_verification_creates_one_active_user(
    client: httpx.AsyncClient,
    dependencies: AuthTestState,
) -> None:
    await client.post("/api/v1/auth/register", json=registration_payload())
    code = dependencies.notifier.sent_codes[-1][1]
    payload = {"email": "person@example.com", "code": code}

    first, second = await asyncio.gather(
        client.post("/api/v1/auth/verify-email", json=payload),
        client.post("/api/v1/auth/verify-email", json=payload),
    )

    assert sorted((first.status_code, second.status_code)) == [200, 400]
    assert len(dependencies.session.users) == 1
