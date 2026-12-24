import re
import uuid

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.loop import STAFF_WILL_REPLY
from app.core.exceptions import ConflictError
from app.core.tenancy import use_org
from app.models import Conversation, Message, Order, Organization, Payment
from app.models.base import utc_now
from app.models.enums import HandoffReason, OrderStatus, PaymentMethod, PaymentStatus
from app.payments.wallet import WalletClient
from app.services.message import MessageService
from app.services.order import OrderService
from app.services.order_texts import (
    code_received_text,
    expired_text,
    late_payment_text,
    paid_text,
    payment_link_text,
)

TRANSACTION_CODE = re.compile(r"\bFD-[A-Z0-9]{6}\b", re.IGNORECASE)


class PaymentService:
    """Online payments. An order is paid only after a check by code or by staff."""

    def __init__(self, session: AsyncSession, wallet: WalletClient) -> None:
        self.session = session
        self.wallet = wallet

    async def send_link(self, order_id: uuid.UUID) -> None:
        """Get the checkout link of a wallet order and send it. Safe to repeat. Raises
        WalletError."""
        order = await self.session.get_one(Order, order_id)
        payment = order.payment
        if payment is None or payment.provider_id:
            return
        await self.session.commit()  # no open transaction during the network call
        created = await self.wallet.create(
            str(payment.id), payment.amount, f"Order #{order.number}"
        )
        order_service = OrderService(self.session)
        order = await order_service.lock(order_id)
        if order.payment is None or order.status != OrderStatus.PLACED:
            await self.session.commit()
            return  # staff cancelled it
        order.payment.provider_id = created.id
        order.payment.checkout_url = created.checkout_url
        order_service.start_payment_time(order)
        await self._tell_customer(order, payment_link_text(order))

    async def link_failed(self, order_id: uuid.UUID) -> None:
        """The wallet stayed down. The order is kept, without a time limit."""
        order = await OrderService(self.session).lock(order_id)
        await self._tell_customer(order, STAFF_WILL_REPLY, HandoffReason.PAYMENT_PROBLEM)

    async def check_with_wallet(self, provider_id: str) -> None:
        """Ask the wallet about a payment and act on its answer. Safe to repeat."""
        found = await self.wallet.look_up(provider_id)
        payment = await self.session.scalar(
            select(Payment).where(Payment.provider_id == provider_id)
        )
        if payment is None or found.status != "completed":
            return
        await use_org(self.session, payment.org_id)
        if found.reference != str(payment.id) or found.amount != payment.amount:
            logger.error("Payment {} does not match: {} paid", payment.id, found.amount)
            order = await OrderService(self.session).lock(payment.order_id)
            conversation = await self.session.get_one(Conversation, order.conversation_id)
            if conversation.handoff_reason == HandoffReason.PAYMENT_PROBLEM:
                await self.session.commit()  # a repeated callback
                return
            await self._tell_customer(order, STAFF_WILL_REPLY, HandoffReason.PAYMENT_PROBLEM)
            return
        await self.mark_paid(payment.order_id)

    async def mark_paid(self, order_id: uuid.UUID) -> Order:
        order = await OrderService(self.session).lock(order_id)
        payment = order.payment
        if payment is None or payment.status in (PaymentStatus.PAID, PaymentStatus.NEEDS_REFUND):
            await self.session.commit()
            return order  # a repeated callback
        payment.paid_at = utc_now()
        if order.status == OrderStatus.CANCELLED:
            payment.status = PaymentStatus.NEEDS_REFUND  # paid after the order had expired
            await self._tell_customer(
                order, late_payment_text(order), HandoffReason.PAYMENT_PROBLEM
            )
            return order
        payment.status = PaymentStatus.PAID
        order.expires_at = None
        await self._tell_customer(order, paid_text(order))
        return order

    async def receive_code(self, message_id: uuid.UUID) -> bool:
        """The customer sent the code of a transfer. Staff check it, whoever owns the chat.
        False if there is no transfer to match it with."""
        message = await self.session.get_one(Message, message_id)
        found = TRANSACTION_CODE.search(message.text)
        assert found is not None
        code = found.group(0).upper()
        conversation = await self.session.get_one(Conversation, message.conversation_id)

        used = await self.session.scalar(
            select(Order)
            .join(Payment, Payment.order_id == Order.id)
            .where(Order.org_id == message.org_id, Payment.transaction_code == code)
        )
        if (
            used is not None
            and used.conversation_id == conversation.id
            and used.payment is not None
            and used.payment.status == PaymentStatus.REVIEW
        ):
            await self._tell_customer(used, code_received_text(used))
            return True  # the same code, sent twice

        result = await self.session.scalars(
            select(Order)
            .join(Payment, Payment.order_id == Order.id)
            .where(
                Order.conversation_id == conversation.id,
                Order.payment_method == PaymentMethod.QR,
                Payment.transaction_code.is_(None),
                Payment.status.in_([PaymentStatus.PENDING, PaymentStatus.EXPIRED]),
            )
            .order_by((Payment.status == PaymentStatus.PENDING).desc(), Order.number.desc())
        )
        candidates = list(result)
        if not candidates:
            return False
        order = await OrderService(self.session).lock(candidates[0].id)
        assert order.payment is not None
        if used is not None:
            text = f"This code was already used for another order. {STAFF_WILL_REPLY}"
            await self._tell_customer(order, text, HandoffReason.PAYMENT_PROBLEM)
            return True

        # Two uses at the same moment: the unique key stops one, and its job runs again.
        order.payment.transaction_code = code
        waiting = []
        for candidate in candidates:
            if candidate.payment is not None and candidate.payment.status == PaymentStatus.PENDING:
                waiting.append(candidate)
        if order.payment.status == PaymentStatus.PENDING:
            order.payment.status = PaymentStatus.REVIEW
            order.expires_at = None  # the stock stays held while staff check
        if len(waiting) == 1:
            await self._tell_customer(order, code_received_text(order))
            return True

        # Paid too late, or several unpaid orders: a person has to match the money.
        for other in waiting:
            other.expires_at = None
        text = f"{code_received_text(order)} {STAFF_WILL_REPLY}"
        await self._tell_customer(order, text, HandoffReason.PAYMENT_PROBLEM)
        return True

    async def reject_code(self, order_id: uuid.UUID, org: Organization) -> Order:
        """Staff: no such transfer arrived. Cancels the order."""
        order_service = OrderService(self.session)
        order = await order_service.lock(order_id, org)
        if order.payment is None or order.payment.status != PaymentStatus.REVIEW:
            raise ConflictError("This payment is not waiting for a check")
        await order_service.cancel(order)
        await self._tell_customer(order, expired_text(order))
        return order

    async def expire_unpaid(self) -> None:
        """Cancel placed orders of all stores whose time to pay is over."""
        result = await self.session.scalars(
            select(Order).where(Order.status == OrderStatus.PLACED, Order.expires_at < utc_now())
        )
        order_service = OrderService(self.session)
        for late_order in list(result):
            await use_org(self.session, late_order.org_id)
            order = await order_service.lock(late_order.id)
            if order.status != OrderStatus.PLACED or order.expires_at is None:
                await self.session.commit()
                continue  # paid a moment ago
            await order_service.cancel(order)
            await self._tell_customer(order, expired_text(order))

    async def _tell_customer(
        self, order: Order, text: str, handoff_reason: HandoffReason | None = None
    ) -> None:
        """Commits the order together with the message about it."""
        conversation = await self.session.get_one(Conversation, order.conversation_id)
        await self.session.refresh(conversation)  # its owner may have changed before the lock
        await MessageService(self.session).add_ai_message(
            conversation, text, handoff_reason, is_automatic=True
        )
        await self.session.commit()
