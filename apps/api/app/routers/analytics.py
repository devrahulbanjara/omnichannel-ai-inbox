from typing import Annotated

from fastapi import APIRouter, Query

from app.routers.dependencies import CurrentUser, Session
from app.schemas.analytics import Analytics
from app.schemas.error import ERROR_RESPONSES
from app.services.analytics import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["analytics"], responses=ERROR_RESPONSES)


@router.get("", response_model=Analytics)
async def read_analytics(
    session: Session, user: CurrentUser, days: Annotated[int, Query(ge=1, le=90)] = 7
) -> Analytics:
    return await AnalyticsService(session).read(user.org_id, days)
