import re
import time
import uuid

from langfuse import propagate_attributes
from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.loop import STAFF_WILL_REPLY, Agent, AgentReply
from app.agent.prompts.conversation import BuiltPrompt, ConversationContext, conversation_prompt
from app.agent.prompts.system import load_system_prompt
from app.agent.tools.base import ToolContext
from app.core.exceptions import ConflictError
from app.core.logging import current_request_id
from app.llm.base import LLMError
from app.llm.recording import RunRecorder, current_run
from app.llm.tracing import tracing
from app.models import AiRun, Conversation, Message, Organization, StoreInfo
from app.models.enums import ConversationOwner, HandoffReason, RunOutcome, SenderType
from app.services.ai_run import AiRunService
from app.services.checkout import CheckoutService
from app.services.customer_memory import CustomerMemoryService
from app.services.message import MessageService
from app.services.order import OrderService
from app.services.order_texts import NOT_PLACED_YET
from app.services.product import ProductService
from app.services.summary import messages_after

ASKS_FOR_PHOTOS = re.compile(r"photo|foto|picture|\bpics?\b|image|tas[bv]ir|फोटो|तस्[बव]ि?र", re.I)


class AgentReplyService:
    """Runs the AI agent on a conversation."""

    def __init__(self, session: AsyncSession, agent: Agent) -> None:
        self.session = session
        self.agent = agent

    async def answer(self, message_id: uuid.UUID) -> Message | None:
        """Answer a customer's message. Returns None if it needs no answer from the AI.
        If the agent cannot answer, the customer is told and staff own the conversation."""
        question = await self.session.get_one(Message, message_id)
        conversation = await self.session.get_one(Conversation, question.conversation_id)
        org = await self.session.get_one(Organization, conversation.org_id)
        if conversation.owner != ConversationOwner.AI or not org.ai_enabled:
            return None

        message_service = MessageService(self.session)
        history = await message_service.list_for(conversation)
        while history[-1].is_automatic:
            history.pop()
        if history[-1].id != question.id:
            return None  # already answered, or a newer message will be answered instead

        started = time.monotonic()
        recorder = RunRecorder()
        token = current_run.set(recorder)
        try:
            checkout = CheckoutService(self.session)
            handled = await checkout.handle(org, conversation, history)
            prompt_tokens: dict[str, int] = {}
            prompt_version = 0
            if handled is not None:
                reply, message = handled
            else:
                reply, prompt, prompt_version = await self._run_agent(org, conversation, history)
                prompt_tokens = prompt.tokens
                if reply.order_id is None and reply.handoff_reason is None:
                    reply.order_id = await checkout.accepted_offer(history)
                    if reply.order_id is not None:
                        reply.text = f"{reply.text}\n\n{NOT_PLACED_YET}"
                message = await message_service.send_ai_reply(
                    conversation,
                    question,
                    reply.text,
                    reply.handoff_reason,
                    reply.order_id,
                    await self._product_cards(org, reply, history),
                )
        finally:
            current_run.reset(token)

        run = AiRun(
            org_id=org.id,
            conversation_id=conversation.id,
            question_id=question.id,
            reply_id=message.id if message is not None else None,
            outcome=self._outcome(reply, message),
            handoff_reason=reply.handoff_reason,
            prompt_version=prompt_version,
            context_tokens=prompt_tokens,
            duration_ms=round((time.monotonic() - started) * 1000),
            request_id=current_request_id.get(),
        )
        await AiRunService(self.session).save(run, recorder)
        return message

    async def suggest(self, conversation: Conversation) -> str:
        """A draft for staff. Nothing is sent."""
        history = await MessageService(self.session).list_for(conversation)
        # "Staff will reply" is not an answer either.
        while history and (history[-1].is_automatic or history[-1].text == STAFF_WILL_REPLY):
            history.pop()
        if not history or history[-1].sender_type != SenderType.CUSTOMER:
            raise ConflictError("The last customer message is already answered")
        org = await self.session.get_one(Organization, conversation.org_id)

        reply, _prompt, _version = await self._run_agent(org, conversation, history, is_draft=True)
        if reply.handoff_reason is not None:
            raise ConflictError("The AI has no suggestion for this message")
        return reply.text

    async def leave_to_staff(self, message_id: uuid.UUID) -> Message | None:
        """Tell the customer that staff will reply, without running the agent."""
        question = await self.session.get_one(Message, message_id)
        conversation = await self.session.get_one(Conversation, question.conversation_id)
        return await MessageService(self.session).send_ai_reply(
            conversation, question, STAFF_WILL_REPLY, HandoffReason.AI_UNAVAILABLE
        )

    async def _run_agent(
        self,
        org: Organization,
        conversation: Conversation,
        history: list[Message],
        is_draft: bool = False,
    ) -> tuple[AgentReply, BuiltPrompt, int]:
        context = ConversationContext(
            org=org,
            messages=messages_after(history, conversation.summary_until),
            store_info=await self._store_info(org),
            customer_facts=await CustomerMemoryService(self.session).list_for(
                conversation.customer_id
            ),
            summary=conversation.summary,
            delivery=await OrderService(self.session).delivery_text(org),
        )
        await self.session.commit()  # no open transaction while the model thinks

        system_prompt = await load_system_prompt()
        prompt = conversation_prompt(system_prompt, context)
        tool_context = ToolContext(
            session=self.session,
            org=org,
            conversation_id=conversation.id,
            customer_id=conversation.customer_id,
            question_id=history[-1].id,
            store_info=prompt.store_info,
            customer_words=self._customer_words(history),
            order_in_progress=self._order_in_progress(history),
            is_draft=is_draft,
        )
        # One Langfuse trace per reply; a session groups the replies of one conversation.
        with (
            tracing.start_as_current_observation(
                name="answer-customer", as_type="agent", input=history[-1].text
            ) as trace,
            propagate_attributes(
                session_id=str(conversation.id), user_id=str(conversation.customer_id)
            ),
        ):
            try:
                reply = await self.agent.reply(prompt.messages, tool_context, system_prompt)
            except LLMError as exc:
                logger.error("No model could answer in conversation {}: {}", conversation.id, exc)
                reply = AgentReply(STAFF_WILL_REPLY, HandoffReason.AI_UNAVAILABLE)
            trace.update(output=reply.text, metadata={"handoff_reason": reply.handoff_reason})
        return reply, prompt, system_prompt.version

    async def _product_cards(
        self, org: Organization, reply: AgentReply, history: list[Message]
    ) -> list[dict[str, str]]:
        """Photos of the products the reply names. A product is shown once, or again when the
        customer asks for photos."""
        if reply.handoff_reason is not None or reply.order_id is not None:
            return []
        shown_titles = set()
        if ASKS_FOR_PHOTOS.search(history[-1].text) is None:
            for message in history:
                for card in message.cards or []:
                    shown_titles.add(card["title"])
        return await ProductService(self.session).cards_for(org, reply.text, shown_titles)

    async def _store_info(self, org: Organization) -> list[StoreInfo]:
        result = await self.session.scalars(
            select(StoreInfo).where(StoreInfo.org_id == org.id).order_by(StoreInfo.topic)
        )
        return list(result)

    @staticmethod
    def _customer_words(history: list[Message]) -> str:
        texts = []
        for message in history:
            if message.sender_type == SenderType.CUSTOMER:
                texts.append(message.text)
        return "\n".join(texts)

    @staticmethod
    def _order_in_progress(history: list[Message]) -> bool:
        """The AI's last message asked for order details, or shows an offer."""
        for message in reversed(history):
            if message.sender_type == SenderType.AI:
                asks = re.search(r"phone|address|thegana|payment|ठेगाना|फोन", message.text, re.I)
                return asks is not None or message.order_id is not None
        return False

    @staticmethod
    def _outcome(reply: AgentReply, message: Message | None) -> RunOutcome:
        if message is None:
            return RunOutcome.DROPPED
        if reply.handoff_reason is not None:
            return RunOutcome.HANDED_OFF
        if reply.from_shortcut:
            return RunOutcome.SHORTCUT
        return RunOutcome.ANSWERED
