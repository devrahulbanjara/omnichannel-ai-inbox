"""What must stay true when things are slow, repeated or broken."""

import asyncio

import pytest
from sqlalchemy import text

from app.agent.loop import STAFF_WILL_REPLY
from app.channels.base import DeliveryError
from app.core.database import SessionLocal
from app.core.retry import RetryPolicy
from app.jobs import tasks
from app.jobs.queue import add_job
from tests.conftest import run_jobs
from tests.test_agent_reply import post_customer_message
from tests.test_replies import conversation_id_of, last_message


def run_sql(statement: str) -> list:
    async def run():
        async with SessionLocal() as session:
            result = await session.execute(text(statement))
            rows = list(result.all()) if result.returns_rows else []
            await session.commit()
            return rows

    return asyncio.run(run())


def sujans_last_message(client) -> dict:
    return last_message(client, conversation_id_of(client, "Sujan Maharjan"))


def test_webhook_only_saves_the_message_and_a_job(client, llm):
    client.worker_running = False

    post_customer_message(client, "Black suitcase?")

    assert llm.calls == []
    assert sujans_last_message(client)["text"] == "Black suitcase?"
    waiting = run_sql(
        "SELECT status::text FROM procrastinate_jobs WHERE task_name = 'answer_customer'"
    )
    assert waiting == [("todo",)]


def test_job_is_gone_when_its_transaction_is_rolled_back():
    async def add_and_roll_back():
        async with SessionLocal() as session:
            await add_job(session, "answer_customer", lock="x", message_id="1")
            await session.rollback()

    asyncio.run(add_and_roll_back())

    assert run_sql("SELECT id FROM procrastinate_jobs") == []


def test_three_quick_messages_get_one_reply(client, llm, rahulcoolgram):
    client.worker_running = False
    for message in ["hi", "do you have", "black bags?"]:
        post_customer_message(client, message)

    client.portal.call(run_jobs)

    assert len(llm.calls) == 1
    assert llm.calls[0][-1]["content"].endswith("\nhi\ndo you have\nblack bags?")
    assert len(rahulcoolgram.sent) == 1


def test_message_that_arrives_while_the_agent_thinks_replaces_the_old_answer(
    client, llm, rahulcoolgram
):
    client.worker_running = False
    post_customer_message(client, "Price?")

    async def customer_adds_a_message():
        llm.while_thinking = None
        await asyncio.to_thread(post_customer_message, client, "For the black one")

    llm.while_thinking = customer_adds_a_message
    client.portal.call(run_jobs)

    assert len(llm.calls) == 2
    assert llm.calls[1][-1]["content"].endswith("\nPrice?\nFor the black one")
    assert len(rahulcoolgram.sent) == 1


def test_repeated_job_does_not_answer_or_send_twice(client, llm, rahulcoolgram):
    post_customer_message(client, "Black suitcase?")

    run_sql("UPDATE procrastinate_jobs SET status = 'todo'")
    client.portal.call(run_jobs)

    assert len(llm.calls) == 1
    assert len(rahulcoolgram.sent) == 1


def test_job_of_a_dead_worker_runs_again(client, llm, rahulcoolgram):
    client.worker_running = False
    post_customer_message(client, "Black suitcase?")
    run_sql("UPDATE procrastinate_jobs SET status = 'doing', worker_id = NULL")

    async def restart():
        async with tasks.job_queue.open_async():
            await tasks.restart_stalled_jobs(0)

    client.portal.call(restart)
    client.portal.call(run_jobs)

    assert len(llm.calls) == 1
    assert len(rahulcoolgram.sent) == 1


def test_delivery_is_tried_again_with_the_same_key(client, rahulcoolgram):
    rahulcoolgram.down = True
    rahulcoolgram.error = DeliveryError("busy", temporary=True, retry_after=30)
    post_customer_message(client, "Black suitcase?")
    assert sujans_last_message(client)["delivery_status"] == "queued"
    [(seconds,)] = run_sql(
        "SELECT extract(epoch FROM scheduled_at - now())::int FROM procrastinate_jobs"
        " WHERE status = 'todo'"
    )
    assert 25 <= seconds <= 30

    rahulcoolgram.down = False
    run_sql("UPDATE procrastinate_jobs SET scheduled_at = NULL WHERE status = 'todo'")
    client.portal.call(run_jobs)

    assert sujans_last_message(client)["delivery_status"] == "sent"
    assert len(rahulcoolgram.keys) == 2
    assert rahulcoolgram.keys[0] == rahulcoolgram.keys[1]


@pytest.mark.parametrize(("maybe_delivered", "status"), [(True, "unknown"), (False, "failed")])
def test_delivery_gives_up_after_the_last_retry(
    client, rahulcoolgram, monkeypatch, maybe_delivered, status
):
    monkeypatch.setattr(tasks, "DELIVERY_RETRIES", RetryPolicy(max_retries=0))
    rahulcoolgram.down = True
    rahulcoolgram.error = DeliveryError(
        "no answer", temporary=True, maybe_delivered=maybe_delivered
    )

    post_customer_message(client, "Black suitcase?")

    assert sujans_last_message(client)["delivery_status"] == status


def test_delivery_stops_after_five_retries(client, rahulcoolgram):
    rahulcoolgram.down = True
    rahulcoolgram.error = DeliveryError("busy", temporary=True)
    post_customer_message(client, "Black suitcase?")

    for _ in range(8):
        run_sql("UPDATE procrastinate_jobs SET scheduled_at = NULL WHERE status = 'todo'")
        client.portal.call(run_jobs)

    assert len(rahulcoolgram.keys) == 6
    assert sujans_last_message(client)["delivery_status"] == "failed"


def test_unexpected_error_goes_to_staff_after_three_tries(client, llm, rahulcoolgram):
    async def crash():
        raise RuntimeError("a bug")

    llm.while_thinking = crash
    post_customer_message(client, "Black suitcase?")
    for _ in range(4):
        run_sql("UPDATE procrastinate_jobs SET scheduled_at = NULL WHERE status = 'todo'")
        client.portal.call(run_jobs)

    assert len(llm.calls) == 3
    assert rahulcoolgram.sent == [("sujan", STAFF_WILL_REPLY)]


def test_lost_answer_stays_uncertain_after_a_clear_failure(client, rahulcoolgram):
    """The first try may have arrived, so staff must not simply send the text again."""
    rahulcoolgram.down = True
    rahulcoolgram.error = DeliveryError("no answer", temporary=True, maybe_delivered=True)
    post_customer_message(client, "Black suitcase?")
    rahulcoolgram.error = DeliveryError("refused")
    run_sql("UPDATE procrastinate_jobs SET scheduled_at = NULL WHERE status = 'todo'")
    client.portal.call(run_jobs)

    assert sujans_last_message(client)["delivery_status"] == "unknown"
