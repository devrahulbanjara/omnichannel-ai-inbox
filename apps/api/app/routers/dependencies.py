import uuid
from typing import Annotated

from fastapi import Cookie, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_session
from app.core.exceptions import ForbiddenError
from app.core.tenancy import use_org
from app.models import Conversation, Organization, User
from app.models.enums import UserRole
from app.services.auth import AuthService
from app.services.conversation import ConversationService

SESSION_COOKIE = "inbox_session"

Session = Annotated[AsyncSession, Depends(get_session)]


async def current_user(
    request: Request,
    session: Session,
    inbox_session: Annotated[str, Cookie()] = "",
) -> User:
    """The logged-in staff member. From here on the session sees only their store."""
    # Another website must not use this browser's cookie to change something.
    origin = request.headers.get("Origin")
    if request.method != "GET" and origin is not None and origin not in settings.cors_origins:
        raise ForbiddenError("Requests from this website are not allowed")
    user = await AuthService(session).user_of(inbox_session)
    await use_org(session, user.org_id)
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def owner_only(user: CurrentUser) -> User:
    if user.role != UserRole.OWNER:
        raise ForbiddenError("Only the store owner can do this")
    return user


StoreOwner = Annotated[User, Depends(owner_only)]


async def current_org(session: Session, user: CurrentUser) -> Organization:
    return await session.get_one(Organization, user.org_id)


CurrentOrg = Annotated[Organization, Depends(current_org)]


async def conversation_from_path(
    conversation_id: uuid.UUID, session: Session, org: CurrentOrg
) -> Conversation:
    """404 if the conversation belongs to another store."""
    return await ConversationService(session).get(org, conversation_id)


CurrentConversation = Annotated[Conversation, Depends(conversation_from_path)]
