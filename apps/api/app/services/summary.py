from datetime import datetime

from openai.types.chat import ChatCompletionMessageParam
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.prompts.conversation import RECENT_MESSAGES_TOKENS, estimate_tokens, newest_that_fit
from app.agent.prompts.summary import SUMMARY
from app.core.events import publish_event
from app.llm.base import LLM
from app.models import Conversation, Message
from app.services.message import MessageService


class SummaryService:
    """Shortens a chat: older messages for the agent, or everything for staff."""

    def __init__(self, session: AsyncSession, llm: LLM) -> None:
        self.session = session
        self.llm = llm

    async def shorten_history(self, conversation: Conversation) -> bool:
        """When the messages after the last summary are too long, move the older ones into the
        summary. Returns False if there was nothing to do."""
        history = await MessageService(self.session).list_for(conversation)
        messages = messages_after(history, conversation.summary_until)
        tokens = 0
        for message in messages:
            tokens += estimate_tokens(message.text)
        if tokens <= RECENT_MESSAGES_TOKENS:
            return False

        recent = newest_that_fit(messages, RECENT_MESSAGES_TOKENS // 2)
        older = messages[: len(messages) - len(recent)]
        old_summary = conversation.summary
        await self.session.commit()  # no open transaction while the model works

        summary = await self._summarize(older, old_summary)
        conversation.summary = summary
        conversation.summary_until = older[-1].created_at
        await self.session.commit()
        return True

    async def summarize_for_staff(self, conversation: Conversation) -> None:
        history = await MessageService(self.session).list_for(conversation)
        messages = newest_that_fit(
            messages_after(history, conversation.summary_until), RECENT_MESSAGES_TOKENS * 2
        )
        old_summary = conversation.summary
        await self.session.commit()

        conversation.staff_summary = await self._summarize(messages, old_summary)
        await publish_event(
            self.session, "conversation.updated", conversation_id=str(conversation.id)
        )
        await self.session.commit()

    async def _summarize(self, messages: list[Message], old_summary: str | None) -> str:
        lines = []
        if old_summary:
            lines.append(f"Summary of the chat before: {old_summary}")
        for message in messages:
            lines.append(f"{message.sender_type}: {message.text}")
        prompt: list[ChatCompletionMessageParam] = [
            {"role": "system", "content": SUMMARY},
            {"role": "user", "content": "\n".join(lines)},
        ]
        result = await self.llm.generate(prompt)
        return (result.text or "").strip() or (old_summary or "")


def messages_after(messages: list[Message], moment: datetime | None) -> list[Message]:
    if moment is None:
        return messages
    result = []
    for message in messages:
        if message.created_at > moment:
            result.append(message)
    return result
