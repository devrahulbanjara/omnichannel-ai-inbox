from app.core.config import Settings
from app.core.retry import RetryPolicy
from app.llm.base import LLM
from app.llm.openai_compatible import OpenAICompatibleLLM
from app.llm.recording import RecordingLLM
from app.llm.retrying import RetryingLLM


def build_model(settings: Settings, model: str, reasoning_effort: str | None = None) -> LLM | None:
    """One Groq model that records every attempt and retries. None if it is not configured."""
    api_key = settings.groq_api_key.get_secret_value()
    if not api_key or not model:
        return None
    llm = OpenAICompatibleLLM(
        "groq",
        settings.groq_base_url,
        api_key,
        model,
        settings.llm_timeout_seconds,
        reasoning_effort,
    )
    # Limits per minute pass in seconds. Waiting is better than giving up, or starting over, in the
    # middle of an order.
    policy = RetryPolicy(max_retries=settings.llm_max_retries, max_delay_seconds=30)
    return RetryingLLM(RecordingLLM(llm), policy)


def build_simple_model(settings: Settings) -> LLM | None:
    return build_model(settings, settings.groq_simple_model, settings.groq_simple_effort)


def build_complex_model(settings: Settings) -> LLM | None:
    return build_model(settings, settings.groq_model, settings.groq_complex_effort)
