from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

from pakka.contracts.policy import Decision, Proposal


class Understanding(BaseModel):
    """What the LLM read from the caller's latest message. It proposes; the gate decides."""

    intent: Literal["order_status", "return", "question", "other"] = Field(
        description='"order_status": where is my order or its status; '
        '"return": wants to return an item; "question": asks about the store\'s '
        "policies, shipping, payments or products, not about one order's status; "
        'anything else: "other"'
    )
    question: str | None = Field(
        default=None,
        description='For "question": the caller\'s question, rewritten to make sense '
        "on its own, in the caller's language",
    )
    order_number: str | None = Field(
        default=None, description="Order number the caller said, digits 0-9 only"
    )
    phone_last4: str | None = Field(
        default=None, description="Last 4 digits of the caller's phone, digits 0-9 only"
    )
    return_reason: str | None = Field(
        default=None, description="Why they want to return"
    )
    caller_said: Literal["haan", "naa"] | None = Field(
        default=None,
        description="Only if this message answers the agent's last yes/no question",
    )
    asked_for_human: bool = Field(
        default=False, description="Wants to talk to a person"
    )
    caller_angry: bool = Field(default=False, description="Clearly angry or abusive")
    unsure: bool = Field(
        default=False, description="You can't tell what the caller wants"
    )


class F1State(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    understanding: Understanding
    times_unsure: int
    verified_number: str | None  # set only by a successful get_order_status
    proposal: Proposal | None  # this turn's action, if any
    pending: Proposal | None  # read back to the caller, waiting for "haan"
    decision: Decision | None  # the gate's decision on this turn's proposal
    escalated: bool
    result: Any  # this turn's tool result, as JSON
