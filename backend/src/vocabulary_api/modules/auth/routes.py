from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from vocabulary_api.core.config import Settings
from vocabulary_api.core.dependencies import get_settings
from vocabulary_api.db.runtime import get_session
from vocabulary_api.modules.auth.dependencies import get_email_notifier
from vocabulary_api.modules.auth.schemas import (
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    RegistrationResponse,
    ResendVerificationRequest,
    UserResponse,
    VerificationResponse,
    VerifyEmailRequest,
)
from vocabulary_api.modules.auth.service import (
    AuthService,
    DuplicateEmailError,
    InvalidCredentialsError,
    InvalidVerificationCodeError,
    ResendCooldownError,
    VerificationAttemptsExceededError,
)
from vocabulary_api.modules.notifications.email import (
    NotificationConfigurationError,
    NotificationDeliveryError,
    SMTPEmailNotifier,
)

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])


@router.post(
    "/register",
    response_model=RegistrationResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        409: {"description": "Email already registered"},
        503: {"description": "Email delivery unavailable"},
    },
)
async def register(
    payload: RegisterRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    notifier: Annotated[SMTPEmailNotifier, Depends(get_email_notifier)],
) -> RegistrationResponse:
    try:
        await AuthService(session, notifier, settings).register(
            payload.normalized_email(), payload.password
        )
    except DuplicateEmailError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        ) from None
    except NotificationConfigurationError, NotificationDeliveryError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Verification email could not be sent",
        ) from None

    return RegistrationResponse(message="Verification email sent")


@router.post(
    "/verify-email",
    response_model=VerificationResponse,
    responses={
        400: {"description": "Invalid or expired verification code"},
        409: {"description": "Email already registered"},
        429: {"description": "Verification attempt limit exceeded"},
    },
)
async def verify_email(
    payload: VerifyEmailRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    notifier: Annotated[SMTPEmailNotifier, Depends(get_email_notifier)],
) -> VerificationResponse:
    try:
        await AuthService(session, notifier, settings).verify_email(
            payload.normalized_email(), payload.code
        )
    except InvalidVerificationCodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code",
        ) from None
    except VerificationAttemptsExceededError:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Verification attempt limit exceeded",
        ) from None
    except DuplicateEmailError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        ) from None
    return VerificationResponse(verified=True)


@router.post(
    "/resend-verification",
    response_model=RegistrationResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        429: {"description": "Resend cooldown is active"},
        503: {"description": "Email delivery unavailable"},
    },
)
async def resend_verification(
    payload: ResendVerificationRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    notifier: Annotated[SMTPEmailNotifier, Depends(get_email_notifier)],
) -> RegistrationResponse:
    try:
        await AuthService(session, notifier, settings).resend_verification(
            payload.normalized_email()
        )
    except ResendCooldownError:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Please wait before requesting another verification email",
        ) from None
    except NotificationConfigurationError, NotificationDeliveryError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Verification email could not be sent",
        ) from None
    return RegistrationResponse(
        message="If verification is pending, an email will be sent"
    )


@router.post(
    "/login",
    response_model=LoginResponse,
    responses={401: {"description": "Invalid credentials"}},
)
async def login(
    payload: LoginRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    notifier: Annotated[SMTPEmailNotifier, Depends(get_email_notifier)],
) -> LoginResponse:
    try:
        user = await AuthService(session, notifier, settings).login(
            payload.normalized_email(), payload.password
        )
    except InvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        ) from None

    return LoginResponse(
        authenticated=True,
        user=UserResponse(id=user.id, email=user.email),
    )
