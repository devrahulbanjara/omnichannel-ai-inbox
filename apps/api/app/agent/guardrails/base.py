from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field

from loguru import logger

from app.llm.recording import RunStep, record


@dataclass
class GuardrailContext:
    """What a guardrail may compare the text with."""

    conversation_id: str
    question: str = ""  # the customer's message
    # Tool results and the store's earlier messages. Never the customer's words or a new draft.
    trusted_texts: list[str] = field(default_factory=list)


@dataclass
class GuardrailResult:
    text: str  # the checked text; a guardrail may clean it up
    problem: str | None = None  # why the text is blocked, written so the model can fix it


class Guardrail(ABC):
    """One check on a text. Subclass it and add an instance to a list in app/agent/factory.py."""

    @abstractmethod
    async def check(self, text: str, context: GuardrailContext) -> GuardrailResult: ...


class GuardrailChain(Guardrail):
    """Runs guardrails in order. Each gets the text from the one before; the first problem stops."""

    def __init__(self, guardrails: Sequence[Guardrail]) -> None:
        self.guardrails = guardrails

    async def check(self, text: str, context: GuardrailContext) -> GuardrailResult:
        for guardrail in self.guardrails:
            result = await guardrail.check(text, context)
            if result.problem is not None:
                name = type(guardrail).__name__
                logger.warning(
                    "{} blocked a text in {}: {}", name, context.conversation_id, result.problem
                )
                record(RunStep("guardrail", name, request=text, response=result.problem))
                return result
            text = result.text
        return GuardrailResult(text)
