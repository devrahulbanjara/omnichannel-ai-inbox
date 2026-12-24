"""The job queue. Jobs are rows in our Postgres, so a job is saved together with its data."""

import procrastinate
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import current_request_id
from app.models import Message

job_queue = procrastinate.App(
    connector=procrastinate.PsycopgConnector(conninfo=settings.postgres_url),
    import_paths=["app.jobs.tasks"],
)


async def add_job(
    session: AsyncSession, task_name: str, lock: str, delay_seconds: float = 0, **arguments: str
) -> None:
    """Add a job in the session's transaction: it exists only if that transaction commits.
    Jobs with the same lock run one at a time, in the order they were added."""
    connection = await session.connection()
    raw_connection = await connection.get_raw_connection()
    task = job_queue.configure_task(
        task_name,
        allow_unknown=True,  # app.jobs.tasks is loaded only in the worker
        lock=lock,
        schedule_in={"seconds": delay_seconds},
        connection=raw_connection.driver_connection,
    )
    await task.defer_async(
        request_id=current_request_id.get(),
        org_id=session.info.get("org_id", ""),
        **arguments,
    )


async def add_answer_job(session: AsyncSession, message: Message) -> None:
    """Let the AI answer a customer's message, after a short wait for the rest of the thought."""
    await add_job(
        session,
        "answer_customer",
        lock=f"answer:{message.conversation_id}",
        delay_seconds=settings.agent_wait_seconds,
        message_id=str(message.id),
    )
