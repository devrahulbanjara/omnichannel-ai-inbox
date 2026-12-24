"""Run log, memory, summaries, handoff and staff tools, over the HTTP API."""

import asyncio
import uuid

import pytest

from app.agent.factory import build_agent
from app.agent.guardrails.base import GuardrailContext
from app.agent.guardrails.promise import PromiseGuardrail
from app.agent.guardrails.script import ScriptGuardrail
from app.agent.loop import STAFF_WILL_REPLY
from app.agent.routing import ModelRouter
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.privacy import hide_in, hide_personal_data
from app.jobs import tasks
from app.llm.base import LLM, LLMResult, ToolCall
from app.llm.recording import RecordingLLM
from app.models import Conversation
from app.services.summary import SummaryService
from tests.conftest import FakeLLM, run_jobs
from tests.test_agent_reply import post_customer_message
from tests.test_jobs import run_sql, sujans_last_message
from tests.test_replies import assign_to_staff, conversation_id_of


class ToolCallingLLM(LLM):
    """Calls one tool, then answers."""

    name = "tool-caller"

    def __init__(self, tool: str, arguments: str) -> None:
        self.tool = tool
        self.arguments = arguments
        self.prompts: list[list] = []

    async def generate(self, messages, tools=None, prompt=None) -> LLMResult:
        self.prompts.append(list(messages))
        if messages[-1]["role"] == "tool":
            return LLMResult("Noted!", [], 20, 5, 0, self.name)
        return LLMResult(None, [ToolCall("1", self.tool, self.arguments)], 10, 5, 0, self.name)


def use_model(monkeypatch, llm: LLM) -> None:
    agent = build_agent(ModelRouter(RecordingLLM(llm), None))
    monkeypatch.setattr(tasks, "get_agent", lambda: agent)


def sujan(client) -> dict:
    for conversation in client.get("/conversations").json():
        if conversation["customer_name"] == "Sujan Maharjan":
            return conversation
    raise AssertionError("conversation not found")


def test_every_step_of_a_run_is_saved_without_personal_data(client, monkeypatch):
    use_model(monkeypatch, ToolCallingLLM("search_products", '{"query": "suitcase"}'))

    post_customer_message(client, "suitcase? my number is 9841527390")

    [run] = client.get(f"/conversations/{sujan(client)['id']}/ai-runs").json()
    assert run["outcome"] == "answered"
    assert run["route"] == "complex"  # an earlier question waits too
    assert run["reply_id"] == sujans_last_message(client)["id"]
    assert (run["input_tokens"], run["output_tokens"]) == (30, 10)
    assert run["context_tokens"]["store_info"] > 50

    detail = client.get(f"/ai-runs/{run['id']}")
    kinds = []
    for step in detail.json()["steps"]:
        kinds.append((step["kind"], step["name"]))
    assert kinds == [
        ("model", "tool-caller"),
        ("tool", "search_products"),
        ("model", "tool-caller"),
    ]
    assert "9841527390" not in detail.text
    assert "[phone]" in detail.text


