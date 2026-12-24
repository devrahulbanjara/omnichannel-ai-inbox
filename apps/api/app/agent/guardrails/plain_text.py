import re

from app.agent.guardrails.base import Guardrail, GuardrailContext, GuardrailResult


class PlainTextGuardrail(Guardrail):
    """Removes markdown and long dashes. Chat apps show markdown symbols as they are, people
    rarely type long dashes, and the model does not always follow the prompt's rules."""

    async def check(self, text: str, context: GuardrailContext) -> GuardrailResult:
        return GuardrailResult(replace_long_dashes(strip_markdown(text)))


def replace_long_dashes(text: str) -> str:
    text = re.sub(r"(?<=\w)[ \t]*—[ \t]*(?=\w)", ", ", text)  # "Yes — we do" -> "Yes, we do"
    return text.replace("—", "-").replace(" – ", " - ")


def strip_markdown(text: str) -> str:
    """Remove markdown formatting, keeping the words, line breaks and list markers."""
    lines = []
    for line in text.splitlines():
        line = re.sub(r"^\s{0,3}#{1,6}\s+", "", line)  # "## Heading" -> "Heading"
        line = re.sub(r"^(\s*)[*+]\s+", r"\1- ", line)  # "* item" -> "- item"
        line = re.sub(r"\*\*(.+?)\*\*", r"\1", line)  # **bold**
        line = re.sub(r"__(.+?)__", r"\1", line)  # __bold__
        line = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", line)  # *italic*
        line = re.sub(r"`([^`]+)`", r"\1", line)  # `code`
        line = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", line)  # [text](url)
        lines.append(line.rstrip())  # trailing spaces are markdown line breaks
    plain_text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", plain_text).strip()
