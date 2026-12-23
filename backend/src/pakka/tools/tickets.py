from uuid import UUID

import psycopg

from pakka.contracts.tools import EscalateArgs, Ticket


def escalate_to_human(
    conn: psycopg.Connection, call_id: UUID, args: EscalateArgs
) -> Ticket:
    # own savepoint: a failed insert must not abort the caller's transaction (and its log row)
    with conn.transaction():
        row = conn.execute(
            "INSERT INTO tickets (call_id, reason, summary)"
            " VALUES (%s, %s, %s) RETURNING id",
            (call_id, args.reason, args.summary),
        ).fetchone()
    assert row is not None  # INSERT ... RETURNING always returns the row
    return Ticket(id=row[0])
