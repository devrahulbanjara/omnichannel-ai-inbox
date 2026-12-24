import re

from app.agent.guardrails.base import Guardrail, GuardrailContext, GuardrailResult

# Things the agent has no tool for. A promise of one would be a lie.
PROMISES = re.compile(
    r"\b(?:I|we)(?:'ll|’ll| will| can)\s+(?:\w+\s+)?"
    r"(?:reserve|hold|set aside|refund|discount|cancel)\b"
    r"|\b(?:I|we)(?:'ve|’ve| have)\s+(?:\w+\s+)?"
    r"(?:reserved|held|refunded|discounted|cancelled)\b"
    r"|\b(?:reserve|refund|discount)\s+(?:gar(?:i)?dinchu|garidinchhu|garidiye|dinchu)",
    re.IGNORECASE,
)

ORDER_CLAIM = re.compile(
    r"\border\s+(?:is|has been|was)\s+(?:now\s+)?(?:placed|confirmed|booked)\b"
    r"|\border\s+(?:confirm|place|book)\s+(?:bhayo|garidiye|vayo)",
    re.IGNORECASE,
)


class PromiseGuardrail(Guardrail):
    """Blocks promises to reserve, refund, discount or cancel, and orders that do not exist."""

    async def check(self, text: str, context: GuardrailContext) -> GuardrailResult:
        claim = ORDER_CLAIM.search(text)
        if claim is not None and "Order #" not in "\n".join(context.trusted_texts):
            return GuardrailResult(
                text,
                "No order exists yet. Only the system places orders, after prepare_order and the "
                "customer's yes.",
            )
        promise = PROMISES.search(text)
        if promise is None:
            return GuardrailResult(text)
        problem = (
            f"You cannot do this: '{promise.group(0)}'. Do not promise it. Say what you can do, "
            "or call hand_to_staff."
        )
        return GuardrailResult(text, problem)
