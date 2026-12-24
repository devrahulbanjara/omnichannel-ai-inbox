"""Hides personal data in logs and traces."""

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Nepali mobile numbers (98..., 97...), also with +977, spaces or dashes.
PHONE = re.compile(r"(?<!\d)(?:\+?977[\s-]?)?9[78]\d(?:[\s-]?\d){7}(?!\d)")


def hide_personal_data(text: str) -> str:
    text = EMAIL.sub("[email]", text)
    return PHONE.sub("[phone]", text)


def hide_in(value):
    """The same value with every text in it cleaned. For JSON-like data."""
    if isinstance(value, str):
        return hide_personal_data(value)
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            cleaned[key] = hide_in(item)
        return cleaned
    if isinstance(value, list | tuple):
        items = []
        for item in value:
            items.append(hide_in(item))
        return items
    return value
