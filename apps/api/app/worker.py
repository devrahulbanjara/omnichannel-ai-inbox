"""Runs background jobs: `uv run python -m app.worker`."""

import asyncio

from loguru import logger

from app.core.config import settings
from app.core.database import engine
from app.core.logging import configure_logging
from app.jobs.queue import job_queue
from app.llm.tracing import tracing

SHUTDOWN_SECONDS = 30  # running jobs may finish; after that they are restarted elsewhere


async def main() -> None:
    configure_logging(settings.log_level, json=settings.log_json)
    async with job_queue.open_async():
        logger.info("Worker started")
        await job_queue.run_worker_async(
            concurrency=settings.worker_concurrency, shutdown_graceful_timeout=SHUTDOWN_SECONDS
        )
    tracing.shutdown()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
