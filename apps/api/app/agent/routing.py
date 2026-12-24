"""Chooses the model for a message: a small, fast one, or a large one that thinks longer."""

import re
from dataclasses import dataclass

from app.llm.base import LLM

LONG_MESSAGE_CHARACTERS = 160

# Words that usually mean comparing, advising, arguing or ordering, in English and Nepali.
HARD_WORDS = re.compile(
    r"\b(?:compare|difference|better|best|recommend|suggest|which one|versus|vs|instead|total|"
    r"discount|cheaper|refund|return|exchange|complain\w*|broken|damaged|wrong|late|cancel|"
    r"order|buy|address|deliver\w*|"
    r"farak|ramro|sasto|firta|sathnu|bigriyo|bigreko|kinna|kinchu|kinne|pathau\w*)\b"
    r"|फरक|राम्रो|सस्तो|फिर्ता|साट्न|बिग्रि|किन्न|किन्छु|अर्डर|पठाउ",
    re.IGNORECASE,
)


@dataclass
class Route:
    level: str  # "simple" or "complex"
    reason: str
    models: list[LLM]  # in the order to try


class ModelRouter:
    """The rules are code, so a decision costs nothing and can be explained. If the chosen model
    fails, the other one answers. In doubt the large model is used."""

    def __init__(self, simple_model: LLM | None, complex_model: LLM | None) -> None:
        self.simple_model = simple_model
        self.complex_model = complex_model

    def route(self, text: str, order_in_progress: bool = False) -> Route:
        reason = self._why_complex(text, order_in_progress)
        if reason is not None:
            return Route("complex", reason, self._configured(self.complex_model, self.simple_model))
        models = self._configured(self.simple_model, self.complex_model)
        return Route("simple", "short, single question", models)

    @staticmethod
    def _why_complex(text: str, order_in_progress: bool) -> str | None:
        if order_in_progress:
            return "an order is being made"
        if len(text) > LONG_MESSAGE_CHARACTERS:
            return "long message"
        if text.count("?") > 1:
            return "several questions"
        hard_word = HARD_WORDS.search(text)
        if hard_word is not None:
            return f"contains '{hard_word.group(0).lower()}'"
        return None

    @staticmethod
    def _configured(*models: LLM | None) -> list[LLM]:
        result = []
        for model in models:
            if model is not None:
                result.append(model)
        return result
