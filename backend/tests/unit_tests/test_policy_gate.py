from datetime import UTC, datetime
from typing import Any

import pytest

from pakka.contracts.order import Fulfillment, Order
from pakka.contracts.policy import Decision, Proposal
from pakka.policy.gate import identity_check, policy_checks

NOW = datetime(2026, 12, 20, 6, tzinfo=UTC)


def order(delivered_day: int) -> Order:
    return Order(
        id="gid://shopify/Order/1",
        number="1001",
        created_at=datetime(2026, 11, 1, tzinfo=UTC),
        phone=None,
        financial_status="PAID",
        fulfillment_status="FULFILLED",
        fulfillments=[
            Fulfillment(
                status="DELIVERED",
                delivered_at=datetime(2026, 12, delivered_day, 6, tzinfo=UTC),
            )
        ],
        total_paise=49900,
    )


def proposal(tool: str, **args: Any) -> Proposal:
    return Proposal(tool=tool, args=args)


@pytest.mark.parametrize(
    ("p", "verified", "expected"),
    [
        (proposal("get_order_status", number="1001"), None, (True, "verifies_caller")),
        (proposal("escalate_to_human"), None, (True, "no_order_involved")),
        (
            proposal("create_return_request", number="1001"),
            "1001",
            (True, "caller_verified"),
        ),
        (
            proposal("create_return_request", number="1001"),
            None,
            (False, "caller_not_verified"),
        ),
        # verified one order, acting on another
        (
            proposal("create_return_request", number="1002"),
            "1001",
            (False, "caller_not_verified"),
        ),
        (proposal("create_return_request"), "1001", (False, "caller_not_verified")),
        # a policy question touches no order
        (proposal("search_knowledge"), None, (True, "no_order_involved")),
    ],
)
def test_identity_check(
    p: Proposal, verified: str | None, expected: tuple[bool, str]
) -> None:
    allowed, reason = expected
    assert identity_check(p, verified) == Decision(allowed=allowed, reasons=[reason])


@pytest.mark.parametrize(
    ("delivered_day", "allowed", "reason"),
    [(15, True, "return_window_open"), (1, False, "return_window_closed")],
)
def test_return_proposal_runs_the_return_rule(
    delivered_day: int, allowed: bool, reason: str
) -> None:
    p = proposal("create_return_request", number="1001")
    assert policy_checks(p, order(delivered_day), NOW) == [
        Decision(allowed=allowed, reasons=[reason])
    ]


def test_return_proposal_for_a_missing_order_is_denied() -> None:
    p = proposal("create_return_request", number="1001")
    assert policy_checks(p, None, NOW) == [
        Decision(allowed=False, reasons=["order_not_found"])
    ]


def test_reads_have_no_store_policy() -> None:
    assert policy_checks(proposal("get_order_status", number="1001"), None, NOW) == []
