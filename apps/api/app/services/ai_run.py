import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.core.privacy import hide_in
from app.llm.recording import RunRecorder
from app.models import AiRun, AiRunStep, Conversation, Organization
from app.models.base import utc_now


class AiRunService:
    """The log of what the agent did and why."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save(self, run: AiRun, recorder: RunRecorder) -> None:
        """Save the run with its steps. Personal data is hidden first."""
        run.route = recorder.route
        run.route_reason = recorder.route_reason
        run.input_tokens = 0
        run.output_tokens = 0
        for position, step in enumerate(recorder.steps, start=1):
            run.input_tokens += step.input_tokens
            run.output_tokens += step.output_tokens
            run.steps.append(
                AiRunStep(
                    org_id=run.org_id,
                    position=position,
                    kind=step.kind,
                    name=step.name,
                    request=hide_in(step.request) if settings.ai_log_content else None,
                    response=hide_in(step.response) if settings.ai_log_content else None,
                    error=step.error,
                    input_tokens=step.input_tokens,
                    output_tokens=step.output_tokens,
                    duration_ms=step.duration_ms,
                )
            )
        self.session.add(run)
        await self.session.commit()

    async def list_for(self, conversation: Conversation) -> list[AiRun]:
        result = await self.session.scalars(
            select(AiRun)
            .where(AiRun.conversation_id == conversation.id)
            .order_by(AiRun.created_at.desc())
            .limit(50)
        )
        return list(result)

    async def get(self, org: Organization, run_id: uuid.UUID) -> AiRun:
        run = await self.session.scalar(
            select(AiRun)
            .where(AiRun.id == run_id, AiRun.org_id == org.id)
            .options(selectinload(AiRun.steps))
        )
        if run is None:
            raise NotFoundError("AI run not found")
        return run

    async def delete_old_content(self) -> None:
        """Keep the numbers, delete what was said."""
        oldest = utc_now() - timedelta(days=settings.ai_log_days)
        old_runs = select(AiRun.id).where(AiRun.created_at < oldest)
        await self.session.execute(
            update(AiRunStep)
            .where(AiRunStep.run_id.in_(old_runs), AiRunStep.request.is_not(None))
            .values(request=None, response=None)
        )
        await self.session.commit()
