"""Apply new SQL files in db/migrations/ in name order. Run: python -m pakka.db.migrate"""

from pathlib import Path

import psycopg

from pakka.settings import DbSettings

MIGRATIONS = Path(__file__).parent / "migrations"


def migrate(conn: psycopg.Connection) -> list[str]:
    """Apply each not-yet-applied migration in its own transaction. Returns the names applied."""
    # shortcut: no lock against two migrators at once; the release step runs it once (PLAN 8.1)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations"
        " (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
    )
    done = {name for (name,) in conn.execute("SELECT name FROM schema_migrations")}
    applied = []
    for path in sorted(MIGRATIONS.glob("*.sql")):
        if path.name in done:
            continue
        with conn.transaction():
            conn.execute(path.read_bytes())
            conn.execute(
                "INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,)
            )
        applied.append(path.name)
    return applied


def main() -> None:
    with psycopg.connect(DbSettings().database_url, autocommit=True) as conn:
        applied = migrate(conn)
    print("\n".join(f"applied {name}" for name in applied) or "up to date", flush=True)


if __name__ == "__main__":
    main()
