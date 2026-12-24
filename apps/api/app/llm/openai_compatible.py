import time

import openai
from langfuse.model import PromptClient
from loguru import logger
from openai.types.chat import ChatCompletionMessageParam, ChatCompletionToolParam

import app.llm.tracing  # noqa: F401  must run before a client is created
from app.llm.base import LLM, LLMError, LLMResult, LLMUnavailableError, ToolCall


class OpenAICompatibleLLM(LLM):
    """One model of any provider that offers an OpenAI-compatible API, such as Groq or Gemini.
    Makes one attempt per call."""

    def __init__(
        self,
        provider: str,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float,
        reasoning_effort: str | None = None,
    ) -> None:
        self.name = f"{provider}/{model}"
        self.model = model
        self.reasoning_effort = reasoning_effort  # how long it thinks; not every model has this
        self.client = openai.AsyncOpenAI(
            base_url=base_url, api_key=api_key, timeout=timeout_seconds, max_retries=0
        )

    async def generate(
        self,
        messages: list[ChatCompletionMessageParam],
        tools: list[ChatCompletionToolParam] | None = None,
        prompt: PromptClient | None = None,
    ) -> LLMResult:
        started = time.monotonic()
        try:
            # langfuse_prompt is read by the Langfuse patch and not sent to the provider.
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=tools or openai.omit,
                reasoning_effort=self.reasoning_effort or openai.omit,  # type: ignore[arg-type]
                langfuse_prompt=prompt,  # type: ignore[call-arg]
            )
        except openai.APIError as exc:
            raise self._to_llm_error(exc) from exc

        if not response.choices:
            raise LLMUnavailableError(f"{self.name} returned no answer")
        message = response.choices[0].message

        tool_calls = []
        for call in message.tool_calls or []:
            if call.type == "function":
                tool_calls.append(ToolCall(call.id, call.function.name, call.function.arguments))

        result = LLMResult(
            text=message.content,
            tool_calls=tool_calls,
            input_tokens=response.usage.prompt_tokens if response.usage else 0,
            output_tokens=response.usage.completion_tokens if response.usage else 0,
            latency_ms=round((time.monotonic() - started) * 1000),
            model=self.name,
        )
        logger.info(
            "{} answered: {} tokens in, {} out, {} ms",
            self.name,
            result.input_tokens,
            result.output_tokens,
            result.latency_ms,
        )
        return result

    def _to_llm_error(self, exc: openai.APIError) -> LLMError:
        message = f"{self.name} failed: {exc}"
        if isinstance(exc, openai.APIConnectionError):  # includes timeouts
            return LLMUnavailableError(message)
        if isinstance(exc, openai.APIStatusError):
            if exc.status_code == 429 or exc.status_code >= 500:
                return LLMUnavailableError(message, self._retry_after(exc))
            # Groq's 400 for a badly written tool call. The next attempt is often correct.
            if exc.code == "tool_use_failed":
                return LLMUnavailableError(message)
        return LLMError(message)

    @staticmethod
    def _retry_after(exc: openai.APIStatusError) -> float | None:
        try:
            return float(exc.response.headers["retry-after"])
        except KeyError, ValueError:  # missing, or a date instead of seconds
            return None
