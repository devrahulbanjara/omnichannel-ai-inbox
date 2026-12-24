import re

from app.agent.guardrails.base import Guardrail, GuardrailContext, GuardrailResult

LINK = re.compile(r"(?:https?://|www\.)[^\s<>()\[\]]+", re.IGNORECASE)


def find_links(text: str) -> set[str]:
    links = set()
    for link in LINK.findall(text):
        links.add(link.rstrip(".,!?;:'\""))
    return links


class LinkGuardrail(Guardrail):
    """Blocks links that no tool result or earlier store message contains."""

    async def check(self, text: str, context: GuardrailContext) -> GuardrailResult:
        known_links: set[str] = set()
        for trusted_text in context.trusted_texts:
            known_links |= find_links(trusted_text)

        unknown_links = find_links(text) - known_links
        if unknown_links:
            link_list = ", ".join(sorted(unknown_links))
            problem = f"These links are not from the store: {link_list}. Remove them."
            return GuardrailResult(text, problem)
        return GuardrailResult(text)
