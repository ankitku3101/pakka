"""The policy gate's rules: plain code deciding whether a proposed action may run."""

from datetime import datetime

from pakka.contracts.order import Order
from pakka.contracts.policy import Decision, Proposal
from pakka.policy.rules import return_eligibility

# order writes: each needs a read-back and a confirming "haan" before it runs
WRITE_TOOLS = {"create_return_request", "update_address", "set_cod_outcome"}


def identity_check(proposal: Proposal, verified_number: str | None) -> Decision:
    """Every action on an order needs that order to be the one the caller verified."""
    if proposal.tool == "get_order_status":
        return Decision(allowed=True, reasons=["verifies_caller"])
    if proposal.tool == "escalate_to_human":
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
