from typing import Literal

from pydantic import BaseModel, Field

from app.agent.tools.base import Tool, ToolContext
from app.models.enums import HandoffReason


class HandToStaffArgs(BaseModel):
    reason: Literal["complaint", "refund", "cannot_answer", "customer_asked"] = Field(
        description="complaint: angry, or a damaged, wrong or late item. refund: wants money back, "
        "a return or an exchange. cannot_answer: the store information and the products do not "
        "have the answer. customer_asked: wants to talk to a person."
    )


class HandToStaffTool(Tool):
    name = "hand_to_staff"
    description = (
        "Give this chat to a staff member. Use it for complaints and refunds, when the customer "
        "wants a person, and when you do not have the answer. The customer is told automatically, "
        "so do not write a reply."
    )
    args_model = HandToStaffArgs
    changes_data = True

    async def run(self, arguments: str, context: ToolContext) -> str:
        args = HandToStaffArgs.model_validate_json(arguments)
        context.handoff_reason = HandoffReason(args.reason)
        return "Staff will continue this chat."
