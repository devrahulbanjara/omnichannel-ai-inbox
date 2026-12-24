import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.channels.registry import reply_window_is_open
from app.models.enums import (
    ConversationOwner,
    ConversationStatus,
    CustomerFactKind,
    HandoffReason,
)


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_name: Annotated[str, Field(description="The customer's display name on their channel")]
    channel: Annotated[
        str,
        Field(
            validation_alias="channel_type",
            description="The app the customer wrote from, e.g. rahulcoolgram",
        ),
    ]
    status: ConversationStatus
    last_message_at: Annotated[
        datetime,
        Field(description="When the latest message was sent (UTC). The inbox sorts by this"),
    ]
    last_message_text: Annotated[
        str | None, Field(description="Text of the latest message, for the preview line")
    ]
    unread_count: Annotated[
        int, Field(description="Customer messages no staff member has seen yet")
    ]
    owner: Annotated[
        ConversationOwner,
        Field(description="Who answers the customer: the AI agent or staff. Only the owner sends"),
    ]
    handoff_reason: Annotated[
        HandoffReason | None,
        Field(description="Why the AI gave the chat to staff; null when nothing waits for staff"),
    ]
    last_customer_message_at: datetime | None
    customer_phone: str | None
    assigned_user_id: uuid.UUID | None
    labels: list[str]
    staff_summary: Annotated[
        str | None, Field(description="The AI's summary, written when it handed the chat over")
    ]

    @computed_field(description="False: the channel accepts only a template now")
    @property
    def reply_window_open(self) -> bool:
        return reply_window_is_open(self.channel, self.last_customer_message_at)


class StatusChange(BaseModel):
    status: ConversationStatus


class LabelsChange(BaseModel):
    labels: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=30)]], Field(max_length=10)
    ]


class NoteWrite(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=2000)]


class NoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    author_id: uuid.UUID | None
    text: str
    created_at: datetime


class CustomerFactRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: CustomerFactKind
    value: str
    updated_at: datetime


class SameCustomerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    phone: str | None


class MergeCustomers(BaseModel):
    other_customer_id: uuid.UUID


class Suggestion(BaseModel):
    text: str


class AssigneeChange(BaseModel):
    user_id: Annotated[uuid.UUID | None, Field(description="Null: nobody")]


class OwnerChange(BaseModel):
    owner: Annotated[ConversationOwner, Field(description="The new owner of the conversation")]
