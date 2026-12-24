import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import OrderStatus, PaymentMethod, PaymentStatus


class OrderItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str
    quantity: int
    unit_price: int


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: PaymentStatus
    amount: int
    transaction_code: Annotated[
        str | None, Field(description="Sent by the customer; staff compare it with the wallet")
    ]
    paid_at: datetime | None


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    number: int
    conversation_id: uuid.UUID
    customer_name: str
    status: OrderStatus
    items: list[OrderItemRead]
    subtotal: int
    delivery_fee: int
    total: int
    payment_method: PaymentMethod
    payment: Annotated[PaymentRead | None, Field(description="Null for cash on delivery")]
    recipient: str
    phone: str
    city: str
    address: str
    placed_at: datetime


class OrderStatusChange(BaseModel):
    status: Annotated[OrderStatus, Field(description="The next status, or cancelled")]


class ReceiptDecision(BaseModel):
    approved: Annotated[bool, Field(description="True: the money arrived. False cancels the order")]
