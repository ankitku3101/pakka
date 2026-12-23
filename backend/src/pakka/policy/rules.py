"""Pure policy rules. No LLM, no I/O: same inputs, same decision, every reason recorded."""

from datetime import datetime, timedelta, timezone

from pakka.contracts.order import Order
from pakka.contracts.policy import Decision, EscalationReason

IST = timezone(timedelta(hours=5, minutes=30), "IST")  # fixed offset: India has no DST
RETURN_WINDOW_DAYS = 7  # IST calendar days after delivery
CALLING_HOURS = (9, 21)  # outbound calls from 9:00 up to, not including, 21:00 IST
MAX_RETRIES = 2  # extra attempts after an unanswered first call
UNSURE_LIMIT = 2  # escalate once the agent has been unsure this many times in a call


def in_ist(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        raise ValueError("policy rules need timezone-aware datetimes")
    return moment.astimezone(IST)


def strictest(first: Decision, *rest: Decision) -> Decision:
    """Allowed only if every rule allows; keeps every rule's reasons.

    Takes at least one decision, so an empty rule list can never mean "allowed".
    """
    decisions = (first, *rest)
    return Decision(
        allowed=all(d.allowed for d in decisions),
        reasons=[r for d in decisions for r in d.reasons],
    )


def return_eligibility(order: Order, now: datetime) -> Decision:
    delivered = [f.delivered_at for f in order.fulfillments if f.delivered_at]
    if not delivered:
        return Decision(allowed=False, reasons=["not_delivered"])
    # the window runs from the last parcel's delivery
    days = (in_ist(now).date() - in_ist(max(delivered)).date()).days
    if days > RETURN_WINDOW_DAYS:
        return Decision(allowed=False, reasons=["return_window_closed"])
    return Decision(allowed=True, reasons=["return_window_open"])


def calling_hours(now: datetime) -> Decision:
    start, end = CALLING_HOURS
    if start <= in_ist(now).hour < end:
        return Decision(allowed=True, reasons=["within_calling_hours"])
    return Decision(allowed=False, reasons=["outside_calling_hours"])


def retry(attempts_made: int) -> Decision:
    """May we call again after `attempts_made` unanswered calls (the first one included)?"""
    if attempts_made > MAX_RETRIES:
        return Decision(allowed=False, reasons=["no_retries_left"])
    return Decision(allowed=True, reasons=["retries_left"])


def agent_may_continue(
    *, asked_for_human: bool, caller_angry: bool, times_unsure: int, out_of_policy: bool
) -> Decision:
    """Denied means hand the call to a human, with every trigger that fired as a reason."""
    triggers: dict[EscalationReason, bool] = {
        "asked_for_human": asked_for_human,
        "caller_angry": caller_angry,
        "unsure_twice": times_unsure >= UNSURE_LIMIT,
        "out_of_policy": out_of_policy,
    }
    fired = [reason for reason, hit in triggers.items() if hit]
    return Decision(allowed=not fired, reasons=fired or ["no_escalation_trigger"])
