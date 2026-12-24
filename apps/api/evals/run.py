"""Ask the real agent every eval question and score the answers.

uv run --group evals python -m evals.run [--only price] [--judge] [--prompt file.txt]

Needs seeded demo data and a Groq key. Uses about 2 model calls per question.
Writes evals/results/<name>.json. Nothing is sent to a customer.
"""

import argparse
import asyncio
import json
import os
import time
from pathlib import Path

os.environ["DEEPEVAL_TELEMETRY_OPT_OUT"] = "YES"

from deepeval.test_case import LLMTestCase, ToolCall
from sqlalchemy import select

from app.agent.factory import get_agent
from app.agent.prompts.conversation import ConversationContext, conversation_prompt
from app.agent.prompts.system import fallback_prompt
from app.agent.tools.base import ToolContext
from app.core.config import settings
from app.core.database import SessionLocal
from app.llm.base import LLMError
from app.llm.factory import build_model
from app.llm.recording import RunRecorder, current_run
from app.models import Message, StoreInfo
from app.models.enums import SenderType
from app.services.order import OrderService
from app.services.organization import OrganizationService
from evals.cases import CASES, Case
from evals.checks import (
    JudgeModel,
    NothingForbidden,
    RightFacts,
    RightHandoff,
    RightLanguage,
    RightTool,
    helpfulness,
)

RESULTS = Path(__file__).parent / "results"
JUDGE_MODEL = "qwen/qwen3.8-27b"  # another family than the agent's, with its own free quota
SENDERS = {"user": SenderType.CUSTOMER, "assistant": SenderType.AI}


async def ask_agent(case: Case, system_prompt) -> tuple[LLMTestCase, RunRecorder]:
    recorder = RunRecorder()
    current_run.set(recorder)
    async with SessionLocal() as session:
        org = await OrganizationService(session).get_current()
        store_info = await session.scalars(
            select(StoreInfo).where(StoreInfo.org_id == org.id).order_by(StoreInfo.topic)
        )
        messages = []
        for role, text in [*case.earlier, ("user", case.question)]:
            messages.append(Message(sender_type=SENDERS[role], text=text))
        prompt = conversation_prompt(
            system_prompt,
            ConversationContext(
                org,
                messages,
                list(store_info),
                delivery=await OrderService(session).delivery_text(org),
            ),
        )
        context = ToolContext(session=session, org=org, store_info=prompt.store_info)
        started = time.monotonic()
        reply = await get_agent().reply(prompt.messages, context, system_prompt)

    tools_called = []
    for step in recorder.steps:
        if step.kind == "tool":
            tools_called.append(ToolCall(name=step.name))
    test_case = LLMTestCase(
        input=case.question,
        actual_output=reply.text,
        tools_called=tools_called,
        metadata={
            "case": case,
            "handoff_reason": reply.handoff_reason,
            "seconds": round(time.monotonic() - started, 1),
        },
    )
    return test_case, recorder


async def main(args: argparse.Namespace) -> None:
    system_prompt = fallback_prompt()  # the prompt in code, not the one in Langfuse
    if args.prompt:
        system_prompt.prompt = Path(args.prompt).read_text()
    checks = [RightTool(), RightFacts(), NothingForbidden(), RightHandoff(), RightLanguage()]
    judge = helpfulness(JudgeModel(build_model(settings, JUDGE_MODEL))) if args.judge else None

    rows = []
    for case in CASES:
        if args.only and args.only not in case.id:
            continue
        if rows:
            await asyncio.sleep(args.pause)  # stay under the free tokens-per-minute limit
        try:
            test_case, recorder = await ask_agent(case, system_prompt)
        except LLMError as exc:
            print(f"SKIP {case.id}: {exc}")
            continue

        problems = {}
        for check in checks:
            check.measure(test_case)
            if not check.is_successful():
                problems[check.name] = check.reason
        row = {
            "id": case.id,
            "language": case.language,
            "passed": not problems,
            "problems": problems,
            "question": case.question,
            "answer": test_case.actual_output,
            "route": recorder.route,
            "steps": [],
            "input_tokens": 0,
            "output_tokens": 0,
            "seconds": test_case.metadata["seconds"],
        }
        for step in recorder.steps:
            row["steps"].append(f"{step.kind}:{step.name}" + (" FAILED" if step.error else ""))
            row["input_tokens"] += step.input_tokens
            row["output_tokens"] += step.output_tokens
        if judge is not None and case.judged:
            row["helpfulness"] = await judge.a_measure(test_case, _show_indicator=False)
        rows.append(row)
        print(f"{'PASS' if row['passed'] else 'FAIL'} {case.id} {problems or ''}", flush=True)

    save(rows, args.name)


def save(rows: list[dict], name: str) -> None:
    by_language: dict[str, list[int]] = {}
    passed = 0
    tokens = 0
    for row in rows:
        counts = by_language.setdefault(row["language"], [0, 0])
        counts[0] += row["passed"]
        counts[1] += 1
        passed += row["passed"]
        tokens += row["input_tokens"] + row["output_tokens"]
    print(f"\n{passed} of {len(rows)} passed, {tokens // max(len(rows), 1)} tokens per answer")
    for language, (good, total) in by_language.items():
        print(f"  {language}: {good} of {total}")
    path = RESULTS / f"{name}.json"
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n")
    print(f"Saved {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="part of a case id")
    parser.add_argument("--judge", action="store_true", help="also use the judge model")
    parser.add_argument("--prompt", help="a text file to use instead of the prompt in code")
    parser.add_argument("--name", default="latest", help="name of the result file")
    parser.add_argument("--pause", type=float, default=8, help="seconds between questions")
    asyncio.run(main(parser.parse_args()))
