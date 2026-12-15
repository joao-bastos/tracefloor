import pytest

from sim.store import GameStore


@pytest.fixture
def store(tmp_path):
    return GameStore(tmp_path)
