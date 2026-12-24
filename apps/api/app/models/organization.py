import uuid
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utc_now


class Organization(Base):
    """A tenant: a store using the inbox."""

    __tablename__ = "organizations"

    # UUIDv7: time-ordered, so inserts stay index-friendly.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    name: Mapped[str]
    ai_enabled: Mapped[bool] = mapped_column(default=True, server_default="true")
    free_delivery_from: Mapped[int | None]  # NPR; null: never free
    wallet_id: Mapped[str | None]  # where customers send FoneDey transfers
    last_order_number: Mapped[int] = mapped_column(default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(default=utc_now, server_default=func.now())
