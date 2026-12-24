import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utc_now


class CustomerFact(Base):
    """Something lasting the customer said about themselves, e.g. shoe size EU 42."""

    __tablename__ = "customer_facts"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('city', 'clothing_size', 'shoe_size', 'favourite_color', 'interest')",
            name="kind_valid",
        ),
        UniqueConstraint("customer_id", "kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"))
    kind: Mapped[str]  # CustomerFactKind
    value: Mapped[str]
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("messages.id"))
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, server_default=func.now())
