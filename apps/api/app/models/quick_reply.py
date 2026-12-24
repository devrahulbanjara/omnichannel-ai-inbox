import uuid

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class QuickReply(Base):
    """A saved answer staff can insert with one click."""

    __tablename__ = "quick_replies"
    __table_args__ = (UniqueConstraint("org_id", "title"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    title: Mapped[str]
    text: Mapped[str]
