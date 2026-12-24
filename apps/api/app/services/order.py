import re
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models import (
    Conversation,
    DeliveryZone,
    Order,
    OrderItem,
    Organization,
    Payment,
    Product,
    ProductVariant,
)
from app.models.base import utc_now
from app.models.enums import OrderStatus, PaymentMethod, PaymentStatus

QUOTE_HOURS = 24
PAYMENT_MINUTES = 30
MAX_QUANTITY = 20  # more than this is a wholesale question for staff
MOBILE_NUMBER = re.compile(r"9[78]\d{8}")
NEXT_STATUS = {
    OrderStatus.PLACED: OrderStatus.PACKED,
    OrderStatus.PACKED: OrderStatus.SHIPPED,
    OrderStatus.SHIPPED: OrderStatus.DELIVERED,
}


class OrderProblem(Exception):
    """The order cannot be made like this. The text says what to change."""


@dataclass
class OrderRequest:
    quantities: dict[str, int]  # SKU -> quantity
    recipient: str
    phone: str
    city: str
    address: str
    payment_method: PaymentMethod


class OrderService:
    """Quotes and orders. All prices, fees and totals are calculated here."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def quote(
        self, org: Organization, conversation: Conversation, request: OrderRequest
    ) -> Order:
        """Save an offer the customer can accept. It replaces earlier offers of the chat."""
        phone = re.sub(r"[\s-]", "", request.phone).removeprefix("+977")
        if MOBILE_NUMBER.fullmatch(phone) is None:
            raise OrderProblem("The phone number is not a Nepali mobile number (98... or 97...).")
        zone = await self.find_zone(org, request.city)

        items = []
        subtotal = 0
        for sku, quantity in request.quantities.items():
            product, variant = await self._find_variant(org, sku)
            if quantity > variant.stock:
                raise OrderProblem(f"Only {variant.stock} of {sku} in stock.")
            title = ", ".join([product.name, *variant.options.values()])
            items.append(
                OrderItem(
                    org_id=org.id,
                    variant_id=variant.id,
                    title=title,
                    quantity=quantity,
                    unit_price=variant.price,
                )
            )
            subtotal += variant.price * quantity

        delivery_fee = zone.fee
        if org.free_delivery_from is not None and subtotal >= org.free_delivery_from:
            delivery_fee = 0

        await self.session.execute(
            update(Order)
            .where(Order.conversation_id == conversation.id, Order.status == OrderStatus.QUOTED)
            .values(status=OrderStatus.CANCELLED)
        )
        order = Order(
            org_id=org.id,
            customer_id=conversation.customer_id,
            conversation_id=conversation.id,
            status=OrderStatus.QUOTED,
            items=items,
            subtotal=subtotal,
            delivery_fee=delivery_fee,
            total=subtotal + delivery_fee,
            payment_method=request.payment_method,
            recipient=request.recipient,
            phone=phone,
            city=request.city,
            address=request.address,
            expires_at=utc_now() + timedelta(hours=QUOTE_HOURS),
            payment=None,
        )
        self.session.add(order)
        await self.session.flush()
        return order

    async def place(self, order_id: uuid.UUID) -> Order:
        """Turn the accepted offer into an order and take its stock. The caller commits.
        Raises OrderProblem if the offer is over, or its prices or stock changed."""
        order = await self.lock(order_id)
        if order.status != OrderStatus.QUOTED:
            raise OrderProblem("This offer is no longer valid.")
        if order.expires_at is None or order.expires_at < utc_now():
            raise OrderProblem("This offer is no longer valid.")

        variants = await self._lock_variants(order)
        for item in order.items:
            variant = variants[item.variant_id]
            if variant.price != item.unit_price:
                raise OrderProblem(f"The price of {item.title} has changed.")
            if variant.stock < item.quantity:
                raise OrderProblem(f"{item.title} is no longer in stock.")
        for item in order.items:
            variants[item.variant_id].stock -= item.quantity

        # The row lock of this UPDATE gives two orders placed together different numbers.
        order.number = await self.session.scalar(
            update(Organization)
            .where(Organization.id == order.org_id)
            .values(last_order_number=Organization.last_order_number + 1)
            .returning(Organization.last_order_number)
        )
        if order.customer.phone is None:
            order.customer.phone = order.phone
        order.status = OrderStatus.PLACED
        order.placed_at = utc_now()
        order.expires_at = None
        if order.payment_method != PaymentMethod.COD:
            order.payment = Payment(
                org_id=order.org_id, amount=order.total, status=PaymentStatus.PENDING
            )
        if order.payment_method == PaymentMethod.QR:
            self.start_payment_time(order)  # a wallet order's time starts with its link
        return order

    @staticmethod
    def start_payment_time(order: Order) -> None:
        order.expires_at = utc_now() + timedelta(minutes=PAYMENT_MINUTES)

    async def cancel(self, order: Order) -> None:
        """Cancel the locked order and give its stock back. The caller commits."""
        if order.status in (OrderStatus.SHIPPED, OrderStatus.DELIVERED):
            raise ConflictError("The order has already left the store")
        if order.status in (OrderStatus.PLACED, OrderStatus.PACKED):
            variants = await self._lock_variants(order)
            for item in order.items:
                variants[item.variant_id].stock += item.quantity
            if order.payment is not None:
                order.payment.status = (
                    PaymentStatus.NEEDS_REFUND
                    if order.payment.status == PaymentStatus.PAID
                    else PaymentStatus.EXPIRED
                )
        order.status = OrderStatus.CANCELLED
        order.expires_at = None

    async def move_on(self, order: Order, status: OrderStatus) -> Order:
        """Staff: the next status, or cancelled."""
        if status == OrderStatus.CANCELLED:
            await self.cancel(order)
        elif NEXT_STATUS.get(OrderStatus(order.status)) != status:
            raise ConflictError(f"An order that is {order.status} cannot become {status}")
        elif order.payment is not None and order.payment.status != PaymentStatus.PAID:
            raise ConflictError("The order is not paid yet")
        else:
            order.status = status
        await self.session.commit()
        return order

    async def lock(self, order_id: uuid.UUID, org: Organization | None = None) -> Order:
        """The order, locked until the next commit. Its conversation is locked first, everywhere,
        so two jobs cannot wait for each other forever."""
        statement = select(Order.conversation_id).where(Order.id == order_id)
        if org is not None:
            statement = statement.where(Order.org_id == org.id)
        conversation_id = await self.session.scalar(statement)
        if conversation_id is None:
            raise NotFoundError("Order not found")
        await self.session.execute(
            select(Conversation.id).where(Conversation.id == conversation_id).with_for_update()
        )
        result = await self.session.scalars(
            select(Order)
            .where(Order.id == order_id)
            .with_for_update(of=Order)
            .execution_options(populate_existing=True)
        )
        return result.one()

    async def list_orders(
        self, org: Organization, customer_id: uuid.UUID | None = None
    ) -> list[Order]:
        """Placed orders, newest first."""
        statement = (
            select(Order)
            .where(Order.org_id == org.id, Order.number.is_not(None))
            .order_by(Order.number.desc())
            .limit(100)
        )
        if customer_id is not None:
            statement = statement.where(Order.customer_id == customer_id)
        result = await self.session.scalars(statement)
        return list(result)

    async def zones(self, org: Organization) -> list[DeliveryZone]:
        result = await self.session.scalars(
            select(DeliveryZone).where(DeliveryZone.org_id == org.id).order_by(DeliveryZone.fee)
        )
        return list(result)

    async def delivery_text(self, org: Organization) -> str:
        """The delivery rules in words, for the agent."""
        parts = []
        for zone in await self.zones(org):
            name = zone.name
            if zone.cities:
                name = f"{name} ({', '.join(zone.cities)})"
            parts.append(f"{name}: Rs {zone.fee:,}, {zone.days}.")
        if org.free_delivery_from is not None:
            parts.append(f"Free for orders of Rs {org.free_delivery_from:,} or more.")
        return " ".join(parts)

    async def find_zone(self, org: Organization, city: str) -> DeliveryZone:
        everywhere_else = None
        for zone in await self.zones(org):
            if city.strip().lower() in zone.cities:
                return zone
            if not zone.cities:
                everywhere_else = zone
        if everywhere_else is None:
            raise OrderProblem(f"The store does not deliver to {city}.")
        return everywhere_else

    async def _find_variant(self, org: Organization, sku: str) -> tuple[Product, ProductVariant]:
        result = await self.session.execute(
            select(Product, ProductVariant)
            .join(ProductVariant, ProductVariant.product_id == Product.id)
            .where(Product.org_id == org.id, ProductVariant.sku == sku)
        )
        row = result.first()
        if row is None:
            raise OrderProblem(f"There is no product with SKU {sku}. Use one from search_products.")
        return row[0], row[1]

    async def _lock_variants(self, order: Order) -> dict[uuid.UUID, ProductVariant]:
        """Always in the same order, so two orders cannot wait for each other forever."""
        variant_ids = []
        for item in order.items:
            variant_ids.append(item.variant_id)
        result = await self.session.scalars(
            select(ProductVariant)
            .where(ProductVariant.id.in_(variant_ids))
            .order_by(ProductVariant.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        variants = {}
        for variant in result:
            variants[variant.id] = variant
        return variants
