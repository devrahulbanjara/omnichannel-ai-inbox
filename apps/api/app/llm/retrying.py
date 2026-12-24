import asyncio

from langfuse.model import PromptClient
from loguru import logger
from openai.types.chat import ChatCompletionMessageParam, ChatCompletionToolParam

from app.core.retry import RetryPolicy
from app.llm.base import LLM, LLMResult, LLMUnavailableError


class RetryingLLM(LLM):
    """Calls another LLM again when it is unavailable."""

    def __init__(self, llm: LLM, policy: RetryPolicy) -> None:
        self.name = llm.name
        self.llm = llm
        self.policy = policy

    async def generate(
        self,
        messages: list[ChatCompletionMessageParam],
        tools: list[ChatCompletionToolParam] | None = None,
        prompt: PromptClient | None = None,
    ) -> LLMResult:
        retry_number = 0
        while True:
            try:
                return await self.llm.generate(messages, tools, prompt)
            except LLMUnavailableError as exc:
                retry_number += 1
                delay = self.policy.delay_before_retry(retry_number, exc.retry_after)
                if delay is None:
                    raise
                logger.warning("{}. Retry {} in {:.1f} s", exc, retry_number, delay)
                await asyncio.sleep(delay)
