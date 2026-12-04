import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.loop import Agent, get_agent
from app.core.config import settings
from app.core.database import get_session
from app.core.exceptions import UnauthorizedError
from app.models.enums import ConversationOwner
from app.schemas.error import ERROR_RESPONSES
from app.schemas.webhook import RahulCoolGramWebhook, WebhookReceipt
from app.services.agent_reply import AgentReplyService
from app.services.webhook import WebhookService

router = APIRouter(prefix="/webhooks", tags=["webhooks"], responses=ERROR_RESPONSES)


def check_rahulcoolgram_key(
    x_rahulcoolgram_key: Annotated[str, Header()] = "",
) -> None:
    # compare_digest takes the same time for any wrong key, so timing reveals nothing. It gets
    # bytes: with str it raises TypeError for a header with non-ASCII characters.
    sent_key = x_rahulcoolgram_key.encode()
    expected_key = settings.rahulcoolgram_api_key.encode()
    if not sent_key or not hmac.compare_digest(sent_key, expected_key):
        raise UnauthorizedError("Invalid or missing X-RahulCoolGram-Key")


@router.post("/rahulcoolgram", dependencies=[Depends(check_rahulcoolgram_key)])
async def receive_rahulcoolgram(
    body: RahulCoolGramWebhook,
    session: Annotated[AsyncSession, Depends(get_session)],
    agent: Annotated[Agent, Depends(get_agent)],
) -> WebhookReceipt:
    webhook_service = WebhookService(session)
    conversation = await webhook_service.receive_rahulcoolgram(body)
    if conversation is None:
        return WebhookReceipt(status="duplicate")

    if conversation.owner != ConversationOwner.AI:
        return WebhookReceipt(status="saved")  # staff answers this conversation

    # The agent runs inside the request, so RahulCoolGram waits for the model's answer.
    agent_reply_service = AgentReplyService(session, agent)
    await agent_reply_service.reply_to(conversation)
    return WebhookReceipt(status="saved")
