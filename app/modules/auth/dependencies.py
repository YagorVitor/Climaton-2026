"""FastAPI dependencies for bearer authentication and role checks."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.errors import ServiceUnavailableError
from app.modules.auth.errors import ForbiddenError, InvalidSessionError
from app.modules.auth.models import Role, SessionRecord, UserRecord
from app.modules.auth.service import IdentityService

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class AuthenticatedIdentity:
    user: UserRecord
    session: SessionRecord


async def get_identity_service(request: Request) -> IdentityService:
    service = getattr(request.app.state, "identity_service", None)
    if not isinstance(service, IdentityService):
        raise ServiceUnavailableError
    return service


async def current_identity(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    service: Annotated[IdentityService, Depends(get_identity_service)],
) -> AuthenticatedIdentity:
    if credentials is None or credentials.scheme.casefold() != "bearer":
        raise InvalidSessionError
    user, session = await service.authenticate(credentials.credentials)
    return AuthenticatedIdentity(user=user, session=session)


async def current_manager(
    identity: Annotated[AuthenticatedIdentity, Depends(current_identity)],
) -> AuthenticatedIdentity:
    if identity.user.role is not Role.MANAGER:
        raise ForbiddenError
    return identity


async def current_admin(
    identity: Annotated[AuthenticatedIdentity, Depends(current_identity)],
) -> AuthenticatedIdentity:
    if identity.user.role is not Role.ADMIN:
        raise ForbiddenError
    return identity
