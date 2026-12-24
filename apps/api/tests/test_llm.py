import asyncio

import httpx2
import openai
import pytest
from openai.types.chat import ChatCompletionMessageParam
from pydantic import SecretStr

from app.core.config import Settings
from app.core.retry import RetryPolicy
from app.llm.base import LLM, LLMError, LLMResult, LLMUnavailableError
from app.llm.factory import build_complex_model, build_simple_model
from app.llm.openai_compatible import OpenAICompatibleLLM
from app.llm.retrying import RetryingLLM

HELLO: list[ChatCompletionMessageParam] = [{"role": "user", "content": "hi"}]
NO_WAIT = RetryPolicy(max_retries=2, base_delay_seconds=0)


def fake_provider(status: int, body: dict, headers: dict | None = None) -> OpenAICompatibleLLM:
    """A model whose provider always answers with this status and JSON body."""
    llm = OpenAICompatibleLLM("fake", "http://fake/v1", "test-key", "test-model", 5)
    transport = httpx2.MockTransport(
        lambda request: httpx2.Response(status, json=body, headers=headers)
    )
    llm.client = openai.AsyncOpenAI(
        api_key="test-key",
        base_url="http://fake/v1",
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=transport),
    )
    return llm


def completion(message: dict) -> dict:
    return {
        "id": "c1",
        "object": "chat.completion",
        "created": 0,
        "model": "test-model",
        "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15},
    }


class FailingLLM(LLM):
    """Raises `error` for the first `failures` calls, then answers."""

    name = "failing"

    def __init__(self, failures: int, error: LLMError) -> None:
        self.failures = failures
        self.error = error
        self.calls = 0

    async def generate(self, messages, tools=None, prompt=None) -> LLMResult:
        self.calls += 1
        if self.calls <= self.failures:
            raise self.error
        return LLMResult("Hello!", [], 0, 0, 0, self.name)


def test_answer_returns_text_and_tokens():
    body = completion({"role": "assistant", "content": "Hello!"})

    result = asyncio.run(fake_provider(200, body).generate(HELLO))

    assert result.text == "Hello!"
    assert (result.input_tokens, result.output_tokens) == (12, 3)


def test_tool_calls_are_returned():
    tool_call = {
        "id": "call_1",
        "type": "function",
        "function": {"name": "search_knowledge", "arguments": '{"query": "delivery"}'},
    }
    body = completion({"role": "assistant", "content": None, "tool_calls": [tool_call]})

    result = asyncio.run(fake_provider(200, body).generate(HELLO))

    assert result.tool_calls[0].name == "search_knowledge"
    assert result.tool_calls[0].arguments == '{"query": "delivery"}'


@pytest.mark.parametrize("status", [429, 500, 503])
def test_passing_failures_are_unavailable_errors(status):
    llm = fake_provider(status, {"error": {"message": "slow down"}}, {"retry-after": "3"})

    with pytest.raises(LLMUnavailableError) as raised:
        asyncio.run(llm.generate(HELLO))

    assert raised.value.retry_after == 3


def test_badly_written_tool_call_can_be_retried():
    body = {"error": {"message": "Failed to call a function", "code": "tool_use_failed"}}

    with pytest.raises(LLMUnavailableError):
        asyncio.run(fake_provider(400, body).generate(HELLO))


@pytest.mark.parametrize("status", [400, 401])
def test_wrong_requests_and_keys_are_not_retried(status):
    llm = fake_provider(status, {"error": {"message": "no"}})

    with pytest.raises(LLMError) as raised:
        asyncio.run(llm.generate(HELLO))

    assert not isinstance(raised.value, LLMUnavailableError)


def test_retrying_llm_answers_after_two_failures():
    llm = FailingLLM(2, LLMUnavailableError("down"))

    result = asyncio.run(RetryingLLM(llm, NO_WAIT).generate(HELLO))

    assert result.text == "Hello!"
    assert llm.calls == 3


def test_retrying_llm_gives_up_after_the_last_retry():
    llm = FailingLLM(10, LLMUnavailableError("down"))

    with pytest.raises(LLMUnavailableError):
        asyncio.run(RetryingLLM(llm, NO_WAIT).generate(HELLO))

    assert llm.calls == 3


def test_retrying_llm_does_not_repeat_a_wrong_request():
    llm = FailingLLM(1, LLMError("bad request"))

    with pytest.raises(LLMError):
        asyncio.run(RetryingLLM(llm, NO_WAIT).generate(HELLO))

    assert llm.calls == 1


def test_simple_and_complex_models_are_built_from_the_settings():
    settings = Settings(
        _env_file=None,
        groq_api_key=SecretStr("key"),
        groq_model="big",
        groq_simple_model="small",
    )

    assert build_simple_model(settings).name == "groq/small"
    assert build_complex_model(settings).name == "groq/big"


def test_no_model_is_built_without_a_key():
    settings = Settings(_env_file=None, groq_api_key=SecretStr(""), groq_model="big")

    assert build_complex_model(settings) is None
