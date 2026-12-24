"""From offer to paid order. The model only fills in a form; code does the rest."""

import asyncio
import json
import uuid

import pytest

from app.agent.factory import build_agent, get_agent
from app.agent.guardrails.base import GuardrailContext
from app.agent.guardrails.promise import PromiseGuardrail
from app.agent.loop import STAFF_WILL_REPLY
from app.agent.routing import ModelRouter
from app.agent.tools.prepare_order import PrepareOrderArgs, PrepareOrderTool
from app.core.database import SessionLocal
from app.payments.wallet import WalletClient, WalletError, WalletPayment
from app.services.order import OrderProblem, OrderService
from tests.conftest import run_jobs
from tests.test_agent_reply import post_customer_message
from tests.test_ai_features import ToolCallingLLM, sujan, use_model
from tests.test_jobs import run_sql, sujans_last_message
from tests.test_replies import assign_to_staff
from tests.test_webhooks import signed, webhook_body

SKU = "HLC-01-BLACK-24INCH"  # Rs 5,900


class FakeWallet:
    def __init__(self) -> None:
        self.payments: dict[str, WalletPayment] = {}
        self.down = False

    async def create(self, _client, reference, amount, description) -> WalletPayment:
        if self.down:
            raise WalletError("down")
        payment = WalletPayment("pay_1", "pending", amount, reference, "http://wallet/pay_1")
        self.payments[payment.id] = payment
        return payment

    async def look_up(self, _client, payment_id) -> WalletPayment:
        return self.payments[payment_id]


@pytest.fixture(autouse=True)
def wallet(monkeypatch) -> FakeWallet:
    fake = FakeWallet()
    monkeypatch.setattr(WalletClient, "create", lambda *args: fake.create(*args))
    monkeypatch.setattr(WalletClient, "look_up", lambda *args: fake.look_up(*args))
    return fake


def set_stock(amount: int) -> None:
    run_sql(f"UPDATE product_variants SET stock = {amount} WHERE sku = '{SKU}'")


def stock() -> int:
    return run_sql(f"SELECT stock FROM product_variants WHERE sku = '{SKU}'")[0][0]


def say(client, text: str, customer: str = "sujan", payload: str | None = None):
    body = webhook_body(customer_id=customer, name=customer.title(), text=text)
    body["payload"] = payload
    return client.post("/webhooks/rahulcoolgram", **signed(body))


def order_form(**changes) -> str:
    form = {
        "items": [{"sku": SKU, "quantity": 1}],
        "recipient": "Sujan Maharjan",
        "phone": "9841527390",
        "city": "Patan",
        "address": "Kumaripati",
        "payment_method": "cod",
    }
    return json.dumps({**form, **changes})


def get_offer(client, monkeypatch, customer: str = "sujan", **changes) -> None:
    use_model(monkeypatch, ToolCallingLLM("prepare_order", order_form(**changes)))
    city = changes.get("city", "Patan")
    say(client, f"I want it. Sujan Maharjan, 9841527390, Kumaripati {city}", customer)


def test_offer_text_and_total_come_from_code(client, monkeypatch):
    set_stock(5)
    get_offer(client, monkeypatch, items=[{"sku": SKU, "quantity": 2}], city="Pokhara")

    text = sujans_last_message(client)["text"]
    assert "2 x Everest Hardshell Suitcase, 24 inch, Black - Rs 11,800" in text
    assert "Delivery: free" in text  # above Rs 10,000
    assert "Total: Rs 11,800" in text
    assert client.get("/orders").json() == []
    assert stock() == 5


def test_yes_places_the_order_and_a_second_yes_does_not(client, monkeypatch, llm):
    set_stock(5)
    get_offer(client, monkeypatch)
    say(client, "hunchha 👍")
    say(client, "yes")

    [order] = client.get("/orders").json()
    assert (order["number"], order["status"], order["total"]) == (1, "placed", 6000)
    assert stock() == 4


def test_tapping_the_button_twice_makes_one_order(client, monkeypatch, rahulcoolgram):
    set_stock(5)
    get_offer(client, monkeypatch)
    [(order_id,)] = run_sql("SELECT id FROM orders")
    for _ in range(2):
        say(client, "Yes, order it", payload=f"confirm:{order_id}")

    assert len(client.get("/orders").json()) == 1
    assert stock() == 4
    assert rahulcoolgram.sent[-1][1] == "Order #1 is already with us. Status: placed."


