import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utc_now


class Payment(Base):
    """The online payment of one order. Cash on delivery has none."""

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'review', 'paid', 'expired', 'needs_refund')",
            name="status_valid",
        ),
        # The same transfer cannot pay for two orders.
        UniqueConstraint("org_id", "transaction_code"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id"), unique=True)
    amount: Mapped[int]  # NPR
    status: Mapped[str]  # PaymentStatus
    provider_id: Mapped[str | None] = mapped_column(unique=True)  # the wallet's payment id
    checkout_url: Mapped[str | None]
    transaction_code: Mapped[str | None]  # QR: sent by the customer, checked by staff
    paid_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=utc_now, server_default=func.now())
