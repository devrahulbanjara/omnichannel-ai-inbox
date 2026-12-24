"""The work the worker does. A job can run twice after a crash, so every task is safe to repeat."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from loguru import logger
from procrastinate import BaseRetryStrategy, JobContext, RetryStrategy
from procrastinate.jobs import Job
from procrastinate.retry import RetryDecision
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.factory import get_agent
from app.channels.base import DeliveryError
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.logging import current_request_id
from app.core.retry import RetryPolicy
from app.core.tenancy import use_org
from app.jobs.queue import add_answer_job, job_queue
from app.llm.base import LLMError
from app.llm.factory import build_simple_model
from app.models import Conversation, Message
from app.payments.wallet import WalletClient, WalletError
from app.services.agent_reply import AgentReplyService
from app.services.ai_run import AiRunService
from app.services.message import MessageService
from app.services.payment import PaymentService
from app.services.summary import SummaryService

ANSWER_ATTEMPTS = 3
LINK_ATTEMPTS = 4
DELIVERY_RETRIES = RetryPolicy(max_retries=5, base_delay_seconds=2, max_delay_seconds=60)


def delivery_delay(error: DeliveryError, earlier_attempts: int) -> float | None:
    """Seconds until the next try, or None to give up."""
    if not error.temporary:
        return None
    return DELIVERY_RETRIES.delay_before_retry(earlier_attempts + 1, error.retry_after)


@asynccontextmanager
async def job_session(request_id: str, org_id: str) -> AsyncIterator[AsyncSession]:
    """A session limited to the job's store. Log lines carry the id of the request that
    caused the job."""
    current_request_id.set(request_id)
    with logger.contextualize(request_id=request_id):
        async with SessionLocal() as session:
            if org_id:
                await use_org(session, uuid.UUID(org_id))
            yield session


class DeliveryRetry(BaseRetryStrategy):
    def get_retry_decision(self, *, exception: BaseException, job: Job) -> RetryDecision | None:
        if not isinstance(exception, DeliveryError):
            return None
        delay = delivery_delay(exception, job.attempts)
        if delay is None:
            return None
        return RetryDecision(retry_in={"seconds": round(delay)})


@job_queue.task(
    name="answer_customer",
    pass_context=True,
    retry=RetryStrategy(max_attempts=ANSWER_ATTEMPTS - 1, wait=5),
)
async def answer_customer(
    context: JobContext, message_id: str, request_id: str, org_id: str
) -> None:
    async with job_session(request_id, org_id) as session:
        service = AgentReplyService(session, get_agent())
        try:
            await service.answer(uuid.UUID(message_id))
        except Exception:
            if context.job.attempts + 1 < ANSWER_ATTEMPTS:
                raise
            logger.exception("Message {} could not be answered", message_id)
            await session.rollback()
            await service.leave_to_staff(uuid.UUID(message_id))
            return

        question = await session.get_one(Message, uuid.UUID(message_id))
        conversation = await session.get_one(Conversation, question.conversation_id)
        llm = build_simple_model(settings)
        if llm is None:
            return
        try:
            if await SummaryService(session, llm).shorten_history(conversation):
                logger.info("Older messages of {} are now a summary", conversation.id)
        except LLMError as exc:  # the next message tries again
            logger.warning("No summary for {}: {}", conversation.id, exc)


@job_queue.task(name="deliver_message", pass_context=True, retry=DeliveryRetry())
async def deliver_message(
    context: JobContext, message_id: str, request_id: str, org_id: str
) -> None:
    async with job_session(request_id, org_id) as session:
        message_service = MessageService(session)
        try:
            try:
                await message_service.deliver(uuid.UUID(message_id))
            except DeliveryError:
                raise
            except Exception as exc:
                logger.exception("Unexpected error while delivering message {}", message_id)
                raise DeliveryError(
                    "Unexpected error", temporary=True, maybe_delivered=True
                ) from exc
        except DeliveryError as exc:
            if delivery_delay(exc, context.job.attempts) is not None:
                if exc.maybe_delivered:
                    await session.rollback()
                    await message_service.remember_maybe_delivered(uuid.UUID(message_id))
                logger.warning("Message {} not delivered yet: {}", message_id, exc)
                raise
            await session.rollback()
            await message_service.give_up_delivery(uuid.UUID(message_id), exc)


@job_queue.task(
    name="send_payment_link",
    pass_context=True,
    retry=RetryStrategy(max_attempts=LINK_ATTEMPTS - 1, exponential_wait=3),
)
async def send_payment_link(
    context: JobContext, order_id: str, request_id: str, org_id: str
) -> None:
    async with job_session(request_id, org_id) as session:
        payment_service = PaymentService(session, WalletClient())
        try:
            await payment_service.send_link(uuid.UUID(order_id))
        except WalletError as exc:
            if context.job.attempts + 1 < LINK_ATTEMPTS:
                raise
            logger.error("No payment link for order {}: {}", order_id, exc)
            await payment_service.link_failed(uuid.UUID(order_id))


@job_queue.task(name="receive_transfer_code", retry=RetryStrategy(max_attempts=3, wait=2))
async def receive_transfer_code(message_id: str, request_id: str, org_id: str) -> None:
    async with job_session(request_id, org_id) as session:
        if await PaymentService(session, WalletClient()).receive_code(uuid.UUID(message_id)):
            return
        message = await session.get_one(Message, uuid.UUID(message_id))
        await add_answer_job(session, message)
        await session.commit()


@job_queue.task(name="check_payment", retry=RetryStrategy(max_attempts=8, exponential_wait=2))
async def check_payment(provider_id: str, request_id: str, org_id: str) -> None:
    async with job_session(request_id, org_id) as session:
        await PaymentService(session, WalletClient()).check_with_wallet(provider_id)


@job_queue.periodic(cron="* * * * *")
@job_queue.task(name="expire_unpaid_orders")
async def expire_unpaid_orders(timestamp: int) -> None:
    async with SessionLocal() as session:
        await PaymentService(session, WalletClient()).expire_unpaid()


@job_queue.task(name="summarize_for_staff", retry=RetryStrategy(max_attempts=2, wait=10))
async def summarize_for_staff(conversation_id: str, request_id: str, org_id: str) -> None:
    llm = build_simple_model(settings)
    if llm is None:
        return
    async with job_session(request_id, org_id) as session:
        conversation = await session.get_one(Conversation, uuid.UUID(conversation_id))
        await SummaryService(session, llm).summarize_for_staff(conversation)


@job_queue.periodic(cron="0 3 * * *")
@job_queue.task(name="clean_up")
async def clean_up(timestamp: int) -> None:
    async with SessionLocal() as session:
        await AiRunService(session).delete_old_content()
    await job_queue.job_manager.delete_old_jobs(
        nb_hours=24 * 7, include_failed=True, include_cancelled=True, include_aborted=True
    )


@job_queue.periodic(cron="* * * * *")
@job_queue.task(name="restart_stalled_jobs")
async def restart_stalled_jobs(timestamp: int) -> None:
    """Jobs whose worker died stay marked as running. Put them back in the queue."""
    for job in await job_queue.job_manager.get_stalled_jobs():
        logger.warning("Restarting job {} ({}): its worker died", job.id, job.task_name)
        await job_queue.job_manager.retry_job(job)
