"""Login, roles, and the wall between stores."""

import asyncio
import re

import pytest
from sqlalchemy import select, text
from starlette.websockets import WebSocketDisconnect

from app.core.database import SessionLocal
from app.core.tenancy import use_org
from app.models import Base, Conversation, Organization
from app.routers import live
from scripts.seed import DEMO_PASSWORD
from tests.conftest import log_in
from tests.test_agent_reply import post_customer_message
from tests.test_ai_features import sujan
from tests.test_jobs import run_sql
from tests.test_replies import assign_to_staff

OWNER = "owner@himal.test"
OTHER_STORE = "owner@other.test"


def test_nothing_works_without_login(client):
    client.cookies.clear()

    for path in ["/conversations", "/orders", "/organization", "/analytics", "/team"]:
        assert client.get(path).status_code == 401
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/live"):
        pass


def test_wrong_password_and_unknown_email_look_the_same(client):
    wrong = client.post("/auth/login", json={"email": OWNER, "password": "x"})
    unknown = client.post("/auth/login", json={"email": "no@one.test", "password": "x"})

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_guessing_passwords_is_slowed_down(client):
    for _ in range(5):
        client.post("/auth/login", json={"email": "a@b.c", "password": "x"})

    body = {"email": "A@b.c ", "password": "x"}
    assert client.post("/auth/login", json=body).status_code == 429


def test_cookie_is_protected_and_logout_ends_the_session(client):
    body = {"email": OWNER, "password": DEMO_PASSWORD}
    cookie = client.post("/auth/login", json=body).headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    token = client.cookies["inbox_session"]
    assert run_sql(f"SELECT 1 FROM login_sessions WHERE token_hash = '{token}'") == []

    client.post("/auth/logout")
    client.cookies.set("inbox_session", token)
    assert client.get("/auth/me").status_code == 401


def test_expired_session_is_refused(client):
    run_sql("UPDATE login_sessions SET expires_at = now() - interval '1 minute'")

    assert client.get("/auth/me").status_code == 401


def test_another_website_cannot_use_the_cookie(client):
    headers = {"Origin": "https://evil.example"}

    response = client.put("/organization/ai", json={"ai_enabled": False}, headers=headers)

    assert response.status_code == 403
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect("/live", headers=headers),
    ):
        pass


def test_agents_cannot_change_settings_or_read_the_audit_log(client):
    log_in(client, "asmita@himal.test")

    assert client.put("/organization/ai", json={"ai_enabled": False}).status_code == 403
    assert client.get("/audit-log").status_code == 403
    assert client.get("/conversations").status_code == 200


def test_changes_are_written_to_the_audit_log(client):
    assign_to_staff(client, sujan(client)["id"])

    [entry] = client.get("/audit-log").json()
    assert (entry["user_name"], entry["action"]) == ("Rahul", "conversation.owner")
    assert (entry["target"], entry["detail"]) == ("Sujan Maharjan", "staff")


def test_conversation_is_assigned_to_a_person(client):
    conversation_id = sujan(client)["id"]
    url = f"/conversations/{conversation_id}"
    ids = {}
    for person in client.get("/team").json():
        ids[person["name"]] = person["id"]
    assert set(ids) == {"Asmita", "Rahul"}
    assert client.put(f"{url}/assignee", json={"user_id": ids["Asmita"]}).status_code == 409

    assign_to_staff(client, conversation_id)
    assert sujan(client)["assigned_user_id"] == ids["Rahul"]
    client.put(f"{url}/assignee", json={"user_id": ids["Asmita"]})
    assert sujan(client)["assigned_user_id"] == ids["Asmita"]

    client.put(f"{url}/owner", json={"owner": "ai"})
    assert sujan(client)["assigned_user_id"] is None