def test_yes_counts_only_right_after_the_offer(client, monkeypatch, llm):
    set_stock(5)
    get_offer(client, monkeypatch)
    use_model(monkeypatch, llm)
    say(client, "how long is delivery?")
    say(client, "yes")

    assert client.get("/orders").json() == []


def test_changed_offer_needs_a_new_yes(client, monkeypatch):
    set_stock(5)
    get_offer(client, monkeypatch)
    [(first_id,)] = run_sql("SELECT id FROM orders")
    get_offer(client, monkeypatch, items=[{"sku": SKU, "quantity": 2}])

    say(client, "Yes, order it", payload=f"confirm:{first_id}")

    assert client.get("/orders").json() == []
    assert "no longer valid" in sujans_last_message(client)["text"]


def test_other_customers_button_does_nothing(client, monkeypatch):
    set_stock(5)
    get_offer(client, monkeypatch)
    [(order_id,)] = run_sql("SELECT id FROM orders")

    say(client, "Yes", customer="anisha", payload=f"confirm:{order_id}")

    assert client.get("/orders").json() == []


@pytest.mark.parametrize(
    ("change", "words"),
    [
        (f"UPDATE product_variants SET price = 6500 WHERE sku = '{SKU}'", "price"),
        (f"UPDATE product_variants SET stock = 0 WHERE sku = '{SKU}'", "no longer in stock"),
        ("UPDATE orders SET expires_at = now() - interval '1 hour'", "no longer valid"),
    ],
)
def test_order_is_not_placed_when_the_offer_is_out_of_date(client, monkeypatch, change, words):
    set_stock(5)
    get_offer(client, monkeypatch)
    run_sql(change)

    say(client, "yes")

    assert client.get("/orders").json() == []
    assert words in sujans_last_message(client)["text"]


def test_two_buyers_of_the_last_item_make_one_order(client, monkeypatch):
    set_stock(1)
    get_offer(client, monkeypatch, "sujan")
    get_offer(client, monkeypatch, "anisha")
    order_ids = []
    for (order_id,) in run_sql("SELECT id FROM orders WHERE status = 'quoted'"):
        order_ids.append(order_id)
    assert len(order_ids) == 2

    async def place(order_id: uuid.UUID) -> str:
        async with SessionLocal() as session:
            try:
                await OrderService(session).place(order_id)
                await session.commit()
            except OrderProblem as exc:
                return str(exc)
            return "placed"

    async def both() -> list[str]:
        return await asyncio.gather(place(order_ids[0]), place(order_ids[1]))

    results = asyncio.run(both())

    assert results.count("placed") == 1
    assert stock() == 0


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"phone": "9800000000"}, "has not given this phone number"),
        ({"items": [{"sku": "FAKE", "quantity": 1}]}, "no product with SKU FAKE"),
        ({"items": [{"sku": SKU, "quantity": 9}]}, "Only 5 of"),
        ({"items": [{"sku": SKU, "quantity": 0}]}, "Invalid arguments"),
    ],
)
def test_wrong_forms_are_explained_to_the_model(client, monkeypatch, changes, problem):
    set_stock(5)
    model = ToolCallingLLM("prepare_order", order_form(**changes))
    use_model(monkeypatch, model)

    say(client, "I want it. Sujan Maharjan, 9841527390, Kumaripati Patan")

    assert problem in model.prompts[1][-1]["content"]
    assert run_sql("SELECT id FROM orders") == []


def pay_with_wallet(client, monkeypatch) -> None:
    set_stock(5)
    get_offer(client, monkeypatch, payment_method="wallet")
    say(client, "yes")


def wallet_callback(client) -> None:
    body = {"event_id": str(uuid.uuid4()), "payment_id": "pay_1", "status": "completed"}
    request = signed(body, secret="dev-wallet-secret")
    assert client.post("/webhooks/wallet", **request).status_code == 200


def payment_status(client) -> str:
    return client.get("/orders").json()[0]["payment"]["status"]


def test_wallet_order_is_paid_once_after_asking_the_wallet(
    client, monkeypatch, wallet, rahulcoolgram
):
    pay_with_wallet(client, monkeypatch)
    assert "http://wallet/pay_1" in sujans_last_message(client)["text"]

    wallet_callback(client)  # says "completed", but the wallet itself says "pending"
    assert payment_status(client) == "pending"

    wallet.payments["pay_1"].status = "completed"
    wallet_callback(client)
    wallet_callback(client)
    assert payment_status(client) == "paid"
    received = 0
    for _customer, text in rahulcoolgram.sent:
        received += "We received" in text
    assert received == 1


