import re

from app.agent.shortcuts.base import Shortcut, ShortcutAnswer

FILLER = r"(?:\s|[!.,]|🙏|😊|❤️|👍)*"
THANKS = [
    (
        r"(?:thanks|thank you|thank u|thankyou|ty|thx)(?: so much| a lot| very much)?",
        "You're welcome! Message us any time. 😊",
    ),
    (
        r"(?:dherai )?(?:dhanyabad|dhanyabaad|dhanyawad)",
        "Hajur, dhanyabad! Kehi chahiyema message garnuhos. 😊",
    ),
    (r"(?:धेरै )?धन्यवाद", "हजुर, धन्यवाद! केही चाहिएमा सन्देश पठाउनुहोस्। 😊"),
]


class ThanksShortcut(Shortcut):
    """Answers a message that is only a thank-you. "Ok" is not here: it can mean "yes, order it"."""

    name = "thanks"

    def answer(self, text: str) -> ShortcutAnswer | None:
        for pattern, answer in THANKS:
            if re.fullmatch(FILLER + pattern + FILLER, text, re.IGNORECASE):
                return ShortcutAnswer(answer)
        return None
