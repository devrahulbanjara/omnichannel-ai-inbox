"""Messages about orders. Code writes them, so every number is the one in the database."""

from app.models import Order, Organization
from app.models.enums import PaymentMethod, PaymentStatus

PAYMENT_NAMES = {
    PaymentMethod.COD: "Cash on delivery",
    PaymentMethod.WALLET: "FoneDey wallet",
    PaymentMethod.QR: "FoneDey transfer",
}

NOT_PLACED_YET = 'Your order is not placed yet. Reply "yes" to order it as shown above.'


def quote_text(order: Order) -> str:
    lines = ["Please check your order:"]
    for item in order.items:
        lines.append(f"{item.quantity} x {item.title} - Rs {item.unit_price * item.quantity:,}")
    delivery = f"Rs {order.delivery_fee:,}" if order.delivery_fee else "free"
    lines.append(f"Delivery: {delivery}")
    lines.append(f"Total: Rs {order.total:,}")
    lines.append(f"To: {order.recipient}, {order.phone}, {order.address}, {order.city}")
    lines.append(f"Payment: {PAYMENT_NAMES[PaymentMethod(order.payment_method)]}")
    lines.append("")
    lines.append('Reply "yes" to order. Order garna "yes" lekhnuhos.')
    return "\n".join(lines)


def placed_text(order: Order, org: Organization) -> str:
    text = f"Dhanyabad! Order #{order.number} is placed. Total: Rs {order.total:,}."
    if order.payment is None:
        return f"{text}\nPlease pay in cash when it arrives."
    if order.payment_method == PaymentMethod.WALLET:
        return f"{text}\nYour payment link comes in a moment."
    return (
        f"{text}\nSend Rs {order.total:,} to FoneDey ID {org.wallet_id} within 30 minutes, then "
        "send us the transaction code here (it looks like FD-1A2B3C)."
    )


def already_placed_text(order: Order, org: Organization) -> str:
    """For a second "yes". Asks for money only if none came yet."""
    if order.payment is not None and order.payment.status == PaymentStatus.PENDING:
        if order.payment.checkout_url:
            return payment_link_text(order)
        return placed_text(order, org)
    return f"Order #{order.number} is already with us. Status: {order.status}."


def payment_link_text(order: Order) -> str:
    assert order.payment is not None
    return (
        f"Pay Rs {order.total:,} for order #{order.number} within 30 minutes: "
        f"{order.payment.checkout_url}"
    )


def paid_text(order: Order) -> str:
    return f"We received Rs {order.total:,} for order #{order.number}. We are packing it now! 📦"


def late_payment_text(order: Order) -> str:
    return (
        f"We received Rs {order.total:,} for order #{order.number}, but it was already cancelled. "
        "A staff member will write to you about the money."
    )


def code_received_text(order: Order) -> str:
    return f"Dhanyabad! We are checking your payment for order #{order.number}."


def expired_text(order: Order) -> str:
    return (
        f"Order #{order.number} was cancelled because it was not paid in time. "
        "Message us if you still want it."
    )
