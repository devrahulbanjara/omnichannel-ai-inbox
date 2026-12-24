import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utc_now


class Message(Base):
    """A message in a conversation."""

    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("direction IN ('in', 'out')", name="direction_valid"),
        CheckConstraint("sender_type IN ('customer', 'staff', 'ai')", name="sender_type_valid"),
        CheckConstraint(
            "delivery_status IN ('queued', 'sent', 'read', 'failed', 'unknown')",
            name="delivery_status_valid",
        ),
        # A request resent with the same Idempotency-Key finds the first message.
        UniqueConstraint("conversation_id", "idempotency_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id"), index=True)
    direction: Mapped[str]  # Direction
    sender_type: Mapped[str]  # SenderType
    sent_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))  # staff
    # Written by code, e.g. "payment received". It answers no question: the customer still waits.
    is_automatic: Mapped[bool] = mapped_column(default=False, server_default="false")
    maybe_delivered: Mapped[bool] = mapped_column(default=False, server_default="false")
    text: Mapped[str]
    external_id: Mapped[str | None] = mapped_column(index=True)  # the channel's id for this message
    delivery_status: Mapped[str | None]  # DeliveryStatus; outgoing messages only
    error: Mapped[str | None]  # why delivery failed
    idempotency_key: Mapped[str | None]
    # Outgoing: [{"title": "Yes, order it", "payload": "confirm:<order id>"}]
    buttons: Mapped[list[dict[str, str]] | None] = mapped_column(JSONB(none_as_null=True))
    # Outgoing: [{"title": "Trekker Duffel Bag", "price": "Rs 2,400", "image_url": "http..."}]
    cards: Mapped[list[dict[str, str]] | None] = mapped_column(JSONB(none_as_null=True))
    payload: Mapped[str | None]  # incoming: the payload of the button the customer tapped
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orders.id"))  # shows this offer
    template: Mapped[str | None]  # outgoing: an approved template, allowed after the reply window
    created_at: Mapped[datetime] = mapped_column(default=utc_now, server_default=func.now())
