import asyncio
import json
import time
import uuid

from sqlalchemy import func, select

from app.channels.signature import sign
from app.core.config import settings
from app.core.database import SessionLocal
from app.models import WebhookEvent
from tests.test_replies import message_texts


def signed(body: dict, timestamp: int | None = None, secret: str | None = None) -> dict:
    """The request arguments of a webhook signed like RahulCoolGram does it."""
    content = json.dumps(body).encode()
    sent_at = str(timestamp or int(time.time()))
    secret = secret or settings.rahulcoolgram_webhook_secret
    return {
        "content": content,
        "headers": {
            "Content-Type": "application/json",
            "X-RahulCoolGram-Timestamp": sent_at,
            "X-RahulCoolGram-Signature": sign(secret, sent_at, content),
        },
    }


def webhook_body(customer_id="prabin", name="Prabin Gurung", message_id=None, text="Namaste"):
    message_id = message_id or str(uuid.uuid4())
    return {
        "type": "message",
        "event_id": f"event-{message_id}",
        "message_id": message_id,
        "customer": {"id": customer_id, "name": name, "username": "prabin.grg"},
        "text": text,
        "sent_at": "2026-10-26T10:00:00Z",
    }


def count_webhook_events() -> int:
    async def count():
        async with SessionLocal() as session:
            result = await session.execute(select(func.count()).select_from(WebhookEvent))
            return result.scalar_one()

    return asyncio.run(count())


def test_unsigned_webhook_is_rejected_with_401(client):
    response = client.post("/webhooks/rahulcoolgram", json=webhook_body())

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_changed_body_is_rejected(client):
    request = signed(webhook_body(text="Hi"))
    request["content"] = request["content"].replace(b"Hi", b"Yo")

    response = client.post("/webhooks/rahulcoolgram", **request)

    assert response.status_code == 401
    assert count_webhook_events() == 0


def test_old_webhook_cannot_be_sent_again(client):
    an_hour_ago = int(time.time()) - 3600

    response = client.post("/webhooks/rahulcoolgram", **signed(webhook_body(), an_hour_ago))

    assert response.status_code == 401


def test_read_event_marks_the_reply_as_read(client):
    client.post("/webhooks/rahulcoolgram", **signed(webhook_body()))
    body = {"type": "read", "event_id": "read-1", "message_ids": ["rcg-1"]}

    response = client.post("/webhooks/rahulcoolgram", **signed(body))

    assert response.status_code == 200
    conversation_id = client.get("/conversations").json()[0]["id"]
    last_message = client.get(f"/conversations/{conversation_id}/messages").json()[-1]
    assert last_message["delivery_status"] == "read"


def test_read_event_for_an_unknown_message_is_refused_so_it_is_sent_again(client):
    body = {"type": "read", "event_id": "read-1", "message_ids": ["nope"]}

    response = client.post("/webhooks/rahulcoolgram", **signed(body))

    assert response.status_code == 404
    assert count_webhook_events() == 0


def test_first_message_from_a_new_customer_starts_a_conversation(client):
    response = client.post("/webhooks/rahulcoolgram", **signed(webhook_body(text="Namaste")))

    assert response.json() == {"status": "saved"}
    newest = client.get("/conversations").json()[0]
    assert newest["customer_name"] == "Prabin Gurung"
    assert newest["channel"] == "rahulcoolgram"
    [message, ai_reply] = client.get(f"/conversations/{newest['id']}/messages").json()
    assert message["text"] == "Namaste"
    assert message["sender_type"] == "customer"
    assert message["direction"] == "in"
    assert ai_reply["sender_type"] == "ai"


def test_known_customer_continues_their_conversation(client):
    before = len(client.get("/conversations").json())

    client.post(
        "/webhooks/rahulcoolgram",
        **signed(webhook_body(customer_id="sujan", name="Sujan Maharjan", text="Still there?")),
    )

    conversations = client.get("/conversations").json()
    assert len(conversations) == before
    assert conversations[0]["customer_name"] == "Sujan Maharjan"
    texts = message_texts(client, f"/conversations/{conversations[0]['id']}/messages")
    assert "Still there?" in texts


def test_resent_webhook_saves_the_message_once_and_replies_once(client, llm):
    body = webhook_body(message_id="rcg-123")

    first = client.post("/webhooks/rahulcoolgram", **signed(body))
    second = client.post("/webhooks/rahulcoolgram", **signed(body))

    assert first.json() == {"status": "saved"}
    assert second.json() == {"status": "duplicate"}
    conversation_id = client.get("/conversations").json()[0]["id"]
    texts = message_texts(client, f"/conversations/{conversation_id}/messages")
    assert texts == ["Namaste", llm.answer]
    assert count_webhook_events() == 1
    assert len(llm.calls) == 1


def test_signature_with_non_ascii_characters_is_rejected_with_401(client):
    request = signed(webhook_body())
    request["headers"]["X-RahulCoolGram-Signature"] = "sha256=\u00e9".encode("latin-1")

    response = client.post("/webhooks/rahulcoolgram", **request)

    assert response.status_code == 401
