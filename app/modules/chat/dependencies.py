"""Scoped-chat service dependency for manager routes."""

from fastapi import Request

from app.core.errors import ServiceUnavailableError
from app.modules.chat.service import ChatService


async def get_chat_service(request: Request) -> ChatService:
    service = getattr(request.app.state, "chat_service", None)
    if not isinstance(service, ChatService):
        raise ServiceUnavailableError
    return service
