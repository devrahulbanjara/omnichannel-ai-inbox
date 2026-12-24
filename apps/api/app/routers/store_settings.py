import uuid

from fastapi import APIRouter

from app.models import Organization, QuickReply, StoreInfo
from app.routers.dependencies import CurrentOrg, Session, StoreOwner
from app.schemas.error import ERROR_RESPONSES
from app.schemas.organization import OrganizationRead
from app.schemas.store_settings import (
    AiSwitch,
    QuickReplyRead,
    QuickReplyWrite,
    StoreInfoRead,
    StoreInfoWrite,
)
from app.services.audit import add_audit_entry
from app.services.store_settings import StoreSettingsService

router = APIRouter(prefix="/organization", tags=["settings"], responses=ERROR_RESPONSES)


@router.put("/ai", response_model=OrganizationRead)
async def switch_ai(
    body: AiSwitch, session: Session, org: CurrentOrg, user: StoreOwner
) -> Organization:
    add_audit_entry(session, user, "ai.switch", "store", "on" if body.ai_enabled else "off")
    return await StoreSettingsService(session, org).set_ai_enabled(body.ai_enabled)


@router.get("/info", response_model=list[StoreInfoRead])
async def list_store_info(session: Session, org: CurrentOrg) -> list[StoreInfo]:
    return await StoreSettingsService(session, org).list_info()


@router.put("/info", response_model=StoreInfoRead)
async def save_store_info(
    body: StoreInfoWrite, session: Session, org: CurrentOrg, user: StoreOwner
) -> StoreInfo:
    """Create a topic or replace its text. The agent uses it from the next message on."""
    add_audit_entry(session, user, "store_info.save", body.topic)
    return await StoreSettingsService(session, org).save_info(body.topic, body.text)


@router.delete("/info/{info_id}", status_code=204)
async def delete_store_info(
    info_id: uuid.UUID, session: Session, org: CurrentOrg, user: StoreOwner
) -> None:
    add_audit_entry(session, user, "store_info.delete", str(info_id))
    await StoreSettingsService(session, org).delete_info(info_id)


@router.get("/quick-replies", response_model=list[QuickReplyRead])
async def list_quick_replies(session: Session, org: CurrentOrg) -> list[QuickReply]:
    return await StoreSettingsService(session, org).list_quick_replies()


@router.post("/quick-replies", status_code=201, response_model=QuickReplyRead)
async def add_quick_reply(body: QuickReplyWrite, session: Session, org: CurrentOrg) -> QuickReply:
    return await StoreSettingsService(session, org).add_quick_reply(body.title, body.text)


@router.delete("/quick-replies/{quick_reply_id}", status_code=204)
async def delete_quick_reply(quick_reply_id: uuid.UUID, session: Session, org: CurrentOrg) -> None:
    await StoreSettingsService(session, org).delete_quick_reply(quick_reply_id)
