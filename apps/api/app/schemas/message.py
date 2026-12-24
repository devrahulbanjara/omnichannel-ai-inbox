import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import DeliveryStatus, Direction, SenderType


class ProductCard(BaseModel):
    title: str
    price: str
    image_url: str


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: Annotated[
        uuid.UUID, Field(description="The conversation this message belongs to")
    ]
    direction: Annotated[
        Direction, Field(description="in = from the customer, out = to the customer")
    ]
    sender_type: Annotated[
        SenderType,
        Field(description="customer = the customer, staff = a store employee, ai = the AI agent"),
    ]
    sent_by_user_id: Annotated[uuid.UUID | None, Field(description="Staff messages only")]
    text: str
    delivery_status: Annotated[
        DeliveryStatus | None,
        Field(description="Outgoing messages only: queued, sent, read, failed or unknown"),
    ]
    cards: Annotated[list[ProductCard] | None, Field(description="Products shown with a photo")]
    error: Annotated[str | None, Field(description="Why delivery failed")]
    created_at: Annotated[datetime, Field(description="When the message was sent (UTC)")]


class MessageCreate(BaseModel):
    """Staff reply body. All other message fields are set by the server."""

    text: Annotated[str, Field(min_length=1, max_length=1000, description="The channel's limit")]
