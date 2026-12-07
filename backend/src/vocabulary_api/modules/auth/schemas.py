from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StrictStr, model_validator

Password = Annotated[StrictStr, Field(min_length=12, max_length=128)]


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: Password
    repeat_password: Password

    @model_validator(mode="after")
    def passwords_match(self) -> RegisterRequest:
        if self.password != self.repeat_password:
            raise ValueError("passwords do not match")
        return self

    def normalized_email(self) -> str:
        return str(self.email).strip().lower()


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: Annotated[StrictStr, Field(min_length=1, max_length=128)]

    def normalized_email(self) -> str:
        return str(self.email).strip().lower()


class UserResponse(BaseModel):
    id: int
    email: EmailStr


class LoginResponse(BaseModel):
    authenticated: bool
    user: UserResponse


class RegistrationResponse(BaseModel):
    message: str


class VerifyEmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    code: Annotated[StrictStr, Field(pattern=r"^\d{8}$")]

    def normalized_email(self) -> str:
        return str(self.email).strip().lower()


class ResendVerificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr

    def normalized_email(self) -> str:
        return str(self.email).strip().lower()


class VerificationResponse(BaseModel):
    verified: bool
