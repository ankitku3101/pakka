"""The policy gate: plain code deciding whether a proposed action may run. No LLM here."""

from datetime import datetime
from typing import Any

from langchain_core.messages import HumanMessage
from langgraph.runtime import Runtime

from pakka.contracts.order import Order
from pakka.contracts.policy import Decision, Proposal
from pakka.graphs.f1_order_help.state import F1State
from pakka.policy.rules import agent_may_continue, return_eligibility, strictest
from pakka.tools.run import ToolContext

# order writes: each needs a read-back and a confirming "haan" before it runs
WRITE_TOOLS = {"create_return_request", "update_address", "set_cod_outcome"}


def identity_check(proposal: Proposal, verified_number: str | None) -> Decision:
    """Every action on an order needs that order to be the one the caller verified."""
    if proposal.tool == "get_order_status":
        return Decision(allowed=True, reasons=["verifies_caller"])
    if proposal.tool in ("escalate_to_human", "search_knowledge"):
        return Decision(allowed=True, reasons=["no_order_involved"])
    if verified_number is not None and proposal.args.get("number") == verified_number:
        return Decision(allowed=True, reasons=["caller_verified"])
    return Decision(allowed=False, reasons=["caller_not_verified"])


def policy_checks(
    proposal: Proposal, order: Order | None, now: datetime
) -> list[Decision]:
    """Store-policy rules for the action; a denial here means the request is out of policy."""
    if proposal.tool == "create_return_request":
        if order is None:
            return [Decision(allowed=False, reasons=["order_not_found"])]
        return [return_eligibility(order, now)]
    return []


def record(ctx: ToolContext, action: str, decision: Decision) -> None:
    with ctx.conn.transaction():  # own savepoint, like the tools
        ctx.conn.execute(
            "INSERT INTO policy_decisions (call_id, action, allowed, reasons)"
            " VALUES (%s, %s, %s, %s)",
            (ctx.call_id, action, decision.allowed, decision.reasons),
        )


def escalation_summary(state: F1State) -> str:
    said = [m.text for m in state["messages"] if isinstance(m, HumanMessage)][-5:]
    order = state.get("verified_number") or "not verified"
    return f"Order: {order}. Caller said: " + " | ".join(said)


def gate(state: F1State, runtime: Runtime[ToolContext]) -> dict[str, Any]:
    """Decides this turn's proposal, records why, and escalates when a trigger fires."""
    ctx = runtime.context
    proposal = state.get("proposal")
    decision = None
    out_of_policy = False
    if proposal is not None:
        checks = [identity_check(proposal, state.get("verified_number"))]
        policy: list[Decision] = []
        if checks[0].allowed:
            try:
                needs_order = proposal.tool in WRITE_TOOLS
                number = proposal.args["number"] if needs_order else None
                order = ctx.store.get_order(number) if number is not None else None
                policy = policy_checks(proposal, order, ctx.now())
            except Exception:  # noqa: BLE001 - a store outage refuses; it never ends the call
                checks.append(Decision(allowed=False, reasons=["order_lookup_failed"]))
        decision = strictest(*checks, *policy)
        out_of_policy = not all(d.allowed for d in policy)
        record(ctx, proposal.tool, decision)
    if state.get("escalated"):  # one ticket per call
        return {"decision": decision}
    understood = state["understanding"]
    keep_going = agent_may_continue(
        asked_for_human=understood.asked_for_human,
        caller_angry=understood.caller_angry,
        times_unsure=state.get("times_unsure", 0),
        out_of_policy=out_of_policy,
    )
    if keep_going.allowed:
        return {"decision": decision}
    record(ctx, "agent_may_continue", keep_going)
    if decision is None or decision.allowed:
        # the allowed action won't run: tell the reply about the hand-off, not an approval
        decision = keep_going
    reason = keep_going.reasons[0]
    summary = escalation_summary(state)[:2000]
    escalate = Proposal(
        tool="escalate_to_human", args={"reason": reason, "summary": summary}
    )
    return {"decision": decision, "proposal": escalate}


def after_gate(state: F1State) -> str:
    proposal = state.get("proposal")
    decision = state.get("decision")
    if proposal is None:
        return "respond"
    if proposal.tool == "escalate_to_human":
        return "execute"
    if decision is None or not decision.allowed:
        return "respond"
    if proposal.tool in WRITE_TOOLS and not proposal.confirmed:
        return "confirm"
    return "execute"
