import re

from app.agent.shortcuts.base import Shortcut, ShortcutAnswer
from app.models.enums import HandoffReason

# English, Roman Nepali and Nepali ways to ask for a person.
ASKS_FOR_STAFF = re.compile(
    r"\b(?:talk|speak|chat|connect me)\s+(?:to|with)\s+(?:a\s+|an\s+|the\s+|your\s+|some)?\s*"
    r"(?:human|person|people|staff|agent|manager|owner|someone|one)\b"
    r"|\b(?:real|actual)\s+(?:human|person)\b"
    r"|\b(?:manche|manxe|staff|sahuji|manager)\s*(?:sanga|sang|lai)\s+(?:kura|bolna|bolnu)"
    r"|(?:मान्छे|मानिस|स्टाफ|साहुजी)\s*(?:सँग|संग)\s*(?:कुरा|बोल्न)",
    re.IGNORECASE,
)


class AskForStaffShortcut(Shortcut):
    """A customer who asks for a person always gets one. No model may talk them out of it."""

    name = "ask_for_staff"

    def answer(self, text: str) -> ShortcutAnswer | None:
        if ASKS_FOR_STAFF.search(text) is None:
            return None
        return ShortcutAnswer(None, HandoffReason.CUSTOMER_ASKED)
