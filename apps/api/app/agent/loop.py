import asyncio
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from langfuse.model import PromptClient
from loguru import logger
from openai.types.chat import (
    ChatCompletionMessageFunctionToolCallParam,
    ChatCompletionMessageParam,
    ChatCompletionToolParam,
)

from app.agent.guardrails.base import Guardrail, GuardrailContext
from app.agent.routing import ModelRouter
from app.agent.shortcuts.base import Shortcut
from app.agent.tools.base import Tool, ToolContext
from app.llm.base import LLM, LLMError, LLMUnavailableError, ToolCall
from app.llm.recording import RunStep, current_run, record
from app.models.enums import HandoffReason

MAX_STEPS = 5  # model calls per reply; stops a model that keeps calling tools
STAFF_WILL_REPLY = (
    "Thank you for your message. A staff member will reply to you here.\n"
    "Hajur, hamro staff le yahi reply garnuhunchha."
)


@dataclass
class AgentReply:
    text: str
    handoff_reason: HandoffReason | None = None  # set when a person must continue
    from_shortcut: bool = False
    order_id: uuid.UUID | None = None  # the offer this reply shows


class Agent:
    """Answers a customer: asks a model, runs the tools it requests, and checks its reply."""

    def __init__(
        self,
        router: ModelRouter,
        shortcuts: Sequence[Shortcut],
        tools: Sequence[Tool],
        input_guardrails: Guardrail,
        output_guardrails: Guardrail,
        turn_seconds: float,
    ) -> None:
        self.router = router
        self.shortcuts = shortcuts
        self.input_guardrails = input_guardrails
        self.output_guardrails = output_guardrails
        self.turn_seconds = turn_seconds  # for the whole reply, over all models and retries
        self.tools: dict[str, Tool] = {}
        for tool in tools:
            self.tools[tool.name] = tool

    async def reply(
        self,
        messages: list[ChatCompletionMessageParam],
        context: ToolContext,
        prompt: PromptClient | None = None,
    ) -> AgentReply:
        """The answer to the last message. Appends the model's tool calls, the tool results
        and the answer to `messages`. `prompt` is the system prompt version the messages use.
        Raises LLMError if no model could answer; `messages` is then unchanged."""

        question = str(messages[-1].get("content") or "")
        checked = await self.input_guardrails.check(
            question, self._guardrail_context(messages, context)
        )
        if checked.problem is not None:
            return self._leave_to_staff(messages, HandoffReason.TOO_MANY_MESSAGES)

        for shortcut in self.shortcuts:
            answer = shortcut.answer(question)
            if answer is None:
                continue
            logger.info("Answered by the {} shortcut", shortcut.name)
            if answer.handoff_reason is not None:
                return self._leave_to_staff(messages, answer.handoff_reason)
            messages.append({"role": "assistant", "content": answer.text or ""})
            return AgentReply(answer.text or "", from_shortcut=True)

        route = self.router.route(question, context.order_in_progress)
        logger.info("Route {}: {}", route.level, route.reason)
        run = current_run.get()
        if run is not None:
            run.route = route.level
            run.route_reason = route.reason

        try:
            async with asyncio.timeout(self.turn_seconds):
                return await self._reply_with_first_working_model(
                    route.models, messages, context, prompt
                )
        except TimeoutError as exc:
            raise LLMUnavailableError(f"No reply within {self.turn_seconds} s") from exc

    async def _reply_with_first_working_model(
        self,
        models: Sequence[LLM],
        messages: list[ChatCompletionMessageParam],
        context: ToolContext,
        prompt: PromptClient | None,
    ) -> AgentReply:
        """Each model starts from the customer's message, because providers do not accept each
        other's half-finished tool calls. Tools may therefore run twice."""

        last_error = LLMError("No model is configured")
        blocked: AgentReply | None = None
        blocked_turn: list[ChatCompletionMessageParam] = []
        for llm in models:
            turn = list(messages)
            try:
                reply = await self._reply_with(llm, turn, context, prompt)
            except LLMError as exc:
                logger.error("{} could not finish the reply: {}", llm.name, exc)
                last_error = exc
                continue
            if reply.handoff_reason == HandoffReason.REPLY_BLOCKED and llm is not models[-1]:
                logger.warning("{} was blocked twice; asking the next model", llm.name)
                blocked = reply
                blocked_turn = turn
                continue
            messages[:] = turn
            return reply
        if blocked is not None:
            messages[:] = blocked_turn
            return blocked
        raise last_error

    async def _reply_with(
        self,
        llm: LLM,
        messages: list[ChatCompletionMessageParam],
        context: ToolContext,
        prompt: PromptClient | None,
    ) -> AgentReply:
        definitions: list[ChatCompletionToolParam] = []
        for tool in self.tools.values():
            if not (context.is_draft and tool.changes_data):
                definitions.append(tool.definition())
        guardrail_context = self._guardrail_context(messages, context)
        correction_index: int | None = None  # where the blocked draft and its problem are

        for _step in range(MAX_STEPS):
            result = await llm.generate(messages, definitions, prompt)

            if result.tool_calls:
                messages.append(self._tool_request(result.text, result.tool_calls))
                for call in result.tool_calls:
                    output = await self.run_tool(call, context)
                    messages.append({"role": "tool", "tool_call_id": call.id, "content": output})
                    guardrail_context.trusted_texts.append(output)
                if context.handoff_reason is not None:
                    return self._leave_to_staff(messages, context.handoff_reason)
                if context.final_text is not None:
                    messages.append({"role": "assistant", "content": context.final_text})
                    return AgentReply(context.final_text, order_id=context.order_id)
                continue

            checked = await self.output_guardrails.check(result.text or "", guardrail_context)
            if checked.problem is None:
                if correction_index is not None:
                    del messages[correction_index : correction_index + 2]
                messages.append({"role": "assistant", "content": checked.text})
                return AgentReply(checked.text)

            if correction_index is not None:  # the second draft is blocked too
                return self._leave_to_staff(messages, HandoffReason.REPLY_BLOCKED)
            correction_index = len(messages)
            correction: list[ChatCompletionMessageParam] = [
                {"role": "assistant", "content": result.text or ""},
                {
                    "role": "system",
                    "content": f"This reply was not sent. {checked.problem} "
                    "Write the reply again. Do not mention this check to the customer.",
                },
            ]
            messages.extend(correction)

        logger.warning("No answer after {} steps", MAX_STEPS)
        return self._leave_to_staff(messages, HandoffReason.CANNOT_ANSWER)

    async def run_tool(self, call: ToolCall, context: ToolContext) -> str:
        started = time.monotonic()
        tool = self.tools.get(call.name)
        if tool is None or (context.is_draft and tool.changes_data):
            tool_names = ", ".join(self.tools)
            output = f"Unknown tool {call.name}. Use one of: {tool_names}."
        else:
            output = await tool.call(call.arguments, context)
        duration_ms = round((time.monotonic() - started) * 1000)
        logger.info("Tool {} returned {} characters, {} ms", call.name, len(output), duration_ms)
        record(RunStep("tool", call.name, call.arguments, output, duration_ms=duration_ms))
        return output

    @staticmethod
    def _tool_request(text: str | None, tool_calls: list[ToolCall]) -> ChatCompletionMessageParam:
        """The model's own request. It must come before the results, which refer to it by id."""
        params: list[ChatCompletionMessageFunctionToolCallParam] = []
        for call in tool_calls:
            params.append(
                {
                    "id": call.id,
                    "type": "function",
                    "function": {"name": call.name, "arguments": call.arguments},
                }
            )
        return {"role": "assistant", "content": text, "tool_calls": params}

    @staticmethod
    def _guardrail_context(
        messages: list[ChatCompletionMessageParam], context: ToolContext
    ) -> GuardrailContext:
        trusted_texts = [context.store_info]
        for message in messages:
            if message["role"] in ("assistant", "tool"):
                trusted_texts.append(str(message.get("content") or ""))
        question = str(messages[-1].get("content") or "")
        return GuardrailContext(str(context.conversation_id), question, trusted_texts)

    @staticmethod
    def _leave_to_staff(
        messages: list[ChatCompletionMessageParam], reason: HandoffReason
    ) -> AgentReply:
        messages.append({"role": "assistant", "content": STAFF_WILL_REPLY})
        return AgentReply(STAFF_WILL_REPLY, handoff_reason=reason)
