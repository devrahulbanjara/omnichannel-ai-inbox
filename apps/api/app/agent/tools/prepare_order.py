from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.agent.tools.base import Tool, ToolContext
from app.models import Conversation
from app.models.enums import PaymentMethod
from app.services.order import MAX_QUANTITY, OrderProblem, OrderRequest, OrderService
from app.services.order_texts import quote_text

ShortText = Annotated[str, StringConstraints(min_length=2, max_length=120, strip_whitespace=True)]


class OrderLine(BaseModel):
    sku: str = Field(description="Exact SKU from search_products")
    quantity: int = Field(ge=1, le=MAX_QUANTITY)


class PrepareOrderArgs(BaseModel):
    items: list[OrderLine] = Field(min_length=1, max_length=10)
    recipient: ShortText = Field(description="Full name of the person who receives it")
    phone: str = Field(description="Mobile number, 10 digits")
    city: ShortText
    address: ShortText = Field(description="Street, area or landmark")
    payment_method: PaymentMethod = Field(
        description="cod: cash on delivery. wallet: pay now with a FoneDey link. "
        "qr: FoneDey transfer, then the customer sends the transaction code."
    )


class PrepareOrderTool(Tool):
    name = "prepare_order"
    description = (
        "Show the customer an order summary to accept. Call it when the customer wants to buy and "
        "has told you the items, name, phone, city, address and payment method in this chat. Ask "
        "for what is missing first; never make it up. The system writes the summary and places "
        "the order after the customer says yes. You cannot place orders yourself."
    )
    args_model = PrepareOrderArgs
    changes_data = True

    async def run(self, arguments: str, context: ToolContext) -> str:
        args = PrepareOrderArgs.model_validate_json(arguments)
        if context.conversation_id is None:
            return "Orders are not possible in this chat."
        missing = self._not_said_by_customer(args, context.customer_words)
        if missing is not None:
            return missing

        quantities: dict[str, int] = {}
        for line in args.items:
            quantities[line.sku] = quantities.get(line.sku, 0) + line.quantity
        request = OrderRequest(
            quantities, args.recipient, args.phone, args.city, args.address, args.payment_method
        )
        conversation = await context.session.get_one(Conversation, context.conversation_id)
        try:
            order = await OrderService(context.session).quote(context.org, conversation, request)
        except OrderProblem as exc:
            return f"No order yet: {exc}"
        context.final_text = quote_text(order)
        context.order_id = order.id
        return "The customer sees the summary now."

    @staticmethod
    def _not_said_by_customer(args: PrepareOrderArgs, customer_words: str) -> str | None:
        """The model sometimes invents a phone number to finish the job."""
        said_digits = ""
        for character in customer_words:
            if character.isdigit():
                said_digits += str(int(character))  # also reads Nepali digits
        phone_digits = ""
        for character in args.phone:
            if character.isdigit():
                phone_digits += str(int(character))
        if phone_digits[-10:] not in said_digits:
            return "The customer has not given this phone number. Ask for it."
        return None
