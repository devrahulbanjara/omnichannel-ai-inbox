from pydantic import BaseModel

from app.agent.tools.base import Tool, ToolContext
from app.services.order import OrderService


class MyOrdersArgs(BaseModel):
    pass


class MyOrdersTool(Tool):
    name = "my_orders"
    description = (
        "This customer's own orders with status and payment. Use it when they ask where an order "
        "is or if it is paid. It never shows other customers' orders."
    )
    args_model = MyOrdersArgs

    async def run(self, arguments: str, context: ToolContext) -> str:
        if context.customer_id is None:
            return "This customer has no orders."
        orders = await OrderService(context.session).list_orders(context.org, context.customer_id)
        lines = []
        for order in orders[:5]:
            titles = []
            for item in order.items:
                titles.append(f"{item.quantity} x {item.title}")
            payment = order.payment.status if order.payment is not None else "cash on delivery"
            lines.append(
                f"Order #{order.number}: {order.status}, Rs {order.total:,}, payment: {payment}, "
                f"{'; '.join(titles)}"
            )
        return "\n".join(lines) or "This customer has no orders."
