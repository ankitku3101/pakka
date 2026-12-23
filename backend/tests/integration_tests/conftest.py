from collections.abc import Iterator

import psycopg
import pytest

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
