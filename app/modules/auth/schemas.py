"""Public identity API contracts with PII-safe representations."""

from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)

from app.core.security import normalize_cep, normalize_cpf, normalize_phone
from app.modules.auth.models import Jurisdiction, Role, Sector


def _normalized_required_text(value: str) -> str:
    normalized = " ".join(value.split())
    if not normalized:
        raise ValueError("value cannot be empty")
    return normalized


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    cpf: str = Field(min_length=11, max_length=18)
    email: EmailStr
    phone: str = Field(min_length=10, max_length=20)
    password: SecretStr = Field(min_length=12, max_length=256)
    cep: str = Field(min_length=8, max_length=10)
    sector: Sector

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        return _normalized_required_text(value)

    @field_validator("cpf")
    @classmethod
    def validate_cpf(cls, value: str) -> str:
        return normalize_cpf(value)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        return normalize_phone(value)

    @field_validator("cep")
    @classmethod
    def validate_cep(cls, value: str) -> str:
        return normalize_cep(value)


class LoginRequest(BaseModel):
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=256)


class RefreshRequest(BaseModel):
    refresh_token: SecretStr = Field(min_length=32, max_length=256)


class TokenResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    token_type: str = "bearer"
    access_token: str
    refresh_token: str
    expires_in: int = Field(gt=0)


class UserResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    full_name: str
    email: EmailStr
    phone: str
    sector: Sector
    jurisdiction: Jurisdiction
    jurisdiction_confirmed: bool
    role: Role
    email_verified: bool
    cpf_verification_status: str
    public_service_link_status: str
    created_at: datetime


class RegistrationResponse(BaseModel):
    user: UserResponse


class LoginResponse(BaseModel):
    user: UserResponse
    tokens: TokenResponse


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = Field(default=None, min_length=10, max_length=20)
    cep: str | None = Field(default=None, min_length=8, max_length=10)
    sector: Sector | None = None
    jurisdiction_confirmed: bool | None = None

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str | None) -> str | None:
        return _normalized_required_text(value) if value is not None else None

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        return normalize_phone(value) if value is not None else None

    @field_validator("cep")
    @classmethod
    def validate_cep(cls, value: str | None) -> str | None:
        return normalize_cep(value) if value is not None else None

    @model_validator(mode="after")
    def require_at_least_one_change(self) -> "ProfileUpdateRequest":
        if all(
            getattr(self, field) is None
            for field in (
                "full_name",
                "phone",
                "cep",
                "sector",
                "jurisdiction_confirmed",
            )
        ):
            raise ValueError("at least one profile field must be supplied")
        if self.cep is not None and self.jurisdiction_confirmed is True:
            raise ValueError("a newly resolved jurisdiction must be confirmed separately")
        return self
