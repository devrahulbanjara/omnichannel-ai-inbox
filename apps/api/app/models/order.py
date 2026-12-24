import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, utc_now
from app.models.customer import Customer
from app.models.payment import Payment


class OrderItem(Base):
    """One line of an order. Name and price are copies, so later catalog changes don't touch it."""

    __tablename__ = "order_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="quantity_positive"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("product_variants.id"))
    title: Mapped[str]  # e.g. "Everest Hardshell Suitcase, Black, 24 inch"
    quantity: Mapped[int]
    unit_price: Mapped[int]  # NPR


class Order(Base):
    """An offer the customer can accept, and after that the order itself."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('quoted', 'placed', 'packed', 'shipped', 'delivered', 'cancelled')",
            name="status_valid",
        ),
        CheckConstraint("payment_method IN ('cod', 'wallet', 'qr')", name="payment_method_valid"),
        UniqueConstraint("org_id", "number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id"), index=True)
    number: Mapped[int | None]  # 1, 2, 3 per store; set when the order is placed
    status: Mapped[str]  # OrderStatus
    subtotal: Mapped[int]
    delivery_fee: Mapped[int]
    total: Mapped[int]
    payment_method: Mapped[str]  # PaymentMethod
    recipient: Mapped[str]
    phone: Mapped[str]
    city: Mapped[str]
    address: Mapped[str]
    # Quoted: when the offer ends. Placed and unpaid online: when the stock is released.
    expires_at: Mapped[datetime | None] = mapped_column(index=True)
    placed_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=utc_now, server_default=func.now())

    items: Mapped[list[OrderItem]] = relationship(order_by=OrderItem.id, lazy="selectin")
    payment: Mapped[Payment | None] = relationship(lazy="selectin")
    customer: Mapped[Customer] = relationship(lazy="joined")

    @property
    def customer_name(self) -> str:
        return self.customer.name
