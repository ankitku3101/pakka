import json
from typing import Any

from langchain_core.messages import AIMessage
from langgraph.runtime import Runtime

from pakka.contracts.policy import Proposal
from pakka.graphs.f1_order_help.brain import Brain
from pakka.graphs.f1_order_help.prompts import READ_BACK, REPLY, SAFE_REPLY
from pakka.graphs.f1_order_help.state import F1State
from pakka.policy.grounding import ungrounded_numbers
from pakka.tools.run import ToolContext, run_tool


def understand(state: F1State, brain: Brain) -> dict[str, Any]:
    understood = brain.understand(state["messages"])
    return {
        "understanding": understood,
        "times_unsure": state.get("times_unsure", 0) + int(understood.unsure),
        "decision": None,
        "result": None,
    }


def propose(state: F1State) -> dict[str, Any]:
    """Turns what the LLM understood into one proposed action, or none."""
    understood = state["understanding"]
    pending = state.get("pending")
    if pending is not None and understood.caller_said == "haan":
        return {"proposal": pending.model_copy(update={"confirmed": True})}
    proposal = None
    if (
        understood.intent == "order_status"
        and understood.order_number
        and understood.phone_last4
    ):
        proposal = Proposal(
            tool="get_order_status",
            args={
                "number": understood.order_number,
                "phone_last4": understood.phone_last4,
            },
        )
    elif understood.intent == "return":
        proposal = Proposal(
            tool="create_return_request",
            args={
                # a number the caller names wins, so the gate checks it against the verified one
                "number": understood.order_number or state.get("verified_number") or "",
                "reason": understood.return_reason or "not given",
            },
        )
    elif understood.intent == "question":
        # the latest message is the caller's: a fallback if the LLM left the field empty
        question = understood.question or state["messages"][-1].text
        proposal = Proposal(tool="search_knowledge", args={"question": question})
    # anything but "haan" drops a pending read-back: a later "haan" never runs a stale action
    return {"proposal": proposal, "pending": None}


def confirm(state: F1State) -> dict[str, Any]:
    proposal = state["proposal"]
    assert proposal is not None  # after_gate routes here only with a proposal
    read_back = READ_BACK[proposal.tool].format(**proposal.args)
    return {"pending": proposal, "messages": [AIMessage(read_back)]}


def execute(state: F1State, runtime: Runtime[ToolContext]) -> dict[str, Any]:
    proposal = state["proposal"]
    assert proposal is not None  # after_gate routes here only with a proposal
    update: dict[str, Any] = {"pending": None}
    try:
        result = run_tool(runtime.context, proposal.tool, proposal.args)
    except Exception:  # noqa: BLE001 - run_tool logged it; the caller hears a fallback
        return update | {"result": {"error": "tool_failed"}}
    if proposal.tool == "escalate_to_human":
        update["escalated"] = (
            True  # only once the ticket exists, so a failed one is retried
        )
    if proposal.tool == "get_order_status" and result is not None:
        update["verified_number"] = proposal.args["number"]
    return update | {"result": result.model_dump(mode="json") if result else None}


def respond(state: F1State, brain: Brain) -> dict[str, Any]:
    proposal = state.get("proposal")
    decision = state.get("decision")
    facts = {
        "verified_order": state.get("verified_number"),
        "action": proposal.tool if proposal else None,
        # so "order 1005 nahi mila" passes the grounding check; the phone digits stay out
        "asked_order": proposal.args.get("number") if proposal else None,
        "decision": decision.model_dump() if decision else None,
        "result": state.get("result"),
    }
    # ensure_ascii=False: an escaped en dash ("1\u20132 days") would read as the numbers 1 and 20132
    facts_json = json.dumps(facts, ensure_ascii=False)
    given = REPLY.format(facts=facts_json)
    for _ in range(2):  # the first try, then one regeneration
        reply = brain.reply(state["messages"], facts_json)
        if not ungrounded_numbers(reply, given):
            break
    else:
        reply = SAFE_REPLY
    return {"messages": [AIMessage(reply)]}
