"""Composition root for the identity module."""

from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.core.security import OpaqueTokenManager, PasswordManager
from app.db.mongodb import Document
from app.integrations.brasil_api.cep import BrasilApiCepProvider
from app.modules.auth.repository import MongoIdentityRepository
from app.modules.auth.service import IdentityService


def build_identity_service(
    settings: Settings, database: AsyncDatabase[Document]
) -> IdentityService:
    return IdentityService(
        repository=MongoIdentityRepository(database),
        cep_provider=BrasilApiCepProvider(
            base_url=settings.brasil_api_base_url,
            timeout_seconds=settings.brasil_api_timeout_seconds,
            max_attempts=settings.brasil_api_max_attempts,
            circuit_failure_threshold=settings.brasil_api_circuit_failure_threshold,
            circuit_recovery_seconds=settings.brasil_api_circuit_recovery_seconds,
        ),
        password_manager=PasswordManager(),
        token_manager=OpaqueTokenManager(settings.auth_token_hmac_key.get_secret_value()),
        cpf_hmac_key=settings.cpf_lookup_hmac_key.get_secret_value(),
        access_token_ttl_seconds=settings.access_token_ttl_seconds,
        refresh_token_ttl_seconds=settings.refresh_token_ttl_seconds,
        max_failed_attempts=settings.auth_max_failed_attempts,
        lockout_seconds=settings.auth_lockout_seconds,
        rate_limit_attempts=settings.auth_rate_limit_attempts,
        rate_limit_window_seconds=settings.auth_rate_limit_window_seconds,
    )
