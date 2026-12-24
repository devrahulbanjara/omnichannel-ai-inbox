import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, utc_now


class AiRunStep(Base):
    """One model call, tool call or blocked text inside a run."""

    __tablename__ = "ai_run_steps"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_runs.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    kind: Mapped[str]  # RunStepKind
    name: Mapped[str]
    # Content is null when AI_LOG_CONTENT is off, or after AI_LOG_DAYS.
    request: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    response: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    error: Mapped[str | None]
    input_tokens: Mapped[int]
    output_tokens: Mapped[int]
    duration_ms: Mapped[int]


class AiRun(Base):
    """One time the agent worked on a customer's message."""

    __tablename__ = "ai_runs"
    __table_args__ = (
        CheckConstraint(
            "outcome IN ('answered', 'shortcut', 'handed_off', 'dropped')", name="outcome_valid"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id"), index=True)
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("messages.id"))
    reply_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("messages.id"), index=True)
    outcome: Mapped[str]  # RunOutcome
    handoff_reason: Mapped[str | None]  # HandoffReason
    route: Mapped[str | None]  # simple or complex; null when no model was needed
    route_reason: Mapped[str | None]
    prompt_version: Mapped[int]  # 0 is the prompt from code
    context_tokens: Mapped[dict[str, int]] = mapped_column(JSONB)  # estimate per prompt part
    input_tokens: Mapped[int]
    output_tokens: Mapped[int]
    duration_ms: Mapped[int]
    request_id: Mapped[str]  # finds the log lines
    created_at: Mapped[datetime] = mapped_column(
        default=utc_now, server_default=func.now(), index=True
    )

    steps: Mapped[list[AiRunStep]] = relationship(order_by=AiRunStep.position)
