"""A throwaway database for tests, next to the local one, so tests never touch your games.

Run as a module it serves the API on a throwaway database, for the browser tests:
    python -m tests.database 8123
"""

import os
import secrets
import signal
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.conninfo import make_conninfo

LOCAL_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:54422/postgres"
)
MIGRATIONS = Path(__file__).parent.parent / "supabase" / "migrations"


@contextmanager
def temporary_database() -> Iterator[str]:
    name = f"tracefloor_test_{secrets.token_hex(4)}"
    with psycopg.connect(LOCAL_URL, autocommit=True, connect_timeout=5) as admin:
        admin.execute(f"CREATE DATABASE {name}")
    try:
        url = make_conninfo(LOCAL_URL, dbname=name)
        with psycopg.connect(url) as conn:
            for migration in sorted(MIGRATIONS.glob("*.sql")):
                conn.execute(migration.read_text())
        yield url
    finally:
        with psycopg.connect(LOCAL_URL, autocommit=True) as admin:
            admin.execute(f"DROP DATABASE {name} WITH (FORCE)")


if __name__ == "__main__":
    import uvicorn

    from api.main import create_app

    # Uvicorn re-raises SIGTERM after it stops; leave normally so the database is dropped.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    with temporary_database() as database_url:
        uvicorn.run(create_app(database_url), port=int(sys.argv[1]))
