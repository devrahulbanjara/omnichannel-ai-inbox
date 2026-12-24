import re

from app.agent.guardrails.base import Guardrail, GuardrailContext, GuardrailResult

NEPALI_LETTER = re.compile(r"[\u0900-\u097F]")
LATIN_LETTER = re.compile(r"[A-Za-z]")


class ScriptGuardrail(Guardrail):
    """Blocks a reply in Nepali letters to a customer who wrote in Latin letters, and the
    opposite. A reply to Nepali letters may contain Latin product names."""

    async def check(self, text: str, context: GuardrailContext) -> GuardrailResult:
        asked_in_nepali = NEPALI_LETTER.search(context.question) is not None
        asked_in_latin = LATIN_LETTER.search(context.question) is not None
        replied_in_nepali = NEPALI_LETTER.search(text) is not None

        if asked_in_latin and not asked_in_nepali and replied_in_nepali:
            problem = "The customer writes in Latin letters. Use no Nepali (Devanagari) letters."
            return GuardrailResult(text, problem)
        if asked_in_nepali and not asked_in_latin and not replied_in_nepali:
            problem = "The customer writes in Nepali letters. Reply in Nepali (Devanagari)."
            return GuardrailResult(text, problem)
        return GuardrailResult(text)
