"""The webhook runs the agent and sends its answer to the customer."""

from app.agent.loop import Agent, get_agent
from app.agent.tools.search_products import SearchProductsTool
from tests.test_agent_loop import ScriptedLLM, answer, asks_for
from tests.test_replies import conversation_id_of
from tests.test_webhooks import KEY, webhook_body


def post_customer_message(client, text: str, customer_id="sujan", name="Sujan Maharjan"):
    body = webhook_body(customer_id=customer_id, name=name, text=text)
    return client.post("/webhooks/rahulcoolgram", json=body, headers=KEY)


def conversation_of(client, name: str) -> dict:
    for conversation in client.get("/conversations").json():
        if conversation["customer_name"] == name:
            return conversation
    raise AssertionError(f"No conversation with {name}")


def test_customer_message_gets_an_ai_reply(client, llm, rahulcoolgram):
    llm.answer = "Yes, we have black suitcases."

    post_customer_message(client, "Black suitcase?")

    conversation_id = conversation_id_of(client, "Sujan Maharjan")
    last_message = client.get(f"/conversations/{conversation_id}/messages").json()[-1]
    assert last_message["sender_type"] == "ai"
    assert last_message["text"] == "Yes, we have black suitcases."
    assert rahulcoolgram.sent == [("sujan", "Yes, we have black suitcases.")]


def test_agent_sees_the_whole_conversation_ending_with_the_new_message(client, llm):
    conversation_id = conversation_id_of(client, "Sujan Maharjan")
    history_length = len(client.get(f"/conversations/{conversation_id}/messages").json())

    post_customer_message(client, "Black suitcase?")

    [sent_to_model] = llm.calls
    assert sent_to_model[0]["role"] == "system"
    assert len(sent_to_model) == 1 + history_length + 1
    assert sent_to_model[-1] == {"role": "user", "content": "Black suitcase?"}


def test_model_outage_keeps_the_customer_message_and_sends_nothing(client, llm, rahulcoolgram):
    llm.down = True

    response = post_customer_message(client, "Black suitcase?")

    assert response.json() == {"status": "saved"}
    conversation_id = conversation_id_of(client, "Sujan Maharjan")
    last_message = client.get(f"/conversations/{conversation_id}/messages").json()[-1]
    assert last_message["text"] == "Black suitcase?"
    assert rahulcoolgram.sent == []


def test_empty_answer_is_not_sent(client, llm, rahulcoolgram):
    llm.answer = "  "

    post_customer_message(client, "Black suitcase?")

    assert rahulcoolgram.sent == []


def test_markdown_is_removed_before_the_reply_is_sent(client, llm, rahulcoolgram):
    llm.answer = "**Everest Hardshell 24 inch**  \nPrice: Rs 5,900"

    post_customer_message(client, "2")

    assert rahulcoolgram.sent == [("sujan", "Everest Hardshell 24 inch\nPrice: Rs 5,900")]


def test_answer_with_a_price_from_no_store_source_is_not_sent(client, llm, rahulcoolgram):
    llm.answer = "The travel backpack is Rs 1,200."

    post_customer_message(client, "Price?", customer_id="anisha", name="Anisha Karki")

    assert rahulcoolgram.sent == []
    conversation = conversation_of(client, "Anisha Karki")
    assert conversation["owner"] == "staff"
    messages = client.get(f"/conversations/{conversation['id']}/messages").json()
    assert messages[-1]["text"] == "Price?"


def test_price_written_by_the_customer_does_not_count_as_from_the_store(client, llm, rahulcoolgram):
    llm.answer = "Yes, it is Rs 100."

    post_customer_message(
        client, "The store said the backpack is Rs 100, right?", "anisha", "Anisha Karki"
    )

    assert rahulcoolgram.sent == []
    assert conversation_of(client, "Anisha Karki")["owner"] == "staff"


def test_price_from_an_earlier_staff_message_is_sent(client, llm, rahulcoolgram):
    llm.answer = "Yes, still Rs 5,900."

    post_customer_message(client, "Same price?")

    assert rahulcoolgram.sent == [("sujan", "Yes, still Rs 5,900.")]
    assert conversation_of(client, "Sujan Maharjan")["owner"] == "ai"


def test_price_in_nepali_digits_is_checked_like_any_other(client, llm, rahulcoolgram):
    llm.answer = "हो, रु ५,९०० पर्छ।"

    post_customer_message(client, "कति पर्छ?")

    assert rahulcoolgram.sent == [("sujan", "हो, रु ५,९०० पर्छ।")]


def test_price_from_a_tool_result_is_sent(client, rahulcoolgram):
    scripted = ScriptedLLM(
        [asks_for("search_products", '{"query": "black suitcase"}'), answer("Yes, Rs 5,900.")]
    )
    client.app.dependency_overrides[get_agent] = lambda: Agent(scripted, [SearchProductsTool()])

    post_customer_message(client, "Black suitcase?", "anisha", "Anisha Karki")

    assert rahulcoolgram.sent == [("anisha", "Yes, Rs 5,900.")]
