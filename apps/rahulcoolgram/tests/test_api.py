import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

import main
import webhooks
from faults import Faults, set_faults
from settings import settings

KEY = {"X-RahulCoolGram-Key": "dev-secret"}


class FakeOmnichannelAPI:
    """Stands in for our omnichannel API: records what RahulCoolGram forwards to it."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.down = False

    def handle(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("connection refused")
        self.requests.append(request)
        return httpx.Response(200)


@pytest.fixture
def omnichannel(monkeypatch):
    fake = FakeOmnichannelAPI()

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        webhooks.httpx,
        "AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(fake.handle), **kwargs),
    )
    return fake


@pytest.fixture
def client(tmp_path, monkeypatch, omnichannel):
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "test.db"))
    monkeypatch.setattr(settings, "rahulcoolgram_api_key", "dev-secret")
    monkeypatch.setattr(settings, "webhook_poll_seconds", 3600)  # tests send events themselves
    set_faults(Faults())
    with TestClient(main.app) as test_client:  # "with" runs startup, which creates the DB
        yield test_client


def test_home_page_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "RahulCoolGram" in response.text


def test_lists_seeded_customers(client):
    customers = client.get("/api/customers").json()
    assert len(customers) == 5
    assert customers[0] == {
        "id": "sujan",
        "name": "Sujan Maharjan",
        "username": "sujan.mhj",
        "avatar": "/static/avatars/sujan.svg",
    }


def send_events(client):
    client.portal.call(webhooks.send_due_events)


def test_customer_message_is_saved_and_sent_as_a_signed_event(client, omnichannel):
    response = client.post("/api/customers/bikash/messages", json={"text": "dai yo kati ho?"})
    message = response.json()
    assert response.status_code == 201
    [saved] = client.get("/api/customers/bikash/messages").json()
    assert saved["text"] == "dai yo kati ho?"

    send_events(client)

    [request] = omnichannel.requests
    body = json.loads(request.content)
    assert body.pop("event_id")
    assert body == {
        "type": "message",
        "message_id": message["id"],
        "customer": {"id": "bikash", "name": "Bikash Thapa", "username": "bikash_thapa"},
        "text": "dai yo kati ho?",
        "payload": None,
        "sent_at": message["sent_at"],
    }
    timestamp = request.headers["X-RahulCoolGram-Timestamp"]
    signature = request.headers["X-RahulCoolGram-Signature"]
    assert signature == webhooks.sign("dev-webhook-secret", timestamp, request.content)


def test_event_is_sent_again_until_it_is_accepted(client, omnichannel, monkeypatch):
    omnichannel.down = True
    client.post("/api/customers/sujan/messages", json={"text": "first"})
    client.post("/api/customers/sujan/messages", json={"text": "second"})
    send_events(client)
    send_events(client)  # not due yet
    assert omnichannel.requests == []

    omnichannel.down = False
    now = time.time()
    monkeypatch.setattr(main.db.time, "time", lambda: now + 5)
    send_events(client)
    send_events(client)
    send_events(client)

    texts = []
    for request in omnichannel.requests:
        texts.append(json.loads(request.content)["text"])
    assert texts == ["first", "second"]


def test_duplicate_switch_sends_the_same_event_twice(client, omnichannel):
    client.put("/api/faults", json={"duplicate_webhooks": True})
    client.post("/api/customers/sujan/messages", json={"text": "hi"})
    send_events(client)

    first, second = omnichannel.requests
    assert first.content == second.content


def test_read_receipt_is_sent_once(client, omnichannel):
    body = {"customer_id": "sujan", "text": "Namaste!"}
    message_id = client.post("/api/store/messages", json=body, headers=KEY).json()["message_id"]

    assert client.post("/api/customers/sujan/seen").json() == {"new_messages": 1}
    assert client.post("/api/customers/sujan/seen").json() == {"new_messages": 0}
    send_events(client)

    [request] = omnichannel.requests
    event = json.loads(request.content)
    assert event["type"] == "read"
    assert event["message_ids"] == [message_id]


def test_same_idempotency_key_saves_one_message_even_if_the_answer_was_lost(client):
    client.put("/api/faults", json={"lost_answers": 1})
    body = {"customer_id": "sujan", "text": "Namaste!"}
    headers = {**KEY, "Idempotency-Key": "reply-1"}

    first = client.post("/api/store/messages", json=body, headers=headers)
    second = client.post("/api/store/messages", json=body, headers=headers)

    assert first.status_code == 504
    assert second.status_code == 201
    [message] = client.get("/api/customers/sujan/messages").json()
    assert message["id"] == second.json()["message_id"]


def test_outage_and_rate_limit_switches(client):
    client.put("/api/faults", json={"outage_sends": 1, "busy_sends": 1})
    body = {"customer_id": "sujan", "text": "hi"}

    outage = client.post("/api/store/messages", json=body, headers=KEY)
    busy = client.post("/api/store/messages", json=body, headers=KEY)
    normal = client.post("/api/store/messages", json=body, headers=KEY)

    assert outage.status_code == 503
    assert busy.status_code == 429
    assert busy.headers["Retry-After"] == "2"
    assert normal.status_code == 201


def test_store_reply_shows_up_in_the_chat(client):
    response = client.post(
        "/api/store/messages", json={"customer_id": "sujan", "text": "Namaste!"}, headers=KEY
    )
    assert response.status_code == 201
    message_id = response.json()["message_id"]

    [message] = client.get("/api/customers/sujan/messages").json()
    assert message["id"] == message_id
    assert message["sender"] == "store"
    assert message["text"] == "Namaste!"


def test_store_reply_needs_the_right_key(client):
    body = {"customer_id": "sujan", "text": "hi"}
    assert client.post("/api/store/messages", json=body).status_code == 401
    wrong = {"X-RahulCoolGram-Key": "nope"}
    assert client.post("/api/store/messages", json=body, headers=wrong).status_code == 401


def test_unknown_customer_is_404(client):
    assert client.get("/api/customers/nobody/messages").status_code == 404
    body = {"customer_id": "nobody", "text": "hi"}
    assert client.post("/api/store/messages", json=body, headers=KEY).status_code == 404


def test_empty_message_is_rejected(client):
    assert client.post("/api/customers/sujan/messages", json={"text": ""}).status_code == 422


def test_tapped_button_sends_its_payload(client, omnichannel):
    buttons = [{"title": "Yes", "payload": "confirm:1"}]
    body = {"customer_id": "sujan", "text": "Order?", "buttons": buttons}
    client.post("/api/store/messages", json=body, headers=KEY)
    [message] = client.get("/api/customers/sujan/messages").json()
    assert message["buttons"] == buttons

    client.post("/api/customers/sujan/messages", json={"text": "Yes", "payload": "confirm:1"})
    send_events(client)

    assert json.loads(omnichannel.requests[0].content)["payload"] == "confirm:1"


def test_payment_is_reported_once_and_can_be_looked_up(client, omnichannel):
    key = {"X-Wallet-Key": "dev-wallet-key"}
    body = {"reference": "order-1", "amount": 6000, "description": "Order #1"}
    payment = client.post("/wallet/api/payments", json=body, headers=key).json()
    again = client.post("/wallet/api/payments", json=body, headers=key).json()
    assert again["id"] == payment["id"]
    assert "Rs 6,000" in client.get(f"/wallet/pay/{payment['id']}").text

    client.post(f"/wallet/pay/{payment['id']}")
    client.post(f"/wallet/pay/{payment['id']}/cancel")  # too late, already paid
    send_events(client)
    send_events(client)

    [request] = omnichannel.requests
    assert str(request.url) == settings.wallet_webhook_url
    assert json.loads(request.content)["payment_id"] == payment["id"]
    found = client.get(f"/wallet/api/payments/{payment['id']}", headers=key).json()
    assert found["status"] == "completed"
    assert client.get(f"/wallet/api/payments/{payment['id']}").status_code == 401


def test_rahulchat_allows_only_templates_after_24_hours(client, monkeypatch):
    token = {"Authorization": "Bearer dev-secret"}
    body = {"to": "9841000001", "body": "Hello"}
    assert client.post("/rahulchat/v1/send", json=body, headers=token).status_code == 403

    client.post("/rahulchat/api/chats/9841000001", json={"text": "hi"})
    assert client.post("/rahulchat/v1/send", json=body, headers=token).status_code == 200

    monkeypatch.setattr(main.rahulchat, "REPLY_WINDOW", main.rahulchat.timedelta(0))
    assert client.post("/rahulchat/v1/send", json=body, headers=token).status_code == 403
    template = {**body, "template": "follow_up"}
    assert client.post("/rahulchat/v1/send", json=template, headers=token).status_code == 200


def test_product_cards_reach_the_customer(client):
    card = {"title": "Duffel", "price": "Rs 2,400", "image_url": "http://localhost:8000/x.svg"}
    body = {"customer_id": "sujan", "text": "Here it is", "cards": [card]}
    assert client.post("/api/store/messages", json=body, headers=KEY).status_code == 201
    assert client.get("/api/customers/sujan/messages").json()[-1]["cards"] == [card]

    body["cards"] = [{**card, "image_url": "javascript:alert(1)"}]
    assert client.post("/api/store/messages", json=body, headers=KEY).status_code == 422