def test_forged_wallet_callback_is_refused(client, monkeypatch, wallet):
    pay_with_wallet(client, monkeypatch)
    wallet.payments["pay_1"].status = "completed"

    body = {"event_id": "x", "payment_id": "pay_1"}
    response = client.post("/webhooks/wallet", **signed(body, secret="guess"))

    assert response.status_code == 401
    assert payment_status(client) == "pending"


def test_wrong_amount_is_not_a_payment(client, monkeypatch, wallet):
    pay_with_wallet(client, monkeypatch)
    wallet.payments["pay_1"].status = "completed"
    wallet.payments["pay_1"].amount = 1

    wallet_callback(client)

    assert payment_status(client) == "pending"
    assert sujan(client)["handoff_reason"] == "payment_problem"


def expire(client) -> None:
    from app.jobs import tasks

    run_sql("UPDATE orders SET expires_at = now() - interval '1 minute' WHERE expires_at > now()")

    async def run():
        async with tasks.job_queue.open_async():
            await tasks.expire_unpaid_orders(0)

    client.portal.call(run)
    client.portal.call(run_jobs)


def test_unpaid_order_expires_and_late_money_needs_a_refund(client, monkeypatch, wallet):
    pay_with_wallet(client, monkeypatch)
    assert stock() == 4

    expire(client)
    assert client.get("/orders").json()[0]["status"] == "cancelled"
    assert stock() == 5
    assert "not paid in time" in sujans_last_message(client)["text"]

    wallet.payments["pay_1"].status = "completed"
    wallet_callback(client)
    assert payment_status(client) == "needs_refund"
    assert sujan(client)["handoff_reason"] == "payment_problem"


def test_order_stays_when_the_wallet_is_down(client, monkeypatch, wallet):
    wallet.down = True
    pay_with_wallet(client, monkeypatch)
    for _ in range(3):
        run_sql("UPDATE procrastinate_jobs SET scheduled_at = NULL WHERE status = 'todo'")
        client.portal.call(run_jobs)
    expire(client)

    assert client.get("/orders").json()[0]["status"] == "placed"
    assert STAFF_WILL_REPLY in sujans_last_message(client)["text"]


def test_transfer_waits_for_staff_and_a_code_works_once(client, monkeypatch):
    set_stock(5)
    get_offer(client, monkeypatch, payment_method="qr")
    say(client, "yes")
    say(client, "sent! fd-1a2b3c")
    order = client.get("/orders").json()[0]
    assert order["payment"]["status"] == "review"
    assert order["payment"]["transaction_code"] == "FD-1A2B3C"
    expire(client)  # stock stays held during the check
    assert client.get("/orders").json()[0]["status"] == "placed"

    url = f"/orders/{order['id']}"
    assert client.put(f"{url}/status", json={"status": "packed"}).status_code == 409
    approved = client.post(f"{url}/receipt", json={"approved": True})
    assert approved.json()["payment"]["status"] == "paid"
    assert client.post(f"{url}/receipt", json={"approved": True}).status_code == 409

    get_offer(client, monkeypatch, payment_method="qr")
    say(client, "yes")
    say(client, "FD-1A2B3C")
    assert payment_status(client) == "pending"
    assert sujan(client)["handoff_reason"] == "payment_problem"


def test_rejected_transfer_cancels_the_order(client, monkeypatch):
    set_stock(5)
    get_offer(client, monkeypatch, payment_method="qr")
    say(client, "yes")
    say(client, "FD-AAAAAA")
    order = client.get("/orders").json()[0]

    client.post(f"/orders/{order['id']}/receipt", json={"approved": False})

    assert client.get("/orders").json()[0]["status"] == "cancelled"
    assert stock() == 5


def test_staff_move_an_order_forward_and_cannot_skip(client, monkeypatch):
    set_stock(5)
    get_offer(client, monkeypatch)
    say(client, "yes")
    url = f"/orders/{client.get('/orders').json()[0]['id']}/status"

    assert client.put(url, json={"status": "shipped"}).status_code == 409
    for status in ["packed", "shipped", "delivered"]:
        assert client.put(url, json={"status": status}).json()["status"] == status
    assert client.put(url, json={"status": "cancelled"}).status_code == 409


