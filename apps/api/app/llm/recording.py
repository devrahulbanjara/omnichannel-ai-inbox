"""The invocation log: what every model call, tool call and blocked text of a run contained."""

import time
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from app.llm.base import LLM, LLMError


@dataclass
class RunStep:
    kind: str  # RunStepKind
    name: str  # the model, tool or guardrail
    request: Any
    response: Any = None
    error: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    duration_ms: int = 0


@dataclass
class RunRecorder:
    route: str | None = None
    route_reason: str | None = None
    steps: list[RunStep] = field(default_factory=list)


# Set for the duration of one run. Recording is off outside a run.
current_run: ContextVar[RunRecorder | None] = ContextVar("current_run", default=None)


def record(step: RunStep) -> None:
    run = current_run.get()
    if run is not None:
        run.steps.append(step)


class RecordingLLM(LLM):
    """Records every attempt of another LLM, failed ones too."""

    def __init__(self, llm: LLM) -> None:
        self.name = llm.name
        self.llm = llm

    async def generate(self, messages, tools=None, prompt=None):
        step = RunStep("model", self.name, request={"messages": list(messages), "tools": []})
        for tool in tools or []:
            step.request["tools"].append(tool["function"]["name"])
        started = time.monotonic()
        try:
            result = await self.llm.generate(messages, tools, prompt)
        except LLMError as exc:
            step.error = str(exc)
            raise
        except BaseException:  # cancelled: the time limit of the whole reply
            step.error = "stopped by the time limit"
            raise
        else:
            calls = []
            for call in result.tool_calls:
                calls.append({"name": call.name, "arguments": call.arguments})
            step.response = {"text": result.text, "tool_calls": calls}
            step.input_tokens = result.input_tokens
            step.output_tokens = result.output_tokens
            return result
        finally:
            step.duration_ms = round((time.monotonic() - started) * 1000)
            record(step)
