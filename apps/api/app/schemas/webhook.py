from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.channels.base import CustomerRead, CustomerWrote

ShortId = Annotated[str, Field(min_length=1, max_length=100)]
MessageText = Annotated[str, Field(min_length=1, max_length=2000)]


class RahulCoolGramCustomer(BaseModel):
    id: ShortId
    name: Annotated[str, Field(min_length=1, max_length=200)]
    username: Annotated[str, Field(max_length=100)]


class RahulCoolGramMessage(BaseModel):
    type: Literal["message"]
    event_id: ShortId
    message_id: ShortId
    customer: RahulCoolGramCustomer
    text: MessageText
    payload: Annotated[str | None, Field(max_length=200)] = None
    sent_at: datetime

    def to_event(self) -> CustomerWrote:
        return CustomerWrote(
            event_id=self.event_id,
            message_id=self.message_id,
            user_id=self.customer.id,
            name=self.customer.name,
            username=self.customer.username,
            text=self.text,
            payload=self.payload,
        )


class RahulCoolGramRead(BaseModel):
    type: Literal["read"]
    event_id: ShortId
    message_ids: Annotated[list[str], Field(min_length=1, max_length=1000)]

    def to_event(self) -> CustomerRead:
        return CustomerRead(self.event_id, self.message_ids)


RahulCoolGramWebhook = Annotated[
    RahulCoolGramMessage | RahulCoolGramRead, Field(discriminator="type")
]


class RahulChatProfile(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=200)]


class RahulChatText(BaseModel):
    id: ShortId
    body: MessageText
    button: Annotated[str | None, Field(max_length=200)] = None


class RahulChatEntry(BaseModel):
    phone: Annotated[str, Field(alias="from", pattern=r"^9[78]\d{8}$")]
    profile: RahulChatProfile
    msg: RahulChatText


class RahulChatWebhook(BaseModel):
    object: Literal["rahulchat"]
    event_id: ShortId
    entry: RahulChatEntry

    def to_event(self) -> CustomerWrote:
        return CustomerWrote(
            event_id=self.event_id,
            message_id=self.entry.msg.id,
            user_id=self.entry.phone,
            name=self.entry.profile.name,
            phone=self.entry.phone,
            text=self.entry.msg.body,
            payload=self.entry.msg.button,
        )


class WalletWebhook(BaseModel):
    """Only a hint to ask the wallet. Its status is not trusted."""

    event_id: ShortId
    payment_id: ShortId


class WebhookReceipt(BaseModel):
    status: Annotated[
        Literal["saved", "duplicate"],
        Field(description="duplicate = this event_id was already received; nothing changed"),
    ]
