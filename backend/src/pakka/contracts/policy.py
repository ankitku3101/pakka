from pydantic import BaseModel


class Decision(BaseModel):
    allowed: bool
    reasons: list[str]  # one code per rule checked, e.g. "return_window_closed"
