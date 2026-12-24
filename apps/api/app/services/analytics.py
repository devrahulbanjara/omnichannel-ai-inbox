import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.analytics import Analytics, DayCount, NameCount

SINCE = "created_at >= now() - make_interval(days => :days)"

NUMBERS = text(
    f"""
    SELECT
      (SELECT count(*) FROM messages
        WHERE org_id = :org_id AND direction = 'in' AND {SINCE}) AS customer_messages,
      (SELECT count(*) FROM messages
        WHERE org_id = :org_id AND sender_type = 'ai' AND {SINCE}) AS ai_messages,
      (SELECT count(*) FROM messages
        WHERE org_id = :org_id AND sender_type = 'staff' AND {SINCE}) AS staff_messages,
      (SELECT count(*) FROM ai_runs WHERE org_id = :org_id AND {SINCE}) AS ai_runs,
      (SELECT count(*) FROM ai_runs
        WHERE org_id = :org_id AND outcome = 'handed_off' AND {SINCE}) AS handoffs,
      (SELECT coalesce(sum(input_tokens + output_tokens), 0) FROM ai_runs
        WHERE org_id = :org_id AND {SINCE}) AS tokens,
      (SELECT count(*) FROM orders
        WHERE org_id = :org_id AND number IS NOT NULL AND status <> 'cancelled'
        AND {SINCE}) AS orders,
      (SELECT coalesce(sum(total), 0) FROM orders
        WHERE org_id = :org_id AND number IS NOT NULL AND status <> 'cancelled'
        AND {SINCE}) AS sales,
      (SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY seconds) FROM (
        SELECT extract(epoch FROM reply.created_at - question.created_at) AS seconds
        FROM messages question
        CROSS JOIN LATERAL (
          SELECT created_at, direction FROM messages
          WHERE conversation_id = question.conversation_id
            AND created_at > question.created_at
          ORDER BY created_at LIMIT 1
        ) reply
        WHERE question.org_id = :org_id AND question.direction = 'in'
          AND question.{SINCE} AND reply.direction = 'out'
      ) waits) AS median_reply_seconds
    """
)
PER_DAY = text(
    f"""
    SELECT (created_at AT TIME ZONE 'Asia/Kathmandu')::date AS day, count(*) AS count
    FROM messages WHERE org_id = :org_id AND direction = 'in' AND {SINCE}
    GROUP BY day ORDER BY day
    """
)
HANDOFF_REASONS = text(
    f"""
    SELECT handoff_reason AS name, count(*) AS count FROM ai_runs
    WHERE org_id = :org_id AND handoff_reason IS NOT NULL AND {SINCE}
    GROUP BY name ORDER BY count DESC
    """
)


class AnalyticsService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def read(self, org_id: uuid.UUID, days: int) -> Analytics:
        values = {"org_id": org_id, "days": days}
        numbers = (await self.session.execute(NUMBERS, values)).mappings().one()
        per_day = []
        for row in await self.session.execute(PER_DAY, values):
            per_day.append(DayCount(day=row.day, count=row.count))
        reasons = []
        for row in await self.session.execute(HANDOFF_REASONS, values):
            reasons.append(NameCount(name=row.name, count=row.count))
        return Analytics(**numbers, messages_per_day=per_day, handoff_reasons=reasons)
