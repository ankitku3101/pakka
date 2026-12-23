from typing import Literal

from pydantic import BaseModel

EscalationReason = Literal[
    "asked_for_human", "caller_angry", "unsure_twice", "out_of_policy"
]


class Decision(BaseModel):
    allowed: bool
    reasons: list[str]  # one code per rule checked, e.g. "return_window_closed"
