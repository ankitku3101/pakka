"""The one way to run a tool: validate its arguments, run it, log it to tool_calls.

Only the gate-approved execute node calls run_tool; the LLM never does.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb
from pydantic import BaseModel

from pakka.contracts.tools import (
    CodOutcomeArgs,
    EscalateArgs,
    GetOrderStatusArgs,
    OrderNumberArgs,
    QuestionArgs,
    ReturnRequestArgs,
    UpdateAddressArgs,
)
from pakka.stores.orders import OrderStore
from pakka.tools import knowledge, orders, tickets


@dataclass(frozen=True)
class ToolContext:
    """conn: autocommit or in a transaction; DB tools write inside their own savepoint."""

    store: OrderStore
    conn: psycopg.Connection
    call_id: UUID
    embed_query: Callable[[str], list[float]]  # for search_knowledge
    now: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))


Tool = Callable[[ToolContext, Any], BaseModel | None]

TOOLS: dict[str, tuple[type[BaseModel], Tool]] = {
    "get_order_status": (
        GetOrderStatusArgs,
        lambda ctx, args: orders.get_order_status(ctx.store, args),
    ),
    "check_return_eligibility": (
        OrderNumberArgs,
        lambda ctx, args: orders.check_return_eligibility(ctx.store, args, ctx.now()),
    ),
    "create_return_request": (
        ReturnRequestArgs,
        lambda ctx, args: orders.create_return_request(ctx.store, args),
    ),
    "update_address": (
        UpdateAddressArgs,
        lambda ctx, args: orders.update_address(ctx.store, args),
    ),
    "set_cod_outcome": (
        CodOutcomeArgs,
        lambda ctx, args: orders.set_cod_outcome(ctx.store, args),
    ),
    "search_knowledge": (
        QuestionArgs,
        lambda ctx, args: knowledge.search_knowledge(ctx.conn, ctx.embed_query, args),
    ),
    "escalate_to_human": (
        EscalateArgs,
        lambda ctx, args: tickets.escalate_to_human(ctx.conn, ctx.call_id, args),
    ),
}


def run_tool(ctx: ToolContext, name: str, args: dict[str, Any]) -> BaseModel | None:
    """Raises on bad arguments or a failed tool; every call is logged either way."""
    result: BaseModel | None = None
    error = None
    try:
        model, tool = TOOLS[name]
        result = tool(ctx, model.model_validate(args))
        return result
    except Exception as e:
        error = f"{type(e).__name__}: {e}"
        raise
    finally:
        ctx.conn.execute(
            "INSERT INTO tool_calls (call_id, name, args, result, error)"
            " VALUES (%s, %s, %s, %s, %s)",
            (
                ctx.call_id,
                name,
                Jsonb(args),
                Jsonb(result.model_dump(mode="json")) if result else None,
                error,
            ),
        )
