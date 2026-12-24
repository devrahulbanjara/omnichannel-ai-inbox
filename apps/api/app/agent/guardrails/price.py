import re

from app.agent.guardrails.base import Guardrail, GuardrailContext, GuardrailResult

NUMBER = r"\d[\d,]*"
PRICE = re.compile(
    rf"(?:\bRs\.?|\bNPR|रु\.?|रू\.?)\s*({NUMBER})|({NUMBER})\s*(?:/-|rupees?\b|rupaiya\b|रुपैयाँ)",
    re.IGNORECASE,
)


def find_prices(text: str) -> set[int]:
    prices = set()
    for match in PRICE.finditer(text):
        number = match.group(1) or match.group(2)
        prices.add(int(number.replace(",", "")))  # int() also reads Nepali digits
    return prices


class PriceGuardrail(Guardrail):
    """Blocks prices that no tool result or earlier store message contains.

    It proves that a price exists, not that it belongs to the product named next to it.
    """

    async def check(self, text: str, context: GuardrailContext) -> GuardrailResult:
        known_prices: set[int] = set()
        for trusted_text in context.trusted_texts:
            known_prices |= find_prices(trusted_text)

        unknown_prices = find_prices(text) - known_prices
        if unknown_prices:
            amounts = []
            for price in sorted(unknown_prices):
                amounts.append(f"Rs {price:,}")
            problem = (
                f"These amounts are not in the store's data: {', '.join(amounts)}. Use only exact "
                "prices from search_products. Do not add prices up, and do not repeat an amount "
                "the customer named."
            )
            return GuardrailResult(text, problem)
        return GuardrailResult(text)
