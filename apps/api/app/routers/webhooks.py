from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request

from app.channels.signature import is_valid_signature
from app.core.config import settings
from app.core.exceptions import UnauthorizedError
from app.jobs.queue import add_job
from app.models.enums import ChannelType
from app.routers.dependencies import Session
from app.schemas.error import ERROR_RESPONSES
from app.schemas.webhook import (
    RahulChatWebhook,
    RahulCoolGramWebhook,
    WalletWebhook,
    WebhookReceipt,
)
from app.services.webhook import WebhookService

router = APIRouter(prefix="/webhooks", tags=["webhooks"], responses=ERROR_RESPONSES)


class CheckSignature:
    """A dependency that refuses requests not signed with this secret."""

    def __init__(self, secret_setting: str) -> None:
        self.secret_setting = secret_setting

    async def __call__(
        self,
        request: Request,
        x_rahulcoolgram_timestamp: Annotated[str, Header()] = "",
        x_rahulcoolgram_signature: Annotated[str, Header()] = "",
    ) -> None:
        body = await request.body()  # the exact bytes that were signed
        secret = getattr(settings, self.secret_setting)
        if not is_valid_signature(
            secret, x_rahulcoolgram_timestamp, body, x_rahulcoolgram_signature
        ):
            raise UnauthorizedError("Invalid or missing webhook signature")


check_channel = CheckSignature("rahulcoolgram_webhook_secret")
check_wallet = CheckSignature("wallet_webhook_secret")


@router.post("/rahulcoolgram", dependencies=[Depends(check_channel)])
async def receive_rahulcoolgram(body: RahulCoolGramWebhook, session: Session) -> WebhookReceipt:
    """Only saves the event and its job. The worker does the slow part."""
    is_new = await WebhookService(session).receive(ChannelType.RAHULCOOLGRAM, body.to_event())
    return WebhookReceipt(status="saved" if is_new else "duplicate")


@router.post("/rahulchat", dependencies=[Depends(check_channel)])
async def receive_rahulchat(body: RahulChatWebhook, session: Session) -> WebhookReceipt:
    is_new = await WebhookService(session).receive(ChannelType.RAHULCHAT, body.to_event())
    return WebhookReceipt(status="saved" if is_new else "duplicate")


@router.post("/wallet", dependencies=[Depends(check_wallet)])
async def receive_wallet(body: WalletWebhook, session: Session) -> WebhookReceipt:
    """Adds a job that asks the wallet. Repeated callbacks are harmless: the job is too."""
    await add_job(
        session, "check_payment", lock=f"payment:{body.payment_id}", provider_id=body.payment_id
    )
    await session.commit()
    return WebhookReceipt(status="saved")
