import pytest

from app.agent.routing import ModelRouter
from app.agent.shortcuts.ask_for_staff import AskForStaffShortcut
from app.agent.shortcuts.thanks import ThanksShortcut
from tests.conftest import FakeLLM

SMALL = FakeLLM()
LARGE = FakeLLM()
ROUTER = ModelRouter(SMALL, LARGE)


@pytest.mark.parametrize("text", ["black suitcase cha?", "Price?", "24 inch ko kati ho", "hi"])
def test_simple_questions_use_the_small_model_first(text):
    route = ROUTER.route(text)

    assert route.level == "simple"
    assert route.models == [SMALL, LARGE]


@pytest.mark.parametrize(
    "text",
    [
        "Which one is better for a long trip",
        "Do you have black? And how big is it?",
        "yo ra tyo ma k farak cha",
        "मलाई यो किन्न मन छ",
        "my wheel is broken",
        "I am going on a trip " * 10,
    ],
)
def test_hard_questions_use_the_large_model_first(text):
    route = ROUTER.route(text)

    assert route.level == "complex"
    assert route.models == [LARGE, SMALL]


def test_missing_model_is_left_out():
    assert ModelRouter(None, LARGE).route("hi").models == [LARGE]


@pytest.mark.parametrize(
    "text",
    [
        "I want to talk to a human",
        "can i speak with your manager please",
        "malai manche sanga kura garnu cha",
        "is this a real person?",
        "मलाई मान्छे सँग कुरा गर्नु छ",
    ],
)
def test_asking_for_a_person_is_recognized(text):
    answer = AskForStaffShortcut().answer(text)

    assert answer is not None
    assert answer.handoff_reason == "customer_asked"


@pytest.mark.parametrize("text", ["a bag for one person", "bag for my manager", "staff discount?"])
def test_mentioning_a_person_is_not_asking_for_one(text):
    assert AskForStaffShortcut().answer(text) is None


@pytest.mark.parametrize("text", ["Thanks!", "thank you so much 🙏", "dhanyabad", "धन्यवाद"])
def test_thanks_is_answered_by_code(text):
    assert ThanksShortcut().answer(text) is not None


@pytest.mark.parametrize("text", ["ok", "thanks, 2 pieces please", "hajur", "👍"])
def test_a_possible_yes_or_request_is_left_to_the_model(text):
    assert ThanksShortcut().answer(text) is None
