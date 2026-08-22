"""Internal identity records independent from MongoDB documents."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Role(StrEnum):
    MANAGER = "MANAGER"
    ADMIN = "ADMIN"


class Sector(StrEnum):
    HEALTH = "saude"
    FINANCE = "financas"
    ENVIRONMENT = "meio_ambiente"
    CIVIL_DEFENSE = "defesa_civil"
    INFRASTRUCTURE = "infraestrutura"


SECTOR_CATALOG_VERSION = "2026-08-21-v1"


class Jurisdiction(BaseModel):
    model_config = ConfigDict(frozen=True)

    cep: str
    city: str
    state: str


class UserRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    full_name: str
    email: str
    normalized_email: str
    phone: str
    password_hash: str
    cpf_lookup_hash: str
    sector: Sector
    sector_catalog_version: str
    jurisdiction: Jurisdiction
    jurisdiction_confirmed: bool
    role: Role
    email_verified: bool
    cpf_verification_status: str
    public_service_link_status: str
    failed_login_attempts: int = Field(ge=0)
    locked_until: datetime | None
    active: bool
    created_at: datetime
    updated_at: datetime


class NewUserRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    full_name: str
    email: str
    normalized_email: str
    phone: str
    password_hash: str
    cpf_lookup_hash: str
    sector: Sector
    sector_catalog_version: str
    jurisdiction: Jurisdiction
    jurisdiction_confirmed: bool = False
    role: Role = Role.MANAGER
    email_verified: bool = False
    cpf_verification_status: str = "LOCAL_ONLY"
    public_service_link_status: str = "PENDING"
    created_at: datetime


class SessionRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    user_id: str
    access_token_hash: str
    refresh_token_hash: str
    access_expires_at: datetime
    refresh_expires_at: datetime
    revoked_at: datetime | None
    created_at: datetime
    rotated_at: datetime | None = None


class NewSessionRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    user_id: str
    access_token_hash: str
    refresh_token_hash: str
    access_expires_at: datetime
    refresh_expires_at: datetime
    created_at: datetime
