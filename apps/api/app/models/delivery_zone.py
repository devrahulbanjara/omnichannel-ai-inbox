import uuid

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DeliveryZone(Base):
    """Where a store delivers, and for how much."""

    __tablename__ = "delivery_zones"
    __table_args__ = (UniqueConstraint("org_id", "name"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str]
    cities: Mapped[list[str]] = mapped_column(ARRAY(String))  # lower case; empty: everywhere else
    fee: Mapped[int]  # NPR
    days: Mapped[str]  # e.g. "1 to 2 days"
