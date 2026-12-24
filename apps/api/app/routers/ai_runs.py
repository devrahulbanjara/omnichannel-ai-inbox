import uuid

from fastapi import APIRouter

from app.models import AiRun
from app.routers.dependencies import CurrentConversation, CurrentOrg, Session
from app.schemas.ai_run import AiRunDetail, AiRunRead
from app.schemas.error import ERROR_RESPONSES
from app.services.ai_run import AiRunService

router = APIRouter(tags=["ai runs"], responses=ERROR_RESPONSES)


@router.get("/conversations/{conversation_id}/ai-runs", response_model=list[AiRunRead])
async def list_ai_runs(session: Session, conversation: CurrentConversation) -> list[AiRun]:
    return await AiRunService(session).list_for(conversation)


@router.get("/ai-runs/{run_id}", response_model=AiRunDetail)
async def get_ai_run(run_id: uuid.UUID, session: Session, org: CurrentOrg) -> AiRun:
    """Everything one run did: model calls, tool calls and blocked drafts."""
    return await AiRunService(session).get(org, run_id)
