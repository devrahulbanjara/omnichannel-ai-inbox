from pydantic import BaseModel, Field

from app.agent.tools.base import Tool, ToolContext
from app.models.enums import CustomerFactKind
from app.services.customer_memory import CustomerMemoryService


class RememberCustomerArgs(BaseModel):
    kind: CustomerFactKind
    value: str = Field(min_length=1, max_length=80, description="A few words, e.g. 'EU 42'")


class RememberCustomerTool(Tool):
    name = "remember_customer"
    description = (
        "Save one lasting fact the customer said about themselves: city, clothing or shoe size, "
        "favourite color, or what they shop for. It helps in later chats. Only save what the "
        "customer clearly said. Never save phone numbers, addresses, health, religion or money."
    )
    args_model = RememberCustomerArgs
    changes_data = True

    async def run(self, arguments: str, context: ToolContext) -> str:
        args = RememberCustomerArgs.model_validate_json(arguments)
        if context.customer_id is None:
            return "Not saved. Continue with the reply."
        saved = await CustomerMemoryService(context.session).remember(
            context.org.id, context.customer_id, args.kind, args.value, context.question_id
        )
        return "Saved." if saved else "Not saved: this looks like contact data."
