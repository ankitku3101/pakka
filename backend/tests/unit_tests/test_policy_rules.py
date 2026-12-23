from datetime import datetime

import pytest

from pakka.contracts.order import Fulfillment, Order
from pakka.contracts.policy import Decision
from pakka.policy.rules import IST, return_eligibility, strictest


def at(text: str) -> datetime:
    """An IST wall-clock time, e.g. "2026-12-01 23:30"."""
    return datetime.fromisoformat(text).replace(tzinfo=IST)


def order(*delivered: str | None) -> Order:
    return Order(
        id="gid://shopify/Order/1",
        number="1001",
        created_at=at("2026-11-28 10:00"),
        phone=None,
        financial_status="PAID",
        fulfillment_status="FULFILLED" if delivered else "UNFULFILLED",
        fulfillments=[
            Fulfillment(
                status="DELIVERED" if d else "IN_TRANSIT", delivered_at=d and at(d)
            )
            for d in delivered
        ],
        total_paise=49900,
    )


ALLOW = Decision(allowed=True, reasons=["a"])
DENY = Decision(allowed=False, reasons=["b"])


@pytest.mark.parametrize(
    ("decisions", "allowed"),
    [
        ((ALLOW,), True),
        ((ALLOW, ALLOW), True),
        ((ALLOW, DENY), False),
        ((DENY, ALLOW), False),
    ],
)
def test_strictest_rule_wins_and_keeps_every_reason(
    decisions: tuple[Decision, ...], allowed: bool
) -> None:
    combined = strictest(*decisions)
    assert combined.allowed is allowed
    assert combined.reasons == [r for d in decisions for r in d.reasons]


@pytest.mark.parametrize(
    ("delivered", "now", "allowed", "reason"),
    [
        ((), "2026-12-02 10:00", False, "not_delivered"),
        ((None,), "2026-12-02 10:00", False, "not_delivered"),
        (("2026-12-01 10:00",), "2026-12-01 10:05", True, "return_window_open"),
        # day 7 is the last day, whatever the hour; day 8 is closed from midnight IST
        (("2026-12-01 23:30",), "2026-12-08 23:59", True, "return_window_open"),
        (("2026-12-01 23:30",), "2026-12-09 00:00", False, "return_window_closed"),
        (("2026-12-01 00:00",), "2026-12-08 23:59", True, "return_window_open"),
        # the window runs from the last parcel's delivery
        (
            ("2026-11-20 10:00", "2026-12-01 10:00"),
            "2026-12-08 10:00",
            True,
            "return_window_open",
        ),
        # month and year boundaries
        (("2026-12-28 10:00",), "2027-01-04 10:00", True, "return_window_open"),
        (("2026-12-28 10:00",), "2027-01-05 10:00", False, "return_window_closed"),
    ],
)
def test_return_eligibility(
    delivered: tuple[str | None, ...], now: str, allowed: bool, reason: str
) -> None:
    decision = return_eligibility(order(*delivered), at(now))
    assert decision == Decision(allowed=allowed, reasons=[reason])


def test_return_window_counts_ist_days_not_utc() -> None:
    # delivered 2026-12-01 00:30 IST is still 2026-11-30 in UTC; IST day 8 must be closed
    o = order("2026-12-01 00:30")
    assert return_eligibility(o, at("2026-12-08 23:59")).allowed
    assert not return_eligibility(o, at("2026-12-09 00:00")).allowed


def test_naive_datetimes_are_rejected() -> None:
    with pytest.raises(ValueError):
        return_eligibility(order("2026-12-01 10:00"), datetime(2026, 12, 2))