def rahulchat(client, text: str, phone: str = "9841527390"):
    message_id = str(uuid.uuid4())
    entry = {
        "from": phone,
        "profile": {"name": "Sujan M."},
        "msg": {"id": message_id, "body": text},
    }
    body = {"object": "rahulchat", "event_id": f"e-{message_id}", "entry": entry}
    return client.post("/webhooks/rahulchat", **signed(body))


def test_second_channel_and_joining_one_customer(client, monkeypatch, llm, rahulchat_sent):
    set_stock(5)
    get_offer(client, monkeypatch)
    say(client, "yes")
    rahulchat(client, "hello from the other app")
    assert rahulchat_sent[0][0] == "9841527390"

    url = f"/conversations/{sujan(client)['id']}"
    [other] = client.get(f"{url}/same-customer").json()
    assert other["name"] == "Sujan M."
    body = {"other_customer_id": other["id"]}
    assert client.post(f"{url}/same-customer", json=body).status_code == 200

    names = []
    for conversation in client.get("/conversations").json()[:2]:
        names.append(conversation["customer_name"])
    assert names == ["Sujan Maharjan", "Sujan Maharjan"]


def test_only_a_template_can_be_sent_after_24_hours(client, llm, rahulchat_sent):
    rahulchat(client, "hello")
    conversation = client.get("/conversations").json()[0]
    assert conversation["reply_window_open"] is True
    assign_to_staff(client, conversation["id"])
    run_sql("UPDATE conversations SET last_customer_message_at = now() - interval '25 hours'")

    url = f"/conversations/{conversation['id']}"
    assert client.post(f"{url}/messages", json={"text": "Hi"}).status_code == 409
    assert client.post(f"{url}/template").status_code == 201
    assert rahulchat_sent[-1][2] == "follow_up"


def test_claiming_an_order_that_does_not_exist_is_blocked():
    guardrail = PromiseGuardrail()
    blocked = asyncio.run(guardrail.check("Your order has been placed!", GuardrailContext("c")))
    known = GuardrailContext("c", "", ["Order #1: placed, Rs 6,000"])
    allowed = asyncio.run(guardrail.check("Your order is confirmed.", known))
    assert blocked.problem is not None
    assert allowed.problem is None


def queue_message(client, text: str) -> None:
    """Sujan writes; the worker has not started on it yet."""
    client.worker_running = False
    say(client, text)
    client.worker_running = True


def get_transfer_order(client, monkeypatch) -> None:
    set_stock(5)
    get_offer(client, monkeypatch, payment_method="qr")
    say(client, "yes")


def test_code_followed_by_another_message_is_not_lost(client, monkeypatch, llm):
    get_transfer_order(client, monkeypatch)
    use_model(monkeypatch, llm)
    queue_message(client, "FD-1A2B3C")
    say(client, "sent it")

    assert payment_status(client) == "review"


def test_code_is_read_while_staff_own_the_chat(client, monkeypatch, rahulcoolgram):
    get_transfer_order(client, monkeypatch)
    assign_to_staff(client, sujan(client)["id"])
    say(client, "FD-1A2B3C")

    assert payment_status(client) == "review"
    assert "checking your payment" in rahulcoolgram.sent[-1][1]


def test_code_after_the_time_is_over_calls_staff(client, monkeypatch):
    get_transfer_order(client, monkeypatch)
    expire(client)
    say(client, "FD-1A2B3C")

    payment = client.get("/orders").json()[0]["payment"]
    assert (payment["status"], payment["transaction_code"]) == ("expired", "FD-1A2B3C")
    assert sujan(client)["handoff_reason"] == "payment_problem"


def test_code_with_two_unpaid_orders_calls_staff_and_holds_both(client, monkeypatch):
    get_transfer_order(client, monkeypatch)
    get_transfer_order(client, monkeypatch)
    say(client, "FD-1A2B3C")
    expire(client)

    statuses = []
    for order in client.get("/orders").json():
        statuses.append((order["status"], order["payment"]["status"]))
    assert statuses == [("placed", "review"), ("placed", "pending")]
    assert sujan(client)["handoff_reason"] == "payment_problem"


def test_code_without_a_transfer_order_goes_to_the_ai(client, llm):
    say(client, "What is FD-1A2B3C?")

    assert len(llm.calls) == 1


