import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class OrganizationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    ai_enabled: Annotated[bool, Field(description="False: the AI answers no conversation")]
