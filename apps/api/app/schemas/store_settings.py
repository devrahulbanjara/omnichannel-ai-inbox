import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class AiSwitch(BaseModel):
    ai_enabled: Annotated[bool, Field(description="False: the AI answers no conversation")]


class StoreInfoWrite(BaseModel):
    topic: Annotated[str, Field(min_length=1, max_length=60)]
    text: Annotated[str, Field(min_length=1, max_length=1000)]


class StoreInfoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    topic: str
    text: str


class QuickReplyWrite(BaseModel):
    title: Annotated[str, Field(min_length=1, max_length=60)]
    text: Annotated[str, Field(min_length=1, max_length=1000)]


class QuickReplyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    text: str
