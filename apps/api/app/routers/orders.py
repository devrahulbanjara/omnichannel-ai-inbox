import uuid

from fastapi import APIRouter

from app.core.exceptions import ConflictError
from app.models import Order
from app.models.enums import PaymentStatus
from app.payments.wallet import WalletClient
from app.routers.dependencies import CurrentConversation, CurrentOrg, CurrentUser, Session
from app.schemas.error import ERROR_RESPONSES
from app.schemas.order import OrderRead, OrderStatusChange, ReceiptDecision
from app.services.audit import add_audit_entry
from app.services.order import OrderService
from app.services.payment import PaymentService

router = APIRouter(tags=["orders"], responses=ERROR_RESPONSES)


@router.get("/orders", response_model=list[OrderRead])
async def list_orders(session: Session, org: CurrentOrg) -> list[Order]:
    """The store's newest 100 orders."""
    return await OrderService(session).list_orders(org)


@router.get("/conversations/{conversation_id}/orders", response_model=list[OrderRead])
async def list_customer_orders(
    session: Session, org: CurrentOrg, conversation: CurrentConversation
) -> list[Order]:
    """All orders of this conversation's customer."""
    return await OrderService(session).list_orders(org, conversation.customer_id)


@router.put("/orders/{order_id}/status", response_model=OrderRead)
async def change_order_status(
    order_id: uuid.UUID,
    body: OrderStatusChange,
    session: Session,
    org: CurrentOrg,
    user: CurrentUser,
) -> Order:
    """placed → packed → shipped → delivered, or cancelled before shipping."""
    order_service = OrderService(session)
    order = await order_service.lock(order_id, org)
    add_audit_entry(session, user, "order.status", f"order #{order.number}", body.status)
    return await order_service.move_on(order, body.status)


@router.post("/orders/{order_id}/receipt", response_model=OrderRead)
async def decide_receipt(
    order_id: uuid.UUID,
    body: ReceiptDecision,
    session: Session,
    org: CurrentOrg,
    user: CurrentUser,
) -> Order:
    """A person checked the customer's transaction code. The AI cannot do this."""
    payment_service = PaymentService(session, WalletClient())
    order = await OrderService(session).lock(order_id, org)
    if order.payment is None or order.payment.status != PaymentStatus.REVIEW:
        raise ConflictError("This payment is not waiting for a check")
    decision = "approved" if body.approved else "rejected"
    add_audit_entry(session, user, "payment.receipt", f"order #{order.number}", decision)
    if body.approved:
        return await payment_service.mark_paid(order_id)
    return await payment_service.reject_code(order_id, org)
