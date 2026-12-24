import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import HandoffReason, RunOutcome, RunStepKind


class AiRunStepRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    position: int
    kind: RunStepKind
    name: Annotated[str, Field(description="The model, tool or guardrail")]
    request: Annotated[Any | None, Field(description="Null when content is not kept")]
    response: Any | None
    error: str | None
    input_tokens: int
    output_tokens: int
    duration_ms: int


class AiRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question_id: uuid.UUID
    reply_id: uuid.UUID | None
    outcome: RunOutcome
    handoff_reason: HandoffReason | None
    route: Annotated[str | None, Field(description="simple or complex; null without a model")]
    route_reason: str | None
    prompt_version: Annotated[int, Field(description="0 = the prompt from code")]
    context_tokens: Annotated[dict[str, int], Field(description="Estimate per prompt part")]
    input_tokens: int
    output_tokens: int
    duration_ms: int
    request_id: str
    created_at: datetime


class AiRunDetail(AiRunRead):
    steps: list[AiRunStepRead]
