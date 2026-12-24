import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_session
from app.core.exceptions import UnauthorizedError

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def ready(session: Annotated[AsyncSession, Depends(get_session)]):
    try:
        await session.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "database unavailable"})
    return {"status": "ok"}


# Everything here is about work that waits or went wrong, so it is read from the database, where
# all API and worker processes meet.
METRICS = text(
    """
    SELECT
      (SELECT count(*) FROM procrastinate_jobs
        WHERE status = 'todo' AND coalesce(scheduled_at, now()) <= now()) AS jobs_waiting,
      (SELECT coalesce(max(extract(epoch FROM now() - scheduled_at)), 0) FROM procrastinate_jobs
        WHERE status = 'todo' AND scheduled_at <= now()) AS oldest_scheduled_job_seconds,
      (SELECT count(*) FROM procrastinate_jobs WHERE status = 'failed') AS jobs_failed,
      (SELECT count(*) FROM procrastinate_workers
        WHERE last_heartbeat > now() - interval '30 seconds') AS workers_alive,
      (SELECT count(*) FROM messages WHERE delivery_status IN ('failed', 'unknown')
        AND created_at > now() - interval '1 hour') AS messages_not_delivered_last_hour,
      (SELECT count(*) FROM ai_runs
        WHERE created_at > now() - interval '1 hour') AS ai_runs_last_hour,
      (SELECT count(*) FROM ai_runs WHERE handoff_reason = 'ai_unavailable'
        AND created_at > now() - interval '1 hour') AS ai_unavailable_last_hour
    """
)


@router.get("/metrics", response_class=PlainTextResponse)
async def metrics(
    session: Annotated[AsyncSession, Depends(get_session)],
    authorization: Annotated[str, Header()] = "",
) -> str:
    """Numbers in the Prometheus text format, over all stores."""
    token = settings.metrics_token.get_secret_value()
    if not token or not hmac.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
        raise UnauthorizedError("A metrics token is needed")
    numbers = (await session.execute(METRICS)).mappings().one()
    lines = []
    for name, value in numbers.items():
        lines.append(f"# TYPE inbox_{name} gauge")
        lines.append(f"inbox_{name} {float(value):g}")
    return "\n".join(lines) + "\n"
