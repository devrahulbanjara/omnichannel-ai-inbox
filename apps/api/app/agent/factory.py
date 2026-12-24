"""Puts the agent together: its models, shortcuts, tools and guardrails."""

from functools import lru_cache

from app.agent.guardrails.base import GuardrailChain
from app.agent.guardrails.length import LengthGuardrail
from app.agent.guardrails.link import LinkGuardrail
from app.agent.guardrails.message_rate import MessageRateGuardrail
from app.agent.guardrails.plain_text import PlainTextGuardrail
from app.agent.guardrails.price import PriceGuardrail
from app.agent.guardrails.promise import PromiseGuardrail
from app.agent.guardrails.script import ScriptGuardrail
from app.agent.loop import Agent
from app.agent.routing import ModelRouter
from app.agent.shortcuts.ask_for_staff import AskForStaffShortcut
from app.agent.shortcuts.thanks import ThanksShortcut
from app.agent.tools.hand_to_staff import HandToStaffTool
from app.agent.tools.my_orders import MyOrdersTool
from app.agent.tools.prepare_order import PrepareOrderTool
from app.agent.tools.remember_customer import RememberCustomerTool
from app.agent.tools.search_products import SearchProductsTool
from app.core.config import settings
from app.core.rate_limit import RateLimiter
from app.llm.factory import build_complex_model, build_simple_model

MAX_REPLY_CHARACTERS = 1000  # RahulCoolGram refuses longer messages


def build_agent(router: ModelRouter) -> Agent:
    message_limiter = RateLimiter(settings.agent_messages_per_minute, window_seconds=60)
    input_guardrails = GuardrailChain([MessageRateGuardrail(message_limiter)])
    output_guardrails = GuardrailChain(
        [
            PlainTextGuardrail(),  # first, so the others check the text the customer will see
            LengthGuardrail(MAX_REPLY_CHARACTERS),
            ScriptGuardrail(),
            PromiseGuardrail(),
            PriceGuardrail(),
            LinkGuardrail(),
        ]
    )
    return Agent(
        router=router,
        shortcuts=[AskForStaffShortcut(), ThanksShortcut()],
        tools=[
            SearchProductsTool(),
            PrepareOrderTool(),
            MyOrdersTool(),
            HandToStaffTool(),
            RememberCustomerTool(),
        ],
        input_guardrails=input_guardrails,
        output_guardrails=output_guardrails,
        turn_seconds=settings.agent_turn_seconds,
    )


@lru_cache  # one agent per process: the rate limiter must remember earlier messages
def get_agent() -> Agent:
    """A FastAPI dependency, so tests can replace it."""
    router = ModelRouter(
        simple_model=build_simple_model(settings), complex_model=build_complex_model(settings)
    )
    return build_agent(router)
