import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, utc_now
from app.models.channel import Channel
from app.models.customer import Customer
from app.models.enums import (
    ConversationOwner,
    ConversationStatus,
    DeliveryStatus,
    Direction,
    HandoffReason,
    SenderType,
)
from app.models.message import Message


class Conversation(Base):
    """One thread between a customer and the store, on one channel."""

    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'resolved')", name="status_valid"),
        CheckConstraint("owner IN ('ai', 'staff')", name="owner_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    channel_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("channels.id"), index=True)
    status: Mapped[str] = mapped_column(default=ConversationStatus.OPEN)
    owner: Mapped[str] = mapped_column(  # ConversationOwner
        default=ConversationOwner.AI, server_default=ConversationOwner.AI
    )
    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    handoff_reason: Mapped[str | None]  # HandoffReason; set while staff should look at it
    labels: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, server_default="{}")
    # Summary of the messages up to and including summary_until.
    summary: Mapped[str | None]
    summary_until: Mapped[datetime | None]
    staff_summary: Mapped[str | None]  # written when the AI hands the chat over
    last_customer_message_at: Mapped[datetime | None]
    last_message_at: Mapped[datetime] = mapped_column(index=True)
    last_message_text: Mapped[str | None]  # shown as the preview line in the inbox list
    # Customer messages no staff member has seen yet. Shared by all staff of the store.
    unread_count: Mapped[int] = mapped_column(default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(default=utc_now, server_default=func.now())

    # Eager JOINs: every conversation listing displays the customer name and channel.
    customer: Mapped[Customer] = relationship(lazy="joined")
    channel: Mapped[Channel] = relationship(lazy="joined")

    @property
    def customer_name(self) -> str:
        return self.customer.name

    @property
    def customer_phone(self) -> str | None:
        return self.customer.phone

    @property
    def channel_type(self) -> str:
        return self.channel.type

    def receive_from_customer(
        self, text: str, external_id: str, payload: str | None = None
    ) -> Message:
        """Create an incoming customer message. Not persisted; the caller adds it to the session."""
        message = self._add_message(text, Direction.IN, SenderType.CUSTOMER)
        message.external_id = external_id
        message.payload = payload
        self.last_customer_message_at = message.created_at
        self.unread_count += 1
        if self.status == ConversationStatus.RESOLVED:
            self.status = ConversationStatus.OPEN
            self.owner = ConversationOwner.AI
        return message

    def hand_to_staff(self, reason: HandoffReason) -> None:
        self.owner = ConversationOwner.STAFF
        self.handoff_reason = reason

    def set_owner(self, owner: ConversationOwner) -> None:
        self.owner = owner
        self.handoff_reason = None
        if owner == ConversationOwner.AI:
            self.assigned_user_id = None

    def resolve(self) -> None:
        """The matter is closed. The customer's next message opens it again, with the AI."""
        self.status = ConversationStatus.RESOLVED
        self.handoff_reason = None

    def mark_read(self) -> bool:
        """Mark every message as seen. Returns False if nothing was unread."""
        if self.unread_count == 0:
            return False
        self.unread_count = 0
        return True

    def reply_as_staff(self, text: str) -> Message:
        """Create an outgoing staff message, queued for delivery. Not persisted."""
        message = self._add_message(text, Direction.OUT, SenderType.STAFF)
        message.delivery_status = DeliveryStatus.QUEUED
        return message

    def reply_as_ai(self, text: str) -> Message:
        """Create an outgoing AI agent message, queued for delivery. Not persisted."""
        message = self._add_message(text, Direction.OUT, SenderType.AI)
        message.delivery_status = DeliveryStatus.QUEUED
        return message

    def _add_message(self, text: str, direction: Direction, sender_type: SenderType) -> Message:
        message = Message(
            org_id=self.org_id,
            conversation_id=self.id,
            direction=direction,
            sender_type=sender_type,
            text=text,
            created_at=utc_now(),
        )
        self.last_message_at = message.created_at
        self.last_message_text = text
        return message
