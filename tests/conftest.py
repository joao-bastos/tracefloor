import psycopg
import pytest

from sim.store import GameStore
from tests.database import temporary_database


@pytest.fixture(scope="session")
def database_url():
    try:
        with temporary_database() as url:
            yield url
    except psycopg.OperationalError as error:
        pytest.exit(f"No local database. Run: supabase db start\n{error}", returncode=1)


@pytest.fixture
def store(database_url):
    return GameStore(database_url)
