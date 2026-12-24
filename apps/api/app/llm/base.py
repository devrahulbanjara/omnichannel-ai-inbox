from abc import ABC, abstractmethod
from dataclasses import dataclass

from langfuse.model import PromptClient
from openai.types.chat import ChatCompletionMessageParam, ChatCompletionToolParam


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON text written by the model


@dataclass
class LLMResult:
    text: str | None
    tool_calls: list[ToolCall]
    input_tokens: int
    output_tokens: int
    latency_ms: int
    model: str


class LLMError(Exception):
    """The model gave no answer. Sending the same request again would fail again."""


class LLMUnavailableError(LLMError):
    """A failure that may pass: rate limit, outage, timeout."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after  # seconds, when the provider says so


class LLM(ABC):
    """A chat model. Wrappers such as RetryingLLM are LLMs too, so they can be stacked."""

    name: str  # provider and model, e.g. "groq/openai/gpt-oss-120b"

    @abstractmethod
    async def generate(
        self,
        messages: list[ChatCompletionMessageParam],
        tools: list[ChatCompletionToolParam] | None = None,
        prompt: PromptClient | None = None,
    ) -> LLMResult:
        """The model's next message. `prompt` links the call to that prompt version in Langfuse.
        Raises LLMError."""
