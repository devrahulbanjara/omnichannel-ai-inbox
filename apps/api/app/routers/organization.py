from fastapi import APIRouter

from app.models import Organization
from app.routers.dependencies import CurrentOrg
from app.schemas.error import ERROR_RESPONSES
from app.schemas.organization import OrganizationRead

router = APIRouter(prefix="/organization", tags=["inbox"], responses=ERROR_RESPONSES)


@router.get("", response_model=OrganizationRead)
async def get_organization(org: CurrentOrg) -> Organization:
    return org
