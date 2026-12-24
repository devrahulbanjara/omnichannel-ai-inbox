from typing import Annotated

from fastapi import APIRouter, Cookie, Response
from sqlalchemy import select

from app.core.config import settings
from app.models import AuditEntry, User
from app.routers.dependencies import SESSION_COOKIE, CurrentUser, Session, StoreOwner
from app.schemas.auth import AuditEntryRead, Login, UserRead
from app.schemas.error import ERROR_RESPONSES
from app.services.auth import SESSION_DAYS, AuthService

router = APIRouter(tags=["login"], responses=ERROR_RESPONSES)


@router.post("/auth/login", response_model=UserRead)
async def login(body: Login, response: Response, session: Session) -> User:
    user, token = await AuthService(session).login(body.email, body.password)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_DAYS * 24 * 3600,
        httponly=True,  # JavaScript cannot read it
        secure=settings.secure_cookies,
        samesite="lax",
    )
    return user


@router.post("/auth/logout", status_code=204)
async def logout(
    response: Response, session: Session, inbox_session: Annotated[str, Cookie()] = ""
) -> None:
    await AuthService(session).logout(inbox_session)
    response.delete_cookie(SESSION_COOKIE)


@router.get("/auth/me", response_model=UserRead)
async def who_am_i(user: CurrentUser) -> User:
    return user


@router.get("/team", response_model=list[UserRead])
async def list_team(session: Session, user: CurrentUser) -> list[User]:
    result = await session.scalars(
        select(User).where(User.org_id == user.org_id).order_by(User.name)
    )
    return list(result)


@router.get("/audit-log", response_model=list[AuditEntryRead])
async def read_audit_log(session: Session, user: StoreOwner) -> list[AuditEntry]:
    """The newest 200 changes made by staff."""
    result = await session.scalars(
        select(AuditEntry)
        .where(AuditEntry.org_id == user.org_id)
        .order_by(AuditEntry.created_at.desc())
        .limit(200)
    )
    return list(result)
