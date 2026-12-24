import asyncio

import pytest
from openai.types.chat import ChatCompletionMessageParam

from app.agent.factory import build_agent
from app.agent.loop import MAX_STEPS, STAFF_WILL_REPLY, AgentReply
from app.agent.routing import ModelRouter
from app.agent.tools.base import ToolContext
from app.core.config import settings
from app.core.database import SessionLocal
from app.llm.base import LLM, LLMError, LLMResult, LLMUnavailableError, ToolCall
from app.models.enums import HandoffReason
from app.services.organization import OrganizationService


class ScriptedLLM(LLM):
    """Returns prepared results in order and records the messages it was sent.
    A prepared error is raised instead."""

    name = "scripted"

    def __init__(self, results: list[LLMResult | LLMError]) -> None:
        self.results = results
        self.sent: list[list[ChatCompletionMessageParam]] = []

    async def generate(self, messages, tools=None, prompt=None) -> LLMResult:
        self.sent.append(list(messages))
        result = self.results.pop(0)
        if isinstance(result, LLMError):
            raise result
        return result


def answer(text: str) -> LLMResult:
    return LLMResult(text, [], 0, 0, 0, "scripted")


def asks_for(name: str, arguments: str) -> LLMResult:
    return LLMResult(None, [ToolCall("call_1", name, arguments)], 0, 0, 0, "scripted")


def run_agent(*models: LLM) -> tuple[AgentReply, list[ChatCompletionMessageParam]]:
    async def run():
        async with SessionLocal() as session:
            organization_service = OrganizationService(session)
            org = await organization_service.get_current()
            context = ToolContext(session=session, org=org)
            messages: list[ChatCompletionMessageParam] = [
                {"role": "user", "content": "Black suitcase?"}
            ]
            simple_model = models[0] if models else None
            complex_model = models[1] if len(models) > 1 else None
            agent = build_agent(ModelRouter(simple_model, complex_model))
            reply = await agent.reply(messages, context)
            return reply, messages

    return asyncio.run(run())


def test_text_answer_needs_no_tools():
    llm = ScriptedLLM([answer("Hello!")])

    reply, messages = run_agent(llm)

    assert reply == AgentReply("Hello!")
    assert messages[-1] == {"role": "assistant", "content": "Hello!"}


def test_tool_result_is_sent_back_to_the_model():
    llm = ScriptedLLM(
        [asks_for("search_products", '{"query": "black suitcase"}'), answer("Yes, Rs 5,900.")]
    )

    reply, messages = run_agent(llm)

    assert reply == AgentReply("Yes, Rs 5,900.")
    tool_message = llm.sent[1][-1]
    assert tool_message["role"] == "tool"
    assert "Rs 5,900" in str(tool_message.get("content"))
    roles = []
    for message in messages:
        roles.append(message["role"])
    assert roles == ["user", "assistant", "tool", "assistant"]


def test_unknown_tool_is_reported_to_the_model():
    llm = ScriptedLLM([asks_for("delete_everything", "{}"), answer("Sorry.")])

    run_agent(llm)

    assert "Unknown tool delete_everything" in str(llm.sent[1][-1].get("content"))


def test_stops_after_max_steps():
    results = []
    for _ in range(MAX_STEPS):
        results.append(asks_for("search_products", '{"query": "bag"}'))
    llm = ScriptedLLM(results)

    reply, _messages = run_agent(llm)

    assert reply == AgentReply(STAFF_WILL_REPLY, handoff_reason=HandoffReason.CANNOT_ANSWER)
    assert len(llm.sent) == MAX_STEPS


def test_invented_price_is_corrected_before_it_is_sent():
    llm = ScriptedLLM(
        [
            asks_for("search_products", '{"query": "black suitcase"}'),
            answer("Only Rs 100!"),
            answer("It is Rs 5,900."),
        ]
    )

    reply, messages = run_agent(llm)

    assert reply == AgentReply("It is Rs 5,900.")
    assert "Rs 100" in str(llm.sent[2][-1].get("content"))  # the model was told what is wrong
    roles = []
    for message in messages:
        roles.append(message["role"])
    assert roles == ["user", "assistant", "tool", "assistant"]  # the blocked draft is gone


def test_next_model_starts_the_reply_again_when_the_first_fails():
    first = ScriptedLLM(
        [asks_for("search_products", '{"query": "bag"}'), LLMUnavailableError("rate limited")]
    )
    second = ScriptedLLM([answer("Hello!")])

    reply, messages = run_agent(first, second)

    assert reply == AgentReply("Hello!")
    assert second.sent == [[{"role": "user", "content": "Black suitcase?"}]]
    assert len(messages) == 2


def test_error_is_raised_when_every_model_fails():
    first = ScriptedLLM([LLMUnavailableError("down")])
    second = ScriptedLLM([LLMError("bad key")])

    with pytest.raises(LLMError, match="bad key"):
        run_agent(first, second)


def test_error_is_raised_when_no_model_is_configured():
    with pytest.raises(LLMError, match="No model"):
        run_agent()


def test_slow_model_is_stopped(monkeypatch):
    class SlowLLM(ScriptedLLM):
        async def generate(self, messages, tools=None, prompt=None) -> LLMResult:
            await asyncio.sleep(5)
            return answer("Too late")

    monkeypatch.setattr(settings, "agent_turn_seconds", 0.05)

    with pytest.raises(LLMUnavailableError):
        run_agent(SlowLLM([]))


def test_customers_budget_can_be_repeated_when_products_match_it():
    llm = ScriptedLLM(
        [
            asks_for("search_products", '{"query": "black suitcase", "max_price": 6000}'),
            answer("Under Rs 6,000 we have the Everest, Rs 5,900."),
        ]
    )

    reply, _messages = run_agent(llm)

    assert reply.handoff_reason is None


def test_price_the_customer_demands_is_blocked():
    llm = ScriptedLLM(
        [
            asks_for("search_products", '{"query": "suitcase", "max_price": 100}'),
            answer("OK, Rs 100!"),
            answer("Rs 100 it is."),
        ]
    )

    reply, _messages = run_agent(llm)

    assert reply.handoff_reason is not None
