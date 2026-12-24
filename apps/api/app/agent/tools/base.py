import uuid
from dataclasses import dataclass

from openai.types.chat import ChatCompletionToolParam
from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Organization
from app.models.enums import HandoffReason


@dataclass
class ToolContext:
    """Who a tool acts for. Set by the server, never by the model."""

    session: AsyncSession
    org: Organization
    conversation_id: uuid.UUID | None = None  # None in the terminal chat
    customer_id: uuid.UUID | None = None
    question_id: uuid.UUID | None = None  # the message being answered
    store_info: str = ""  # also in the prompt; guardrails trust its prices and links
    customer_words: str = ""  # everything the customer wrote in the messages shown to the model
    order_in_progress: bool = False  # the agent is collecting order details
    is_draft: bool = False  # a suggestion for staff: tools that change data are not offered
    # Set by a tool; each ends the turn.
    handoff_reason: HandoffReason | None = None
    final_text: str | None = None  # code wrote the reply; it is sent as it is
    order_id: uuid.UUID | None = None  # the offer in final_text


class Tool:
    """A function the model can ask to run.

    The Args model is used twice: its JSON schema tells the model what to send,
    and run() validates what the model actually sent with it.
    """

    name: str
    description: str  # the model reads this to decide when to use the tool
    args_model: type[BaseModel]
    changes_data = False

    def definition(self) -> ChatCompletionToolParam:
        """The tool as the model sees it."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.args_model.model_json_schema(),
            },
        }

    async def call(self, arguments: str, context: ToolContext) -> str:
        """Run the tool. Invalid arguments are returned as text, so the model can correct
        its call instead of the turn crashing."""

        try:
            output = await self.run(arguments, context)
        except ValidationError as exc:
            return self.explain_invalid_arguments(exc)
        await context.session.commit()  # no open transaction while the model thinks
        return output

    async def run(self, arguments: str, context: ToolContext) -> str:
        """The tool's work. Starts with `args = MyArgs.model_validate_json(arguments)`.
        Returns short text for the model to read."""

        raise NotImplementedError

    @staticmethod
    def explain_invalid_arguments(exc: ValidationError) -> str:

        problems = []
        for error in exc.errors():
            parts = []
            for part in error["loc"]:  # e.g. ("filters", "max_price") -> "filters.max_price"
                parts.append(str(part))
            field = ".".join(parts) or "arguments"
            problems.append(f"{field}: {error['msg']}")
        all_problems = "; ".join(problems)
        return f"Invalid arguments. {all_problems}"
