from datetime import UTC, datetime
from typing import Any

import psycopg
import pytest
from pydantic import ValidationError

from pakka.contracts.order import Order
from pakka.contracts.tools import OrderStatus, Ticket
from pakka.knowledge.index import EMBED_DIM
from pakka.stores.orders import LocalOrderStore
from pakka.tools.run import TOOLS, ToolContext, run_tool

ORDER = Order(
    id="gid://shopify/Order/1",
    number="1001",
    created_at=datetime(2026, 11, 28, tzinfo=UTC),
    phone="+919000001234",
    financial_status="PAID",
    fulfillment_status="UNFULFILLED",
    total_paise=49900,
)


@pytest.fixture
def ctx(tx: psycopg.Connection) -> ToolContext:
    row = tx.execute(
        "INSERT INTO calls (flow) VALUES ('f1_order_help') RETURNING id"
    ).fetchone()
    assert row is not None
    return ToolContext(
        store=LocalOrderStore([ORDER]),
        conn=tx,
        call_id=row[0],
        embed_query=lambda q: [0.0] * EMBED_DIM,  # no tool here searches
    )


def logged(ctx: ToolContext) -> list[tuple[Any, ...]]:
    return ctx.conn.execute(
        "SELECT name, args, result, error FROM tool_calls WHERE call_id = %s ORDER BY id",
        (ctx.call_id,),
    ).fetchall()


def test_every_tool_is_registered() -> None:
    assert set(TOOLS) == {
        "get_order_status",
        "check_return_eligibility",
        "create_return_request",
        "search_knowledge",
        "update_address",
        "set_cod_outcome",
        "escalate_to_human",
    }


def test_successful_call_is_logged(ctx: ToolContext) -> None:
    args = {"number": "1001", "phone_last4": "1234"}
    result = run_tool(ctx, "get_order_status", args)
    assert isinstance(result, OrderStatus)
    [(name, logged_args, logged_result, error)] = logged(ctx)
    assert (name, logged_args, error) == ("get_order_status", args, None)
    assert logged_result == result.model_dump(mode="json")


def test_no_result_is_logged_as_null(ctx: ToolContext) -> None:
    assert (
        run_tool(ctx, "get_order_status", {"number": "1001", "phone_last4": "0000"})
        is None
    )
    assert logged(ctx) == [
        ("get_order_status", {"number": "1001", "phone_last4": "0000"}, None, None)
    ]


@pytest.mark.parametrize(
    ("name", "args", "error"),
    [
        ("set_cod_outcome", {"number": "1001", "outcome": "maybe"}, ValidationError),
        ("create_return_request", {"number": "9999", "reason": "x"}, LookupError),
        ("delete_order", {"number": "1001"}, KeyError),
    ],
)
def test_failed_call_is_logged_and_raised(
    ctx: ToolContext, name: str, args: dict[str, str], error: type[Exception]
) -> None:
    with pytest.raises(error):
        run_tool(ctx, name, args)
    [(logged_name, logged_args, result, logged_error)] = logged(ctx)
    assert (logged_name, logged_args, result) == (name, args, None)
    assert logged_error.startswith(error.__name__)


def test_escalate_to_human_opens_a_ticket(ctx: ToolContext) -> None:
    ticket = run_tool(
        ctx,
        "escalate_to_human",
        {"reason": "asked_for_human", "summary": "Caller wants a refund for #1001"},
    )
    assert isinstance(ticket, Ticket)
    row = ctx.conn.execute(
        "SELECT call_id, reason, summary, status FROM tickets WHERE id = %s",
        (ticket.id,),
    ).fetchone()
    assert row == (
        ctx.call_id,
        "asked_for_human",
        "Caller wants a refund for #1001",
        "open",
    )
