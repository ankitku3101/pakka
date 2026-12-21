from collections.abc import Iterator
from decimal import Decimal
from typing import Any
from uuid import UUID

import psycopg
import pytest
from psycopg import sql
from psycopg.types.json import Jsonb

from pakka.db.migrate import migrate
from pakka.settings import DbSettings


@pytest.fixture(scope="module")
def db() -> Iterator[psycopg.Connection]:
    try:
        conn = psycopg.connect(DbSettings().database_url, autocommit=True)
    except psycopg.OperationalError as e:
        pytest.fail(
            f"Postgres not reachable: {e}\n"
            "Start it: docker compose -f infra/docker-compose.yml up -d db"
        )
    with conn:
        migrate(conn)
        assert migrate(conn) == [], "a second run must skip applied migrations"
        yield conn


@pytest.fixture
def tx(db: psycopg.Connection) -> Iterator[psycopg.Connection]:
    """A transaction that is always rolled back, so tests leave no rows behind."""
    with db.transaction(force_rollback=True):
        yield db


def insert_call(conn: psycopg.Connection) -> UUID:
    row = conn.execute(
        "INSERT INTO calls (flow) VALUES ('f1_order_help') RETURNING id"
    ).fetchone()
    assert row is not None and isinstance(row[0], UUID)
    return row[0]


# One row per table, as the Python values psycopg reads back (dicts go in as jsonb).
ROWS: dict[str, dict[str, Any]] = {
    "turns": {"idx": 0, "role": "caller", "text": "mera order kahan hai"},
    "tool_calls": {"name": "get_order_status", "args": {"order": "1001"}},
    "policy_decisions": {
        "action": "create_return",
        "allowed": False,
        "reasons": ["window over"],
    },
    "tickets": {"reason": "asked_for_human", "summary": "Caller wants a human"},
    "jobs": {"kind": "cod_confirm", "payload": {"order": "1001"}},
    "payments": {
        "order_id": "1001",
        "razorpay_link_id": "plink_test_1",
        "amount_paise": 49900,
        "status": "created",
    },
    "costs": {
        "item": "llm_tokens",
        "quantity": Decimal(1200),
        "cost_inr": Decimal("0.018"),
    },
}


def test_calls_write_and_read(tx: psycopg.Connection) -> None:
    call_id = insert_call(tx)
    assert tx.execute(
        "SELECT flow FROM calls WHERE id = %s", (call_id,)
    ).fetchone() == ("f1_order_help",)


@pytest.mark.parametrize("table", ROWS)
def test_write_and_read(tx: psycopg.Connection, table: str) -> None:
    values = dict(ROWS[table])
    if table != "jobs":  # every table but jobs belongs to a call
        values["call_id"] = insert_call(tx)
    cols = sql.SQL(", ").join(map(sql.Identifier, values))
    row = tx.execute(
        sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING id").format(
            sql.Identifier(table),
            cols,
            sql.SQL(", ").join(sql.Placeholder() * len(values)),
        ),
        [Jsonb(v) if isinstance(v, dict) else v for v in values.values()],
    ).fetchone()
    assert row is not None
    got = tx.execute(
        sql.SQL("SELECT {} FROM {} WHERE id = %s").format(cols, sql.Identifier(table)),
        (row[0],),
    ).fetchone()
    assert got == tuple(values.values())
