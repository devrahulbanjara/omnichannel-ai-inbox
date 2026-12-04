import re

# "Rs 5,900", "Rs. 5900", "NPR 5,900", "रु ५,९००". \d also matches Devanagari digits, and
# int() reads them, so prices written in Nepali script compare equal to the catalog's.
PRICE_PATTERN = re.compile(r"(?:\bRs\.?|\bNPR|रु\.?|रू\.?)\s*(\d[\d,]*)", re.IGNORECASE)


def find_prices(text: str) -> set[int]:
    """Every amount written as a price in the text."""
    prices = set()
    for match in PRICE_PATTERN.finditer(text):
        digits = match.group(1).replace(",", "")
        prices.add(int(digits))
    return prices


def unverified_prices(answer: str, sources: list[str]) -> set[int]:
    """Prices in the answer that appear in none of the sources. The sources are texts that
    come from the store: tool results and earlier staff or AI messages, never customer text."""
    known_prices = set()
    for source in sources:
        known_prices |= find_prices(source)
    return find_prices(answer) - known_prices
