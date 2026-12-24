import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utc_now


class StoreInfo(Base):
    """One topic the store wants the agent to know, e.g. its return policy."""

    __tablename__ = "store_info"
    __table_args__ = (UniqueConstraint("org_id", "topic"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    topic: Mapped[str]
    text: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(
        default=utc_now, onupdate=utc_now, server_default=func.now()
    )
