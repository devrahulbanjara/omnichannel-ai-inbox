import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import set_committed_value

from app.core.events import publish_event
from app.core.exceptions import ConflictError, NotFoundError
from app.jobs.queue import add_answer_job
from app.models import Channel, Conversation, Customer, Message, Note, Organization, User
from app.models.base import utc_now
from app.models.enums import ConversationOwner, ConversationStatus, SenderType


class ConversationService:
    """Conversation queries, always within one organization."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_recent(self, org: Organization) -> list[Conversation]:
        """Conversations ordered by latest activity."""
        result = await self.session.scalars(
            select(Conversation)
            .where(Conversation.org_id == org.id)
            .order_by(Conversation.last_message_at.desc())
        )
        return list(result)

    async def get(self, org: Organization, conversation_id: uuid.UUID) -> Conversation:
        conversation = await self.session.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id, Conversation.org_id == org.id
            )
        )
        if conversation is None:
            raise NotFoundError("Conversation not found")
        return conversation

    async def mark_read(self, conversation: Conversation) -> Conversation:
        """Mark the conversation as seen and tell every dashboard. Safe to repeat."""
        if conversation.mark_read():
            await self._save(conversation)
        return conversation

    async def lock_owner(self, conversation: Conversation) -> str:
        """Lock the conversation row until the next commit or rollback, and return its current
        owner.

        The owner can change while a reply is being written (the agent takes seconds). Owner
        changes and replies both take this lock, so they run one after the other: a reply checks
        the owner under the lock right before it is saved.
        """
        owner = await self.session.scalar(
            select(Conversation.owner).where(Conversation.id == conversation.id).with_for_update()
        )
        if owner is None:
            raise NotFoundError("Conversation not found")
        set_committed_value(conversation, "owner", owner)  # refresh it without marking a change
        return owner

    async def set_owner(
        self, conversation: Conversation, owner: ConversationOwner, user: User
    ) -> Conversation:
        """Give the conversation to the AI or to staff and tell every dashboard. Safe to repeat.
        The AI answers a message that still waits."""
        current_owner = await self.lock_owner(conversation)
        if current_owner == owner:
            await self.session.commit()  # nothing changed; releases the lock
            return conversation
        conversation.set_owner(owner)
        if owner == ConversationOwner.STAFF:
            conversation.assigned_user_id = user.id
        else:
            await self._answer_waiting_message(conversation)
        return await self._save(conversation)

    async def _answer_waiting_message(self, conversation: Conversation) -> None:
        newest = await self.session.scalar(
            select(Message)
            .where(Message.conversation_id == conversation.id, Message.is_automatic.is_(False))
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        if newest is not None and newest.sender_type == SenderType.CUSTOMER:
            await add_answer_job(self.session, newest)

    async def set_status(
        self, conversation: Conversation, status: ConversationStatus
    ) -> Conversation:
        await self.lock_owner(conversation)
        if status == ConversationStatus.RESOLVED:
            conversation.resolve()
        else:
            conversation.status = status
        return await self._save(conversation)

    async def assign(self, conversation: Conversation, user_id: uuid.UUID | None) -> Conversation:
        if await self.lock_owner(conversation) != ConversationOwner.STAFF:
            raise ConflictError("The AI is handling this conversation. Take it over first")
        if user_id is not None:
            user = await self.session.scalar(
                select(User).where(User.id == user_id, User.org_id == conversation.org_id)
            )
            if user is None:
                raise NotFoundError("Staff member not found")
        conversation.assigned_user_id = user_id
        return await self._save(conversation)

    async def set_labels(self, conversation: Conversation, labels: list[str]) -> Conversation:
        conversation.labels = sorted(set(labels))
        return await self._save(conversation)

    async def list_notes(self, conversation: Conversation) -> list[Note]:
        result = await self.session.scalars(
            select(Note).where(Note.conversation_id == conversation.id).order_by(Note.created_at)
        )
        return list(result)

    async def add_note(self, conversation: Conversation, user: User, text: str) -> Note:
        note = Note(
            org_id=conversation.org_id,
            conversation_id=conversation.id,
            author_id=user.id,
            text=text,
        )
        self.session.add(note)
        await self._save(conversation)
        return note

    async def _save(self, conversation: Conversation) -> Conversation:
        await publish_event(
            self.session, "conversation.updated", conversation_id=str(conversation.id)
        )
        await self.session.commit()
        return conversation

    async def get_or_start(self, customer: Customer, channel: Channel) -> Conversation:
        """The customer's conversation on this channel, created on their first message.
        Its row is locked, so messages arriving together update it one after the other."""
        conversation = await self.session.scalar(
            select(Conversation)
            .where(Conversation.customer_id == customer.id, Conversation.channel_id == channel.id)
            .with_for_update(of=Conversation)
        )
        if conversation is None:
            conversation = Conversation(
                org_id=customer.org_id,
                customer=customer,
                channel=channel,
                last_message_at=utc_now(),
            )
            self.session.add(conversation)
            await self.session.flush()  # assigns conversation.id
        return conversation