def test_other_store_can_read_and_change_nothing(client):
    post_customer_message(client, "hello")
    conversation_id = sujan(client)["id"]
    [run] = client.get(f"/conversations/{conversation_id}/ai-runs").json()
    asmita = client.get("/team").json()[0]["id"]
    info = client.get("/organization/info").json()[0]["id"]
    log_in(client, OTHER_STORE)
    url = f"/conversations/{conversation_id}"

    assert client.get("/conversations").json() == []
    assert asmita not in str(client.get("/team").json())
    responses = [
        client.get(f"{url}/messages"),
        client.get(f"{url}/orders"),
        client.get(f"{url}/notes"),
        client.get(f"/ai-runs/{run['id']}"),
        client.put(f"{url}/owner", json={"owner": "staff"}),
        client.post(f"{url}/messages", json={"text": "hi"}),
        client.post(f"{url}/notes", json={"text": "hi"}),
        client.delete(f"/organization/info/{info}"),
    ]
    for response in responses:
        assert response.status_code == 404


def test_other_store_gets_no_live_events(client):
    with client.websocket_connect("/live") as ours:
        log_in(client, OTHER_STORE)
        with client.websocket_connect("/live") as theirs:
            post_customer_message(client, "hello")
            assert ours.receive_json()["type"] == "message.created"
            other_org = run_sql("SELECT org_id FROM users WHERE email = 'owner@other.test'")[0][0]
            event = f'{{"org_id": "{other_org}", "type": "mine", "conversation_id": "x"}}'
            run_sql(f"SELECT pg_notify('live_events', '{event}')")
            assert theirs.receive_json()["type"] == "mine"  # the first event they ever get


def test_database_hides_other_stores_even_without_our_filter():
    async def run():
        async with SessionLocal() as session:
            orgs = list(await session.scalars(select(Organization).order_by(Organization.name)))
            himal = next(filter(lambda org: org.name.startswith("Himal"), orgs))
            other = next(filter(lambda org: org.id != himal.id, orgs))
            everything = len(list(await session.scalars(select(Conversation))))
            await use_org(session, himal.id)
            own = len(list(await session.scalars(select(Conversation))))
            await use_org(session, other.id)
            foreign = len(list(await session.scalars(select(Conversation))))
            changed = await session.execute(text("UPDATE conversations SET status = 'resolved'"))
            return everything, own, foreign, changed.rowcount

    assert asyncio.run(run()) == (3, 3, 0, 0)


def test_every_table_of_a_store_has_row_level_security():
    protected = set()
    for (name,) in run_sql("SELECT relname FROM pg_class WHERE relrowsecurity"):
        protected.add(name)
    for table in Base.metadata.sorted_tables:
        if "org_id" in table.columns or table.name == "organizations":
            assert table.name in protected, f"{table.name} has no row-level security"


def test_analytics_count_this_stores_work(client, llm):
    before = client.get("/analytics").json()
    post_customer_message(client, "Black suitcase?")
    post_customer_message(client, "I want to talk to a human")

    after = client.get("/analytics").json()
    assert after["customer_messages"] == before["customer_messages"] + 2
    assert after["ai_messages"] == 2
    assert after["handoffs"] == 1
    assert after["handoff_reasons"] == [{"name": "customer_asked", "count": 1}]
    assert after["median_reply_seconds"] is not None


def test_every_route_needs_a_login_except_a_known_few(client):
    """A new route that forgets the login fails here."""
    public = {
        "/health/live",
        "/health/ready",
        "/health/metrics",
        "/auth/login",
        "/auth/logout",
        "/webhooks/rahulcoolgram",
        "/webhooks/rahulchat",
        "/webhooks/wallet",
    }
    client.cookies.clear()
    for path, methods in client.get("/openapi.json").json()["paths"].items():
        if path in public:
            continue
        url = re.sub(r"\{\w+\}", "00000000-0000-0000-0000-000000000000", path)
        for method in methods:
            assert client.request(method, url).status_code == 401, f"{method} {path}"


def test_live_connection_ends_after_logout(client, monkeypatch):
    monkeypatch.setattr(live, "LOGIN_CHECK_SECONDS", 0.1)
    with client.websocket_connect("/live") as dashboard:
        client.post("/auth/logout")
        with pytest.raises(WebSocketDisconnect):
            dashboard.receive_json()
