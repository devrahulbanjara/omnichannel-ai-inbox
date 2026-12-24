from datetime import date
from typing import Annotated

from pydantic import BaseModel, Field


class DayCount(BaseModel):
    day: date
    count: int


class NameCount(BaseModel):
    name: str
    count: int


class Analytics(BaseModel):
    customer_messages: int
    ai_messages: int
    staff_messages: int
    median_reply_seconds: Annotated[
        float | None, Field(description="From a customer's message to the next answer")
    ]
    ai_runs: int
    handoffs: Annotated[int, Field(description="AI runs that ended with staff")]
    tokens: Annotated[int, Field(description="Input and output tokens of all AI runs")]
    orders: Annotated[int, Field(description="Placed and not cancelled")]
    sales: Annotated[int, Field(description="NPR, of those orders")]
    messages_per_day: Annotated[list[DayCount], Field(description="Customer messages, Nepal time")]
    handoff_reasons: list[NameCount]
