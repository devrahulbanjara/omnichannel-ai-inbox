import uuid

from loguru import logger
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.channels.base import DeliveryError
from app.channels.registry import ADAPTERS, reply_window_is_open
from app.core.events import publish_event
from app.core.exceptions import ConflictError
from app.jobs.queue import add_job
from app.models import Conversation, CustomerIdentity, Message, User
from app.models.enums import ConversationOwner, DeliveryStatus, HandoffReason
from app.services.conversation import ConversationService

# The AI had a problem, not the customer. The question still waits for an answer.
UNANSWERED_REASONS = (
    HandoffReason.AI_UNAVAILABLE,
    HandoffReason.REPLY_BLOCKED,
    HandoffReason.TOO_MANY_MESSAGES,
)
FOLLOW_UP_TEMPLATE = "follow_up"
FOLLOW_UP_TEXT = "Namaste {name}, we have an update for you. Please reply to continue."


class MessageService:
    """Message queries, staff and AI replies, and their delivery to the channel."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_for(self, conversation: Conversation) -> list[Message]:
        """Messages in chronological order."""
        result = await self.session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at)
        )
        return list(result)

    async def send_staff_reply(
        self,
        conversation: Conversation,
        user: User,
        text: str,
        idempotency_key: str | None = None,
    ) -> Message:
        """Save the reply for delivery. A repeated idempotency key returns the first message."""
        conversation_id = conversation.id
        if idempotency_key:
            existing = await self._find_by_key(conversation_id, idempotency_key)
            if existing:
                return existing

        conversation_service = ConversationService(self.session)
        if await conversation_service.lock_owner(conversation) != ConversationOwner.STAFF:
            raise ConflictError("The AI is handling this conversation. Assign it to staff first")
        if not reply_window_is_open(
            conversation.channel.type, conversation.last_customer_message_at
        ):
            raise ConflictError("The 24-hour reply window is closed. Send the template instead")
        message = conversation.reply_as_staff(text)
        message.sent_by_user_id = user.id
        message.idempotency_key = idempotency_key
        try:
            await self._save_for_delivery(message)
            await self.session.commit()
        except IntegrityError:
            # The same key arrived twice at the same moment and the other request saved first.
            await self.session.rollback()
            if idempotency_key is None:  # without a key, the failure has another cause
                raise
            existing = await self._find_by_key(conversation_id, idempotency_key)
            if existing is None:
                raise
            return existing
        return message

    async def send_ai_reply(
        self,
        conversation: Conversation,
        question: Message,
        text: str,
        handoff_reason: HandoffReason | None = None,
        order_id: uuid.UUID | None = None,
        cards: list[dict[str, str]] | None = None,
    ) -> Message | None:
        """Save the AI agent's answer to `question` for delivery. With a `handoff_reason`, staff
        own the conversation from now on.

        Returns None and saves nothing if things changed while the agent was thinking: staff took
        over, or a newer message arrived (it has its own job, which reads both messages)."""
        if not await self.is_waiting(conversation, question):
            await self.session.commit()  # nothing changed; releases the lock
            logger.info("AI answer dropped: conversation {} has moved on", conversation.id)
            return None
        message = await self.add_ai_message(
            conversation, text, handoff_reason, order_id, cards=cards
        )
        await self.session.commit()
        return message

    async def is_waiting(self, conversation: Conversation, question: Message) -> bool:
        """True if the AI owns the conversation and `question` is still the newest message.
        Locks the conversation, so this stays true until the next commit."""
        owner = await ConversationService(self.session).lock_owner(conversation)
        newest_id = await self.session.scalar(
            select(Message.id)
            .where(Message.conversation_id == conversation.id, Message.is_automatic.is_(False))
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        return owner == ConversationOwner.AI and newest_id == question.id

    async def add_ai_message(
        self,
        conversation: Conversation,
        text: str,
        handoff_reason: HandoffReason | None = None,
        order_id: uuid.UUID | None = None,
        is_automatic: bool = False,
        cards: list[dict[str, str]] | None = None,
    ) -> Message:
        """Add a message of the AI or of code, whoever owns the chat. The caller commits."""
        message = conversation.reply_as_ai(text)
        message.is_automatic = is_automatic or handoff_reason in UNANSWERED_REASONS
        message.cards = cards or None
        if order_id is not None:
            message.order_id = order_id
            message.buttons = [
                {"title": "Yes, order it", "payload": f"confirm:{order_id}"},
                {"title": "No, thanks", "payload": f"cancel:{order_id}"},
            ]
        if handoff_reason is not None:
            conversation.hand_to_staff(handoff_reason)
            await add_job(
                self.session,
                "summarize_for_staff",
                lock=f"summary:{conversation.id}",
                conversation_id=str(conversation.id),
            )
        await self._save_for_delivery(message)
        return message

    async def send_template(self, conversation: Conversation, user: User) -> Message:
        """The one text a channel allows after its reply window has closed."""
        if (
            await ConversationService(self.session).lock_owner(conversation)
            != ConversationOwner.STAFF
        ):
            raise ConflictError("The AI owns this conversation. Take over before replying")
        text = FOLLOW_UP_TEXT.format(name=conversation.customer_name)
        message = conversation.reply_as_staff(text)
        message.sent_by_user_id = user.id
        message.template = FOLLOW_UP_TEMPLATE
        await self._save_for_delivery(message)
        await self.session.commit()
        return message

    async def deliver(self, message_id: uuid.UUID) -> None:
        """Hand a saved message to its channel. Raises DeliveryError; the message stays queued."""
        message = await self.session.get_one(Message, message_id)
        if message.delivery_status != DeliveryStatus.QUEUED:
            return  # an earlier run of this job already finished
        conversation = await self.session.get_one(Conversation, message.conversation_id)
        identity = await self.session.scalar(
            select(CustomerIdentity).where(
                CustomerIdentity.customer_id == conversation.customer_id,
                CustomerIdentity.channel_id == conversation.channel_id,
            )
        )
        await self.session.commit()  # no open transaction during the network call
        if identity is None:
            raise DeliveryError("This customer has no account on the channel")

        adapter = ADAPTERS[conversation.channel.type]
        external_id = await adapter.send(
            identity.external_user_id,
            message.text,
            idempotency_key=str(message.id),
            buttons=message.buttons or [],
            cards=message.cards or [],
            template=message.template,
        )
        message.external_id = external_id
        message.delivery_status = DeliveryStatus.SENT
        await self._save_delivery_result(message)

    async def remember_maybe_delivered(self, message_id: uuid.UUID) -> None:
        """One try got no answer. A clear failure of a later try does not change that."""
        message = await self.session.get_one(Message, message_id)
        message.maybe_delivered = True
        await self.session.commit()

    async def give_up_delivery(self, message_id: uuid.UUID, error: DeliveryError) -> None:
        message = await self.session.get_one(Message, message_id)
        message.delivery_status = (
            DeliveryStatus.UNKNOWN
            if error.maybe_delivered or message.maybe_delivered
            else DeliveryStatus.FAILED
        )
        message.error = str(error)
        await self._save_delivery_result(message)

    async def _save_for_delivery(self, message: Message) -> None:
        """The message, its delivery job and its event belong to one transaction."""
        self.session.add(message)
        await self.session.flush()  # assigns message.id
        conversation_id = str(message.conversation_id)
        # One lock per conversation: the customer gets the messages in the order they were written.
        await add_job(
            self.session,
            "deliver_message",
            lock=f"deliver:{conversation_id}",
            message_id=str(message.id),
        )
        await publish_event(self.session, "message.created", conversation_id=conversation_id)

    async def _save_delivery_result(self, message: Message) -> None:
        await publish_event(
            self.session, "message.updated", conversation_id=str(message.conversation_id)
        )
        await self.session.commit()

    async def _find_by_key(self, conversation_id: uuid.UUID, key: str) -> Message | None:
        return await self.session.scalar(
            select(Message).where(
                Message.conversation_id == conversation_id, Message.idempotency_key == key
            )
        )
