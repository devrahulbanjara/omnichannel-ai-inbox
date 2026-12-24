import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, utc_now
from app.models.user import User


class AuditEntry(Base):
    """Who changed what. Entries are only added."""

    __tablename__ = "audit_entries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str]  # e.g. "order.status"
    target: Mapped[str]  # e.g. "order #12"
    detail: Mapped[str]  # e.g. "packed"
    created_at: Mapped[datetime] = mapped_column(default=utc_now, server_default=func.now())

    user: Mapped[User] = relationship(lazy="joined")

    @property
    def user_name(self) -> str:
        return self.user.name
