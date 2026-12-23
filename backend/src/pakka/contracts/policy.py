from typing import Any, Literal

from pydantic import BaseModel

EscalationReason = Literal[
    "asked_for_human", "caller_angry", "unsure_twice", "out_of_policy"
]


class Decision(BaseModel):
    allowed: bool
    reasons: list[str]  # one code per rule checked, e.g. "return_window_closed"


class Proposal(BaseModel):
    """An action the agent wants to take. Only the policy gate decides whether it runs."""

    tool: str
    args: dict[str, Any]
    confirmed: bool = False  # the caller said "haan" to the read-back
