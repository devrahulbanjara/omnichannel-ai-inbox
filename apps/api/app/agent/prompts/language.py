"""Finds the customer's language in code, so the model does not have to guess."""

import re

from app.models import Message
from app.models.enums import SenderType

NEPALI_LETTER = re.compile(r"[\u0900-\u097F]")
LATIN_LETTER = re.compile(r"[A-Za-z]")
ROMAN_NEPALI_WORD = re.compile(
    r"\b(?:cha|chha|xa|cha+ina|chaina|xaina|ho|hajur|ko|ma|lai|malai|maile|timro|tapai\w*|hamro|"
    r"yo|tyo|kun|kati|kasari|kaha|kahile|ke|ani|ra|pani|matra|chahi\w*|lagcha|lagchha|parcha|"
    r"garnu\w*|garna|gara|dinu\w*|deu|dekhau\w*|hunch\w*|huncha|sakin\w*|milcha|milxa|kinna|"
    r"kinchu|kineko|bhanda|sasto|ramro|dai|didi|namaste|bhayo|bigriyo)\b",
    re.IGNORECASE,
)


def language_rule(messages: list[Message]) -> str:
    """From the newest customer message that has letters; "2" or "👍" say nothing."""
    text = ""
    for message in reversed(messages):
        if message.sender_type != SenderType.CUSTOMER:
            continue
        if NEPALI_LETTER.search(message.text) or LATIN_LETTER.search(message.text):
            text = message.text
            break
    if NEPALI_LETTER.search(text):
        return "Reply in Nepali, in Devanagari letters."
    if ROMAN_NEPALI_WORD.search(text):
        return (
            "Reply in Roman Nepali: Nepali words in English letters, like "
            '"Hajur, yo Rs 5,900 ho. Kun color chahiyo?" Use no Devanagari letters.'
        )
    return "Reply in English."