def test_content_is_not_saved_when_switched_off(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_log_content", False)
    use_model(monkeypatch, ToolCallingLLM("search_products", '{"query": "suitcase"}'))

    post_customer_message(client, "suitcase?")

    assert run_sql("SELECT count(*) FROM ai_run_steps WHERE request IS NOT NULL") == [(0,)]
    assert run_sql("SELECT count(*) FROM ai_run_steps") == [(3,)]


def test_old_content_is_deleted_and_numbers_stay(client, monkeypatch):
    use_model(monkeypatch, ToolCallingLLM("search_products", '{"query": "suitcase"}'))
    post_customer_message(client, "suitcase?")
    run_sql("UPDATE ai_runs SET created_at = now() - interval '31 days'")

    async def clean_up():
        async with tasks.job_queue.open_async():
            await tasks.clean_up(0)

    client.portal.call(clean_up)

    assert run_sql("SELECT count(*) FROM ai_run_steps WHERE request IS NOT NULL") == [(0,)]
    assert run_sql("SELECT sum(input_tokens) FROM ai_run_steps") == [(30,)]


def test_request_id_of_the_webhook_reaches_the_run(client):
    from tests.test_webhooks import signed, webhook_body

    request = signed(webhook_body(customer_id="sujan", text="hi"))
    request["headers"]["X-Request-ID"] = "trace-me"
    client.post("/webhooks/rahulcoolgram", **request)

    assert run_sql("SELECT request_id FROM ai_runs") == [("trace-me",)]


def test_tool_can_hand_the_chat_to_staff_with_a_reason(client, monkeypatch, rahulcoolgram):
    use_model(monkeypatch, ToolCallingLLM("hand_to_staff", '{"reason": "complaint"}'))

    post_customer_message(client, "it came with a scratch")

    assert rahulcoolgram.sent == [("sujan", STAFF_WILL_REPLY)]
    assert sujan(client)["owner"] == "staff"
    assert sujan(client)["handoff_reason"] == "complaint"


def test_asking_for_a_person_needs_no_model(client, llm):
    post_customer_message(client, "I want to talk to a human")

    assert llm.calls == []
    assert sujan(client)["handoff_reason"] == "customer_asked"

    client.put(f"/conversations/{sujan(client)['id']}/owner", json={"owner": "ai"})
    assert sujan(client)["handoff_reason"] is None


def test_customer_fact_is_remembered_updated_and_forgotten(client, monkeypatch):
    for size in ["EU 41", "EU 42"]:
        arguments = f'{{"kind": "shoe_size", "value": "{size}"}}'
        use_model(monkeypatch, ToolCallingLLM("remember_customer", arguments))
        post_customer_message(client, f"my shoes are {size}")
    url = f"/conversations/{sujan(client)['id']}/customer-facts"
    [fact] = client.get(url).json()
    assert (fact["kind"], fact["value"]) == ("shoe_size", "EU 42")

    model = ToolCallingLLM("search_products", '{"query": "shoe"}')
    use_model(monkeypatch, model)
    post_customer_message(client, "shoes?")
    assert "shoe size: EU 42" in model.prompts[0][0]["content"]

    assert client.delete(f"{url}/{fact['id']}").status_code == 204
    assert client.get(url).json() == []


@pytest.mark.parametrize("value", ["9841527390", "a@b.com", "house 445566"])
def test_contact_data_is_not_remembered(client, monkeypatch, value):
    arguments = f'{{"kind": "city", "value": "{value}"}}'
    use_model(monkeypatch, ToolCallingLLM("remember_customer", arguments))

    post_customer_message(client, "remember this")

    assert client.get(f"/conversations/{sujan(client)['id']}/customer-facts").json() == []


def test_long_chat_is_summarized_and_the_newest_messages_stay(client, llm):
    client.worker_running = False
    for number in range(12):
        post_customer_message(client, f"message {number} " + "word " * 180)
    summarizer = FakeLLM()
    summarizer.answer = "The customer wants a black suitcase."
    conversation_id = uuid.UUID(conversation_id_of(client, "Sujan Maharjan"))

    async def shorten() -> bool:
        async with SessionLocal() as session:
            conversation = await session.get_one(Conversation, conversation_id)
            return await SummaryService(session, summarizer).shorten_history(conversation)

    assert asyncio.run(shorten()) is True
    assert asyncio.run(shorten()) is False
    client.portal.call(run_jobs)

    [sent] = llm.calls
    assert "The customer wants a black suitcase." in sent[0]["content"]
    assert "message 11" in sent[-1]["content"]
    assert "message 3 " not in sent[-1]["content"]


def test_ai_switch_stops_new_answers(client, llm):
    client.put("/organization/ai", json={"ai_enabled": False})

    post_customer_message(client, "Black suitcase?")

    assert llm.calls == []


def test_store_info_is_used_by_the_agent_and_its_prices_are_trusted(client, llm, rahulcoolgram):
    body = {"topic": "Gift wrap", "text": "Rs 150 per item."}
    assert client.put("/organization/info", json=body).status_code == 200
    llm.answer = "Gift wrap costs Rs 150."

    post_customer_message(client, "gift wrap?")

    assert "Gift wrap: Rs 150 per item." in llm.calls[0][0]["content"]
    assert rahulcoolgram.sent == [("sujan", "Gift wrap costs Rs 150.")]


def test_resolved_chat_opens_again_with_the_ai_when_the_customer_writes(client):
    conversation_id = sujan(client)["id"]
    assign_to_staff(client, conversation_id)
    client.put(f"/conversations/{conversation_id}/status", json={"status": "resolved"})
    assert sujan(client)["status"] == "resolved"

    post_customer_message(client, "one more thing")

    assert sujan(client)["status"] == "open"
    assert sujan(client)["owner"] == "ai"


def test_notes_labels_and_quick_replies(client, llm):
    url = f"/conversations/{sujan(client)['id']}"
    client.post(f"{url}/notes", json={"text": "Regular customer"})
    client.put(f"{url}/labels", json={"labels": ["vip", "bulk", "vip"]})
    client.post("/organization/quick-replies", json={"title": "Bye", "text": "See you!"})
    again = client.post("/organization/quick-replies", json={"title": "Bye", "text": "x"})

    assert client.get(f"{url}/notes").json()[0]["text"] == "Regular customer"
    assert sujan(client)["labels"] == ["bulk", "vip"]
    assert again.status_code == 409

    post_customer_message(client, "hello?")
    assert "Regular customer" not in str(llm.calls)


def test_suggestion_is_a_draft_and_nothing_is_sent(client, llm, rahulcoolgram):
    conversation_id = sujan(client)["id"]
    assign_to_staff(client, conversation_id)
    post_customer_message(client, "Black suitcase?")
    llm.answer = "Yes, we have it."

    response = client.post(f"/conversations/{conversation_id}/suggestion")

    assert response.json() == {"text": "Yes, we have it."}
    assert rahulcoolgram.sent == []


def test_personal_data_is_hidden_everywhere_in_the_data():
    assert hide_personal_data("call +977 98415-27390 or a.b@c.com") == "call [phone] or [email]"
    assert hide_in({"a": ["9841527390", 5]}) == {"a": ["[phone]", 5]}
    assert hide_personal_data("Rs 5,900 for 24 inch") == "Rs 5,900 for 24 inch"


@pytest.mark.parametrize(
    ("question", "reply", "allowed"),
    [
        ("kati ho?", "यो Rs 5,900 हो", False),
        ("kati ho?", "Yo Rs 5,900 ho", True),
        ("कति हो?", "It is Rs 5,900", False),
        ("कति हो?", "Everest Hardshell को मूल्य Rs 5,900 हो", True),
        ("2", "Yo Rs 5,900 ho", True),
    ],
)
def test_reply_uses_the_customers_script(question, reply, allowed):
    result = asyncio.run(ScriptGuardrail().check(reply, GuardrailContext("c", question)))
    assert (result.problem is None) == allowed


@pytest.mark.parametrize(
    ("reply", "allowed"),
    [
        ("I'll reserve it for you.", False),
        ("We have already refunded you", False),
        ("Ma discount garidinchu", False),
        ("We have a refund rule: only damaged items.", True),
        ("Prices are fixed, so there is no discount.", True),
    ],
)
def test_promises_without_a_tool_are_blocked(reply, allowed):
    result = asyncio.run(PromiseGuardrail().check(reply, GuardrailContext("c")))
    assert (result.problem is None) == allowed
