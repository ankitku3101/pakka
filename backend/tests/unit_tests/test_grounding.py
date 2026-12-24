"""PLAN 1.6 Done when: unit tests with crafted replies pass."""

import json
from collections.abc import Sequence
from typing import Any

import pytest
from langchain_core.messages import AnyMessage, HumanMessage

from pakka.contracts.policy import Proposal
from pakka.graphs.f1_order_help import nodes
from pakka.graphs.f1_order_help.prompts import REPLY, SAFE_REPLY
from pakka.graphs.f1_order_help.state import F1State
from pakka.policy.grounding import ungrounded_numbers

RESULT = {
    "number": "1001",
    "total_paise": 12990000,
    "deliveries": [{"delivered_at": "2026-12-16T20:00:00Z"}],  # 17 Dec, 01:30 IST
}
SOURCE = REPLY.format(facts=json.dumps({"result": RESULT}))


@pytest.mark.parametrize(
    ("reply", "flagged"),
    [
        ("Aapka order 1001 deliver ho gaya hai.", []),
        ("Order total ₹1,29,900 tha.", []),  # paise said in rupees, Indian grouping
        ("Order total ₹129900.00 tha.", []),
        ("Order 17 December ko deliver hua.", []),  # the IST date is allowed too
        ("Raat 1:30 baje deliver hua.", []),
        ("ऑर्डर १००१ डिलीवर हो गया।", []),  # Devanagari digits
        ("Order ke last 4 digits batayiye.", []),  # from the prompt itself
        ("Order 1002 deliver ho gaya.", ["1002"]),
        ("Total ₹1,29,000 tha, 5 din mein refund.", ["1,29,000", "5"]),
        ("Order 18 December ko aayega.", ["18"]),
        ("Aapko ₹500 cashback milega.", ["500"]),
        ("Order १००२ नहीं मिला।", ["१००२"]),
    ],
)
def test_ungrounded_numbers(reply: str, flagged: list[str]) -> None:
    assert ungrounded_numbers(reply, SOURCE) == flagged


class CraftedBrain:
    """Gives the crafted replies in order and counts the calls."""

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.calls = 0

    def understand(self, messages: Sequence[AnyMessage]) -> Any:
        raise AssertionError("respond never calls understand")

    def reply(self, messages: Sequence[AnyMessage], facts: str) -> str:
        self.calls += 1
        return self.replies.pop(0)


STATE: F1State = {"messages": [HumanMessage("order 1001?")], "result": RESULT}


def said(brain: CraftedBrain) -> str:
    text = nodes.respond(STATE, brain)["messages"][0].text
    assert isinstance(text, str)
    return text


def test_a_grounded_reply_is_said_as_is() -> None:
    brain = CraftedBrain("Order 1001 deliver ho gaya.")
    assert said(brain) == "Order 1001 deliver ho gaya."
    assert brain.calls == 1


def test_an_ungrounded_reply_is_regenerated_once() -> None:
    brain = CraftedBrain("Order 1002 deliver ho gaya.", "Order 1001 deliver ho gaya.")
    assert said(brain) == "Order 1001 deliver ho gaya."
    assert brain.calls == 2


def test_not_found_can_say_the_order_number_the_caller_gave() -> None:
    lookup = Proposal(
        tool="get_order_status", args={"number": "1005", "phone_last4": "4321"}
    )
    state: F1State = {"messages": [HumanMessage("order 1005")], "proposal": lookup}
    reply = nodes.respond(state, CraftedBrain("Order 1005 nahi mila."))
    assert reply["messages"][0].text == "Order 1005 nahi mila."


def test_two_ungrounded_replies_give_the_safe_reply() -> None:
    brain = CraftedBrain("₹500 refund milega.", "₹499 refund milega.")
    assert said(brain) == SAFE_REPLY
    assert brain.calls == 2


def test_a_range_written_with_an_en_dash_backs_both_ends() -> None:
    passage = {"source": "returns.md", "title": "Refunds", "content": "within 5–7 days"}
    state: F1State = {
        "messages": [HumanMessage("refund kab aayega?")],
        "result": {"passages": [passage]},
    }
    brain = CraftedBrain("Refund 5 se 7 din mein aayega.")
    assert (
        nodes.respond(state, brain)["messages"][0].text
        == "Refund 5 se 7 din mein aayega."
    )
    assert brain.calls == 1
