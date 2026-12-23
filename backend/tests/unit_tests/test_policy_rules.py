from datetime import UTC, datetime

import pytest

from pakka.contracts.order import Fulfillment, Order
from pakka.contracts.policy import Decision
from pakka.policy.rules import (
    IST,
    agent_may_continue,
    calling_hours,
    retry,
    return_eligibility,
    strictest,
)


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
        # one parcel delivered, one still in transit: the window runs from the delivered one
        (("2026-12-01 10:00", None), "2026-12-08 10:00", True, "return_window_open"),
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


@pytest.mark.parametrize(
    ("now", "allowed"),
    [
        ("2026-12-01 08:59:59", False),
        ("2026-12-01 09:00", True),
        ("2026-12-01 14:00", True),
        ("2026-12-01 20:59:59", True),
        ("2026-12-01 21:00", False),
        ("2026-12-01 00:00", False),
    ],
)
def test_calling_hours(now: str, allowed: bool) -> None:
    reason = "within_calling_hours" if allowed else "outside_calling_hours"
    assert calling_hours(at(now)) == Decision(allowed=allowed, reasons=[reason])


def test_calling_hours_use_ist_not_utc() -> None:
    # 04:00 UTC is 09:30 IST; 16:00 UTC is 21:30 IST
    assert calling_hours(datetime(2026, 12, 1, 4, tzinfo=UTC)).allowed
    assert not calling_hours(datetime(2026, 12, 1, 16, tzinfo=UTC)).allowed


@pytest.mark.parametrize(
    ("attempts_made", "allowed"), [(0, True), (1, True), (2, True), (3, False)]
)
def test_retry_allows_two_retries_after_the_first_call(
    attempts_made: int, allowed: bool
) -> None:
    reason = "retries_left" if allowed else "no_retries_left"
    assert retry(attempts_made) == Decision(allowed=allowed, reasons=[reason])


@pytest.mark.parametrize(
    ("asked_for_human", "caller_angry", "times_unsure", "out_of_policy", "expected"),
    [
        (False, False, 0, False, ["no_escalation_trigger"]),
        (False, False, 1, False, ["no_escalation_trigger"]),
        (True, False, 0, False, ["asked_for_human"]),
        (False, True, 0, False, ["caller_angry"]),
        (False, False, 2, False, ["unsure_twice"]),
        (False, False, 3, False, ["unsure_twice"]),
        (False, False, 0, True, ["out_of_policy"]),
        (
            True,
            True,
            2,
            True,
            ["asked_for_human", "caller_angry", "unsure_twice", "out_of_policy"],
        ),
    ],
)
def test_agent_may_continue_unless_an_escalation_trigger_fires(
    asked_for_human: bool,
    caller_angry: bool,
    times_unsure: int,
    out_of_policy: bool,
    expected: list[str],
) -> None:
    decision = agent_may_continue(
        asked_for_human=asked_for_human,
        caller_angry=caller_angry,
        times_unsure=times_unsure,
        out_of_policy=out_of_policy,
    )
    assert decision == Decision(
        allowed=expected == ["no_escalation_trigger"], reasons=expected
    )
