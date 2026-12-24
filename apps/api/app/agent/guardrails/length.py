from app.agent.guardrails.base import Guardrail, GuardrailContext, GuardrailResult


class LengthGuardrail(Guardrail):
    """Blocks empty replies and replies the channel would refuse."""

    def __init__(self, max_characters: int) -> None:
        self.max_characters = max_characters

    async def check(self, text: str, context: GuardrailContext) -> GuardrailResult:
        if not text.strip():
            return GuardrailResult(text, "The reply is empty. Write an answer for the customer.")
        if len(text) > self.max_characters:
            problem = (
                f"The reply has {len(text)} characters. Use at most {self.max_characters}: "
                "show fewer items or shorter sentences."
            )
            return GuardrailResult(text, problem)
        return GuardrailResult(text)
