"""Pure policy rules. No LLM, no I/O: same inputs, same decision, every reason recorded."""

from datetime import date, datetime, timedelta, timezone

from pakka.contracts.order import Order
from pakka.contracts.policy import Decision

IST = timezone(timedelta(hours=5, minutes=30), "IST")  # fixed offset: India has no DST
RETURN_WINDOW_DAYS = 7  # IST calendar days after delivery


def ist_date(moment: datetime) -> date:
    if moment.tzinfo is None:
        raise ValueError("policy rules need timezone-aware datetimes")
    return moment.astimezone(IST).date()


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
    days = (ist_date(now) - ist_date(max(delivered))).days
    if days > RETURN_WINDOW_DAYS:
        return Decision(allowed=False, reasons=["return_window_closed"])
    return Decision(allowed=True, reasons=["return_window_open"])
