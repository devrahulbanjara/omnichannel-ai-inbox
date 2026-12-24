"""The webhook runs the agent and sends its answer to the customer."""

from app.agent.loop import STAFF_WILL_REPLY
from app.core.config import settings
from tests.test_replies import conversation_id_of
from tests.test_webhooks import signed, webhook_body


def post_customer_message(client, text: str):
    body = webhook_body(customer_id="sujan", name="Sujan Maharjan", text=text)
    return client.post("/webhooks/rahulcoolgram", **signed(body))


def test_customer_message_gets_an_ai_reply(client, llm, rahulcoolgram):
    llm.answer = "Yes, we have black suitcases."

    post_customer_message(client, "Black suitcase?")

    conversation_id = conversation_id_of(client, "Sujan Maharjan")
    last_message = client.get(f"/conversations/{conversation_id}/messages").json()[-1]
    assert last_message["sender_type"] == "ai"
    assert last_message["text"] == "Yes, we have black suitcases."
    assert rahulcoolgram.sent == [("sujan", "Yes, we have black suitcases.")]


def test_agent_sees_the_conversation_and_every_message_that_waits_for_an_answer(client, llm):
    post_customer_message(client, "Black suitcase?")

    [sent_to_model] = llm.calls
    roles = []
    for message in sent_to_model:
        roles.append(message["role"])
    assert roles == ["system", "user", "assistant", "user"]
    waiting = "Can you deliver to Baneshwor?\nBlack suitcase?"
    assert sent_to_model[-1] == {"role": "user", "content": waiting}


def owner_of_sujans_conversation(client) -> str:
    conversation_id = conversation_id_of(client, "Sujan Maharjan")
    for conversation in client.get("/conversations").json():
        if conversation["id"] == conversation_id:
            return conversation["owner"]
    raise AssertionError("conversation not found")


def test_customer_is_told_and_staff_take_over_when_no_model_works(client, llm, rahulcoolgram):
    llm.down = True

    response = post_customer_message(client, "Black suitcase?")

    assert response.json() == {"status": "saved"}
    assert rahulcoolgram.sent == [("sujan", STAFF_WILL_REPLY)]
    assert owner_of_sujans_conversation(client) == "staff"


def test_conversation_goes_to_staff_when_the_model_keeps_giving_a_bad_answer(
    client, llm, rahulcoolgram
):
    llm.answer = "Special price only for you: Rs 50!"

    post_customer_message(client, "Give me a discount")

    assert len(llm.calls) == 2  # the first draft and one correction
    assert rahulcoolgram.sent == [("sujan", STAFF_WILL_REPLY)]
    assert owner_of_sujans_conversation(client) == "staff"


def test_too_many_messages_go_to_staff_without_calling_the_model(client, llm, rahulcoolgram):
    limit = settings.agent_messages_per_minute
    for number in range(limit + 1):
        post_customer_message(client, f"Message {number}")

    assert len(llm.calls) == limit
    assert rahulcoolgram.sent[-1] == ("sujan", STAFF_WILL_REPLY)
    assert owner_of_sujans_conversation(client) == "staff"


def test_markdown_is_removed_before_the_reply_is_sent(client, llm, rahulcoolgram):
    llm.answer = "**Langtang Softside Trolley**  \nPrice: Rs 5,900"

    post_customer_message(client, "2")

    assert rahulcoolgram.sent == [("sujan", "Langtang Softside Trolley\nPrice: Rs 5,900")]


def test_price_written_by_the_customer_does_not_count_as_from_the_store(client, llm, rahulcoolgram):
    llm.answer = "Yes, it is Rs 150."

    post_customer_message(client, "The store said the backpack is Rs 150, right?")

    for _customer, text in rahulcoolgram.sent:
        assert "Rs 150" not in text
