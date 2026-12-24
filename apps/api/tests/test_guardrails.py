import asyncio

import pytest

from app.agent.guardrails.base import Guardrail, GuardrailChain, GuardrailContext, GuardrailResult
from app.agent.guardrails.length import LengthGuardrail
from app.agent.guardrails.link import LinkGuardrail
from app.agent.guardrails.message_rate import MessageRateGuardrail
from app.agent.guardrails.plain_text import PlainTextGuardrail
from app.agent.guardrails.price import PriceGuardrail, find_prices
from app.core.rate_limit import RateLimiter

SEARCH_RESULT = "- HLC-01-BLACK-24INCH: color Black, Rs 5,900, 8 in stock"


def check(guardrail: Guardrail, text: str, *trusted_texts: str) -> GuardrailResult:
    return asyncio.run(guardrail.check(text, GuardrailContext("c1", "", list(trusted_texts))))


class NeverReached(Guardrail):
    async def check(self, text: str, context: GuardrailContext) -> GuardrailResult:
        raise AssertionError("this guardrail must not run")


def test_chain_passes_cleaned_text_to_the_next_guardrail():
    chain = GuardrailChain([PlainTextGuardrail(), LengthGuardrail(5)])

    result = check(chain, "**Hello**")

    assert result == GuardrailResult("Hello")


def test_chain_stops_at_the_first_problem():
    result = check(GuardrailChain([LengthGuardrail(3), NeverReached()]), "Hello")

    assert result.problem is not None


@pytest.mark.parametrize("text", ["", "  \n"])
def test_empty_reply_is_blocked(text):
    assert check(LengthGuardrail(1000), text).problem is not None


@pytest.mark.parametrize(
    "text", ["Rs 5,900", "Rs. 5900", "NPR 5,900", "5900 rupees", "5,900/-", "रु ५,९००", "rs5900."]
)
def test_prices_are_found_in_every_way_of_writing(text):
    assert find_prices(text) == {5900}


@pytest.mark.parametrize("text", ["24 inch", "8 in stock", "2) Trolley", "Call 9841527390"])
def test_other_numbers_are_not_prices(text):
    assert find_prices(text) == set()


def test_price_from_a_tool_result_is_allowed():
    assert check(PriceGuardrail(), "It is Rs. 5900.", SEARCH_RESULT).problem is None


def test_price_that_is_not_in_the_data_is_blocked():
    result = check(PriceGuardrail(), "Rs 5,900, for you Rs 4,000", SEARCH_RESULT)

    assert "Rs 4,000" in result.problem
    assert "Rs 5,900" not in result.problem


def test_link_from_the_store_is_allowed_and_others_are_blocked():
    trusted = "Track it at https://shop.example/track/1"

    known = check(LinkGuardrail(), "See https://shop.example/track/1.", trusted)
    unknown = check(LinkGuardrail(), "Pay at https://evil.example/pay", trusted)

    assert known.problem is None
    assert "https://evil.example/pay" in unknown.problem


def test_message_rate_blocks_above_the_limit():
    guardrail = MessageRateGuardrail(RateLimiter(1, window_seconds=60))

    assert check(guardrail, "hi").problem is None
    assert check(guardrail, "hi").problem is not None
