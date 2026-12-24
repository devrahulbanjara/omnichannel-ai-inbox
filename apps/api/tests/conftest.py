import os

# Must run before the app import: settings are read at import time.
os.environ["ENVIRONMENT"] = "test"
os.environ["LANGFUSE_TRACING_ENABLED"] = "false"  # tests send no traces
os.environ["AGENT_WAIT_SECONDS"] = "0"
os.environ["GROQ_API_KEY"] = ""  # tests never call a real model
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://inbox:inbox@localhost:5432/inbox_test"
)

import asyncio

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.agent.factory import build_agent, get_agent
from app.agent.routing import ModelRouter
from app.channels.base import DeliveryError
from app.channels.rahulchat import RahulChatAdapter
from app.channels.rahulcoolgram import RahulCoolGramAdapter
from app.core.database import SessionLocal, engine
from app.jobs import tasks
from app.jobs.queue import job_queue
from app.llm.base import LLM, LLMError, LLMResult
from app.main import create_app
from app.models import Base
from app.services.auth import login_limiter
from scripts.seed import DEMO_PASSWORD, seed_demo_data


@pytest.fixture(scope="session", autouse=True)
def create_tables():
    """Build the database once per test session, with the real migrations."""

    async def empty_database():
        async with engine.begin() as conn:
            await conn.execute(text("DROP SCHEMA public CASCADE"))
            await conn.execute(text("CREATE SCHEMA public"))

    asyncio.run(empty_database())
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(autouse=True)
def demo_data():
    """Reset the database to the demo data before each test."""

    async def reset():
        table_names = ["procrastinate_jobs"]
        for table in Base.metadata.sorted_tables:
            table_names.append(table.name)
        async with engine.begin() as conn:
            await conn.execute(text(f"TRUNCATE {', '.join(table_names)} CASCADE"))
        async with SessionLocal() as session:
            await seed_demo_data(session)
            await session.commit()

    asyncio.run(reset())


class FakeLLM(LLM):
    """Stands in for the model. Answers with `answer`; set `down` to fail like a provider outage.
    Records the messages of every call."""

    name = "fake"

    def __init__(self) -> None:
        self.answer = "Thanks for your message!"
        self.down = False
        self.calls: list[list] = []
        self.while_thinking = None  # async function run in the middle of a call

    async def generate(self, messages, tools=None, prompt=None) -> LLMResult:
        self.calls.append(list(messages))
        if self.while_thinking is not None:
            await self.while_thinking()
        if self.down:
            raise LLMError("fake model is down")
        return LLMResult(self.answer, [], 0, 0, 0, "fake")


@pytest.fixture
def llm() -> FakeLLM:
    """Tests never call the real model."""
    return FakeLLM()


def log_in(client: TestClient, email: str) -> None:
    response = client.post("/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert response.status_code == 200


async def run_jobs() -> None:
    """Do the worker's work: run every waiting job, then return."""
    async with job_queue.open_async():
        await job_queue.run_worker_async(
            wait=False, install_signal_handlers=False, listen_notify=False
        )


class ClientWithWorker(TestClient):
    """Runs waiting jobs after every POST, unless `worker_running` is off."""

    worker_running = True

    def post(self, *args, **kwargs):
        response = super().post(*args, **kwargs)
        if self.worker_running:
            self.portal.call(run_jobs)
        return response


@pytest.fixture
def client(llm, monkeypatch):
    """A fresh app and agent per test."""
    agent = build_agent(ModelRouter(simple_model=llm, complex_model=None))
    monkeypatch.setattr(tasks, "get_agent", lambda: agent)
    app = create_app()
    app.dependency_overrides[get_agent] = lambda: agent
    login_limiter.uses.clear()
    with ClientWithWorker(app) as client:
        log_in(client, "owner@himal.test")
        yield client


class FakeRahulCoolGram:
    """Stands in for RahulCoolGram's API. Records sent messages; set `down` to fail delivery."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []
        self.cards: list[list[dict]] = []
        self.keys: list[str] = []
        self.down = False
        self.error = DeliveryError("RahulCoolGram refused the message (400)")

    async def send(
        self,
        external_user_id: str,
        text: str,
        idempotency_key: str,
        buttons=None,
        cards=None,
        template=None,
    ) -> str:
        self.keys.append(idempotency_key)
        if self.down:
            raise self.error
        self.sent.append((external_user_id, text))
        self.cards.append(cards)
        return f"rcg-{len(self.sent)}"


@pytest.fixture(autouse=True)
def rahulcoolgram(monkeypatch) -> FakeRahulCoolGram:
    """Tests never call the real RahulCoolGram."""
    fake = FakeRahulCoolGram()
    monkeypatch.setattr(
        RahulCoolGramAdapter, "send", lambda _self, *args, **kwargs: fake.send(*args, **kwargs)
    )
    return fake


@pytest.fixture
def rahulchat_sent(monkeypatch) -> list[tuple[str, str, str | None]]:
    """What RahulChat received: (phone, text, template)."""
    sent = []

    async def send(_self, external_user_id, text, idempotency_key, buttons, cards, template) -> str:
        sent.append((external_user_id, text, template))
        return f"rc-{len(sent)}"

    monkeypatch.setattr(RahulChatAdapter, "send", send)
    return sent
