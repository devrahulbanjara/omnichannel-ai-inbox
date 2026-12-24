from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditEntry, User


def add_audit_entry(
    session: AsyncSession, user: User, action: str, target: str, detail: str = ""
) -> None:
    """Saved with the session's next commit, so together with the change itself."""
    session.add(
        AuditEntry(org_id=user.org_id, user_id=user.id, action=action, target=target, detail=detail)
    )