def test_second_yes_after_paying_does_not_ask_for_money(client, monkeypatch, wallet, rahulcoolgram):
    pay_with_wallet(client, monkeypatch)
    wallet.payments["pay_1"].status = "completed"
    wallet_callback(client)
    [(order_id,)] = run_sql("SELECT id FROM orders")
    say(client, "Yes, order it", payload=f"confirm:{order_id}")

    assert rahulcoolgram.sent[-1][1] == "Order #1 is already with us. Status: placed."


def test_payment_message_does_not_replace_the_answer(client, monkeypatch, wallet, llm):
    pay_with_wallet(client, monkeypatch)
    use_model(monkeypatch, llm)
    llm.answer = "In 1 to 2 days."
    queue_message(client, "When will it arrive?")
    wallet.payments["pay_1"].status = "completed"
    from app.jobs import tasks

    async def pay():
        async with SessionLocal() as session:
            await tasks.PaymentService(session, WalletClient()).check_with_wallet("pay_1")

    client.portal.call(pay)
    client.portal.call(run_jobs)

    texts = run_sql("SELECT text FROM messages WHERE direction = 'out'")
    assert ("In 1 to 2 days.",) in texts


def test_late_money_tells_the_customer_that_staff_will_write(client, monkeypatch, wallet):
    pay_with_wallet(client, monkeypatch)
    expire(client)
    wallet.payments["pay_1"].status = "completed"
    wallet_callback(client)

    assert "about the money" in sujans_last_message(client)["text"]


def test_suggestion_cannot_change_the_open_offer(client, monkeypatch):
    set_stock(5)
    get_offer(client, monkeypatch)
    conversation_id = sujan(client)["id"]
    assign_to_staff(client, conversation_id)
    model = ToolCallingLLM("prepare_order", order_form())
    agent = build_agent(ModelRouter(model, None))
    client.app.dependency_overrides[get_agent] = lambda: agent
    say(client, "Is black still there?")
    client.post(f"/conversations/{conversation_id}/suggestion")

    assert run_sql("SELECT status FROM orders") == [("quoted",)]


def test_two_accounts_on_one_channel_cannot_be_joined(client):
    say(client, "hello", customer="anisha")
    run_sql("UPDATE customers SET phone = '9841527390'")
    url = f"/conversations/{sujan(client)['id']}/same-customer"
    anisha = run_sql("SELECT id FROM customers WHERE name LIKE 'Anisha%'")[0][0]

    assert client.get(url).json() == []
    assert client.post(url, json={"other_customer_id": str(anisha)}).status_code == 409


def test_yes_followed_by_a_question_is_answered_and_offered_again(
    client, monkeypatch, llm, rahulcoolgram
):
    set_stock(5)
    get_offer(client, monkeypatch)
    use_model(monkeypatch, llm)
    llm.answer = "In 1 to 2 days."
    queue_message(client, "yes")
    say(client, "when will it come?")

    assert client.get("/orders").json() == []
    assert rahulcoolgram.sent[-1][1].startswith("In 1 to 2 days.\n\nYour order is not placed yet.")

    say(client, "yes")
    assert len(client.get("/orders").json()) == 1


def test_last_of_two_quick_answers_counts(client, monkeypatch):
    set_stock(5)
    get_offer(client, monkeypatch)
    queue_message(client, "yes")
    say(client, "no")

    assert client.get("/orders").json() == []
    assert run_sql("SELECT status FROM orders") == [("cancelled",)]


def test_the_agent_knows_which_cities_are_in_the_valley(client, llm):
    post_customer_message(client, "Can you deliver to Baneshwor?")

    system_prompt = llm.calls[0][0]["content"]
    assert "baneshwor" in system_prompt.split("Rs 100")[0]


@pytest.mark.parametrize(
    ("changes", "wrong_word"),
    [
        ({"recipient": "Suj Maharjan"}, "suj"),
        ({"city": "Lalitpur"}, "lalitpur"),
        ({"address": "Baneshwor"}, "baneshwor"),
        ({"recipient": "Sujan Maharajan"}, None),  # a corrected spelling
        ({"city": "Kathmandu"}, None),  # the customer wrote "ktm"
    ],
)
def test_order_details_must_be_the_customers_own_words(changes, wrong_word):
    args = PrepareOrderArgs.model_validate_json(order_form(**changes))
    words = "I want it. sujan maharjan, 9841527390, kumaripati patan ktm"

    problem = PrepareOrderTool._not_said_by_customer(args, words)

    if wrong_word is None:
        assert problem is None
    else:
        assert f"never wrote '{wrong_word}'" in problem
