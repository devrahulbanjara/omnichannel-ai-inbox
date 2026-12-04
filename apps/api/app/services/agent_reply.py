from loguru import logger
from openai.types.chat import ChatCompletionMessageParam
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.loop import Agent
from app.agent.postprocessing.prices import unverified_prices
from app.agent.postprocessing.reply import postprocess_reply
from app.agent.prompts.conversation import conversation_prompt
from app.agent.prompts.system import load_system_prompt
from app.agent.tools.base import ToolContext
from app.llm.client import LLMError
from app.models import Conversation, Message, Organization
from app.models.enums import ConversationOwner, SenderType
from app.services.conversation import ConversationService
from app.services.message import MessageService


class AgentReplyService:
    """Runs the AI agent on a conversation and sends its answer to the customer."""

    def __init__(self, session: AsyncSession, agent: Agent) -> None:
        self.session = session
        self.agent = agent

    async def reply_to(self, conversation: Conversation) -> Message | None:
        """Answer the conversation's last message. Returns None, sending nothing, if the model
        gave no answer, or if the answer states a price found in no tool result or earlier store
        message; that conversation is handed to staff. The customer's message stays saved."""

        org = await self.session.get_one(Organization, conversation.org_id)
        message_service = MessageService(self.session)

        history = await message_service.list_for(conversation)
        system_prompt = await load_system_prompt()
        messages = conversation_prompt(system_prompt, org, history)
        context = ToolContext(session=self.session, org=org)

        try:
            answer = await self.agent.reply(messages, context, system_prompt)
        except LLMError as exc:
            logger.error("No AI reply for conversation {}: {}", conversation.id, exc)
            return None

        reply_text = postprocess_reply(answer)

        if not reply_text:
            logger.warning("Empty answer for conversation {}", conversation.id)
            return None

        sources = self.store_texts(messages, history)
        made_up_prices = unverified_prices(reply_text, sources)
        if made_up_prices:
            logger.warning(
                "AI answer for conversation {} not sent: prices {} are not from the store; "
                "handed to staff",
                conversation.id,
                sorted(made_up_prices),
            )
            conversation_service = ConversationService(self.session)
            await conversation_service.set_owner(conversation, ConversationOwner.STAFF)
            return None

        return await message_service.send_ai_reply(conversation, reply_text)

    @staticmethod
    def store_texts(
        messages: list[ChatCompletionMessageParam], history: list[Message]
    ) -> list[str]:
        """Texts a price in the answer may come from: this turn's tool results and earlier
        staff and AI messages. Customer messages are left out, so a customer cannot set a
        price by writing it."""
        texts = []
        for message in messages:
            if message["role"] == "tool":
                texts.append(str(message["content"]))
        for message in history:
            if message.sender_type != SenderType.CUSTOMER:
                texts.append(message.text)
        return texts
