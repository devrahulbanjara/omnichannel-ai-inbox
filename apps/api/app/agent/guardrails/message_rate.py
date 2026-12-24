from app.agent.guardrails.base import Guardrail, GuardrailContext, GuardrailResult
from app.core.rate_limit import RateLimiter


class MessageRateGuardrail(Guardrail):
    """Stops one conversation from using up the model's quota."""

    def __init__(self, limiter: RateLimiter) -> None:
        self.limiter = limiter

    async def check(self, text: str, context: GuardrailContext) -> GuardrailResult:
        wait_seconds = self.limiter.acquire(context.conversation_id)
        if wait_seconds > 0:
            return GuardrailResult(text, "Too many messages in a short time.")
        return GuardrailResult(text)
