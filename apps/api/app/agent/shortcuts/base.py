from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.models.enums import HandoffReason


@dataclass
class ShortcutAnswer:
    text: str | None  # None: use the standard handoff message
    handoff_reason: HandoffReason | None = None


class Shortcut(ABC):
    """Answers a message in code, without a model call. Subclass it and add an instance to the
    list in app/agent/factory.py. Match only messages with one possible meaning."""

    name: str

    @abstractmethod
    def answer(self, text: str) -> ShortcutAnswer | None:
        """None if this message is not for this shortcut."""
