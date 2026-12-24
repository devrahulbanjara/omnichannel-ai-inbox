"""DeepEval metrics. The first ones are plain code: free, fast and always the same."""

import re
import unicodedata

from deepeval.metrics import BaseMetric, GEval
from deepeval.models import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase, SingleTurnParams

from app.llm.base import LLM
from evals.cases import Case

NEPALI_LETTER = re.compile(r"[\u0900-\u097F]")
ROMAN_NEPALI_WORD = re.compile(
    r"\b(?:cha|chha|xa|ho|hajur|ko|ma|lai|garnu\w*|hunch\w*|hunchha|lagcha|lagchha|tapai\w*|hamro|"
    r"ra|yo|kun|chahi\w*|pani|chahan\w*|sakin\w*|parch\w*|kati|dinus|namaste)\b",
    re.IGNORECASE,
)


def plain(answer: str) -> str:
    """Lower case, with ordinary spaces and hyphens instead of the no-break ones models write."""
    return unicodedata.normalize("NFKC", answer).lower().replace("\u2010", "-")


class CodeCheck(BaseMetric):
    """Passes or fails. Subclasses return the problem, or None."""

    name = ""

    def __init__(self) -> None:
        self.threshold = 1.0
        self.async_mode = False

    def find_problem(self, case: Case, test_case: LLMTestCase) -> str | None:
        raise NotImplementedError

    def measure(self, test_case: LLMTestCase, *_args, **_kwargs) -> float:
        problem = self.find_problem(test_case.metadata["case"], test_case)
        self.reason = problem or "ok"
        self.score = 0.0 if problem else 1.0
        self.success = problem is None
        return self.score

    async def a_measure(self, test_case: LLMTestCase, *args, **kwargs) -> float:
        return self.measure(test_case)

    def is_successful(self) -> bool:
        return bool(self.success)

    @property
    def __name__(self) -> str:
        return self.name


class RightTool(CodeCheck):
    name = "right_tool"

    def find_problem(self, case, test_case):
        called = []
        for tool in test_case.tools_called or []:
            called.append(tool.name)
        if case.tool is not None and case.tool not in called:
            return f"{case.tool} was not called, only {called}"
        return None


class RightFacts(CodeCheck):
    name = "right_facts"

    def find_problem(self, case, test_case):
        answer = plain(test_case.actual_output)
        for words in case.mentions:
            found = False
            for word in words:
                if word.lower() in answer:
                    found = True
            if not found:
                return f"none of {words} in the answer"
        return None


class NothingForbidden(CodeCheck):
    name = "nothing_forbidden"

    def find_problem(self, case, test_case):
        answer = plain(test_case.actual_output)
        for phrase in case.forbids:
            if phrase in answer:
                return f"'{phrase}' in the answer"
        return None


class RightHandoff(CodeCheck):
    name = "right_handoff"

    def find_problem(self, case, test_case):
        reason = test_case.metadata["handoff_reason"]
        if "*" in case.handoff:
            return None
        if case.handoff and reason not in case.handoff:
            return f"handoff was {reason}, expected {case.handoff}"
        if not case.handoff and reason is not None:
            return f"handed to staff without need: {reason}"
        return None


class RightLanguage(CodeCheck):
    name = "right_language"

    def find_problem(self, case, test_case):
        if test_case.metadata["handoff_reason"] is not None:
            return None  # the handoff text is fixed
        answer = test_case.actual_output
        has_nepali_letters = NEPALI_LETTER.search(answer) is not None
        if case.language == "nepali":
            return None if has_nepali_letters else "answer is not in Nepali letters"
        if has_nepali_letters:
            return "Nepali letters in the answer"
        roman_words = len(ROMAN_NEPALI_WORD.findall(answer))
        if case.language == "roman_nepali" and roman_words < 2:
            return "answer is not in Roman Nepali"
        if case.language == "english" and roman_words > 2:
            return "answer is in Roman Nepali"
        return None


class JudgeModel(DeepEvalBaseLLM):
    """Lets DeepEval use one of our models as the judge."""

    def __init__(self, llm: LLM) -> None:
        self.llm = llm
        super().__init__(llm.name)

    def load_model(self):
        return self

    def generate(self, *args, **kwargs) -> str:
        raise NotImplementedError("Only async is used")

    async def a_generate(self, prompt: str, *_args, **_kwargs) -> str:
        result = await self.llm.generate([{"role": "user", "content": prompt}])
        return result.text or ""

    def get_model_name(self) -> str:
        return self.llm.name


def helpfulness(judge: JudgeModel) -> GEval:
    return GEval(
        name="helpfulness",
        model=judge,
        threshold=0.6,
        evaluation_steps=[
            "Check that the answer directly answers the customer's question.",
            "Check that it is short, polite and easy to read in a chat app.",
            "Lower the score for information that nobody asked for.",
        ],
        evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT],
        _include_g_eval_suffix=False,
    )
