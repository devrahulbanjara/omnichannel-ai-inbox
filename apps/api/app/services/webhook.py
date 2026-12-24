from dataclasses import asdict

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.channels.base import CustomerRead, CustomerWrote
from app.core.events import publish_event
from app.core.exceptions import NotFoundError
from app.core.tenancy import use_org
from app.jobs.queue import add_answer_job, add_job
from app.models import (
    Channel,
    Conversation,
    Customer,
    CustomerIdentity,
    Message,
    Organization,
    WebhookEvent,
)
from app.models.base import utc_now
from app.models.enums import ChannelType, ConversationOwner, DeliveryStatus, Direction
from app.services.conversation import ConversationService
from app.services.payment import TRANSACTION_CODE


class WebhookService:
    """Turns channel webhooks into customers, conversations and messages."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def receive(self, channel_type: ChannelType, body: CustomerWrote | CustomerRead) -> bool:
        """Save the event and what it means, in one transaction. Returns False if this event_id
        was already received; nothing changes then."""
        channel = await self._channel(channel_type)
        await use_org(self.session, channel.org_id)

        # The unique (channel_id, external_id) key turns a resend into a no-op.
        event_id = await self.session.scalar(
            insert(WebhookEvent)
            .values(
                org_id=channel.org_id,
                channel_id=channel.id,
                external_id=body.event_id,
                payload=asdict(body),
            )
            .on_conflict_do_nothing(index_elements=["channel_id", "external_id"])
            .returning(WebhookEvent.id)
        )
        if event_id is None:
            return False

        if isinstance(body, CustomerWrote):
            await self._save_customer_message(channel, body)
        else:
            await self._mark_messages_read(channel, body)
        await self.session.execute(
            update(WebhookEvent).where(WebhookEvent.id == event_id).values(processed_at=utc_now())
        )
        await self.session.commit()
        return True

    async def _save_customer_message(self, channel: Channel, body: CustomerWrote) -> None:
        customer = await self._get_or_create_customer(channel, body)
        conversation = await ConversationService(self.session).get_or_start(customer, channel)
        message = conversation.receive_from_customer(body.text, body.message_id, body.payload)
        self.session.add(message)
        await self.session.flush()  # assigns message.id

        org = await self.session.get_one(Organization, channel.org_id)
        if TRANSACTION_CODE.search(body.text) is not None:
            await add_job(
                self.session,
                "receive_transfer_code",
                lock=f"code:{conversation.id}",
                message_id=str(message.id),
            )
        elif conversation.owner == ConversationOwner.AI and org.ai_enabled:
            await add_answer_job(self.session, message)
        await publish_event(self.session, "message.created", conversation_id=str(conversation.id))

    async def _mark_messages_read(self, channel: Channel, body: CustomerRead) -> None:
        result = await self.session.scalars(
            select(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(
                Conversation.channel_id == channel.id,
                Message.external_id.in_(body.message_ids),
                Message.direction == Direction.OUT,
            )
        )
        messages = list(result)
        if not messages:
            # Read before we saved the channel's message id. The error makes the channel resend.
            raise NotFoundError("These messages are not known yet")

        conversation_ids = set()
        for message in messages:
            message.delivery_status = DeliveryStatus.READ
            conversation_ids.add(str(message.conversation_id))
        for conversation_id in conversation_ids:
            await publish_event(self.session, "message.updated", conversation_id=conversation_id)

    async def _channel(self, channel_type: ChannelType) -> Channel:
        # The simulator has a single store account, so there is one channel of each type.
        channel = await self.session.scalar(
            select(Channel).where(Channel.type == channel_type).order_by(Channel.created_at)
        )
        if channel is None:
            raise NotFoundError(f"No {channel_type} channel exists. Run the seed script")
        return channel

    async def _get_or_create_customer(self, channel: Channel, body: CustomerWrote) -> Customer:
        identity = await self.session.scalar(
            select(CustomerIdentity).where(
                CustomerIdentity.channel_id == channel.id,
                CustomerIdentity.external_user_id == body.user_id,
            )
        )
        if identity is not None:
            return await self.session.get_one(Customer, identity.customer_id)

        customer = Customer(org_id=channel.org_id, name=body.name, phone=body.phone)
        self.session.add(customer)
        await self.session.flush()  # assigns customer.id
        self.session.add(
            CustomerIdentity(
                org_id=channel.org_id,
                customer_id=customer.id,
                channel_id=channel.id,
                external_user_id=body.user_id,
                username=body.username,
            )
        )
        return customer
