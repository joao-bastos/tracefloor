from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from api.main import create_app


@pytest.fixture
def client(database_url, tmp_path):
    return TestClient(create_app(database_url, tmp_path), raise_server_exceptions=False)


@pytest.fixture
def count_games(store):
    def count():
        with store.connect() as conn:
            return conn.execute("SELECT COUNT(*) AS total FROM app.games").fetchone()["total"]

    return count


def new_game(client, **body):
    response = client.post("/api/games", json={"level_id": "film_lot_defect", **body})
    assert response.status_code == 201
    return response.json()


def assert_error(response, status, code):
    assert response.status_code == status
    error = response.json()["error"]
    assert set(error) == {"code", "message", "details"}
    assert error["code"] == code


def test_levels(client):  # criterion 1
    response = client.get("/api/levels")
    assert response.status_code == 200
    first, *locked = response.json()
    assert first == {
        "level_id": "film_lot_defect",
        "available": True,
        "shifts": 6,
        "difficulty": 1,
    }
    assert [level["level_id"] for level in locked] == [
        "changeover_micro_stops",
        "dough_moisture",
        "external_power_outage",
        "inconclusive_data",
    ]
    for level in locked:
        assert (level["available"], level["shifts"], level["difficulty"]) == (False, None, None)


def test_locked_level(client, count_games):  # criterion 3
    before = count_games()
    response = client.post("/api/games", json={"level_id": "dough_moisture"})
    assert_error(response, 422, "level_not_available")
    assert count_games() == before


def test_new_game(client, count_games):  # criterion 2
    before = count_games()
    game = new_game(client)
    assert count_games() == before + 1
    assert (game["status"], game["day"], game["shift"]) == ("running", 1, None)
    assert game["open_incidents"] == []
    assert [line["line_id"] for line in game["lines"]] == ["L1", "L2"]
    assert [[s["status"] for s in line["stations"]] for line in game["lines"]] == [[None] * 3] * 2
    assert new_game(client, seed=7)["seed"] == 7


@pytest.mark.parametrize("seed", ["x", "7", 1.5, True, -1, 2**70])
def test_invalid_seed(client, seed):  # criteria 2, 13
    response = client.post("/api/games", json={"level_id": "film_lot_defect", "seed": seed})
    assert_error(response, 422, "invalid_request")


def test_unknown_level(client, count_games):  # criterion 3
    before = count_games()
    assert_error(client.post("/api/games", json={"level_id": "nope"}), 422, "level_not_found")
    assert count_games() == before


@pytest.mark.parametrize("game_id", ["abc", "0123456789ab", "ABCDEF012345", "0123456789ab%0A"])
def test_unknown_game(client, count_games, game_id):  # criterion 10
    before = count_games()
    assert_error(client.get(f"/api/games/{game_id}"), 404, "game_not_found")
    assert_error(client.post(f"/api/games/{game_id}/shifts"), 404, "game_not_found")
    assert count_games() == before


def test_path_traversal_is_not_found(client):  # criterion 10
    assert client.get("/api/games/..%2Fetc").status_code == 404


def test_shifts_until_the_end(client):  # criteria 8, 11
    game_id = new_game(client)["game_id"]
    states = [client.post(f"/api/games/{game_id}/shifts").json() for _ in range(6)]
    assert [(s["day"], s["shift"]) for s in states] == [
        (day, shift) for day in (1, 2) for shift in ("T1", "T2", "T3")
    ]
    assert states[3]["open_incidents"][0]["symptom"] == "jam_seal"
    assert client.get(f"/api/games/{game_id}").json() == states[-1]
    assert_error(client.post(f"/api/games/{game_id}/shifts"), 409, "game_finished")


def test_simultaneous_shifts(client):  # criterion 12
    game_id = new_game(client)["game_id"]
    with ThreadPoolExecutor(8) as pool:
        responses = list(pool.map(lambda _: client.post(f"/api/games/{game_id}/shifts"), range(8)))
    assert sorted(r.status_code for r in responses) == [200] * 6 + [409] * 2
    assert sorted(r.json()["shifts_run"] for r in responses if r.status_code == 200) == [
        1, 2, 3, 4, 5, 6,
    ]  # fmt: skip


def test_unknown_route_uses_the_error_shape(client):  # criterion 13
    assert_error(client.get("/api/nope"), 404, "not_found")


def test_unexpected_error_hides_the_details(client, monkeypatch):  # criterion 13
    def crash(*_):
        raise RuntimeError("secret path /Users/someone")

    monkeypatch.setattr("sim.store.GameStore.state", crash)
    response = client.get("/api/games/0123456789ab")
    assert_error(response, 500, "internal_error")
    assert "secret" not in response.text


def test_database_down():  # criterion 13
    client = TestClient(create_app("postgresql://nobody:secret@127.0.0.1:1/none"))
    response = client.get("/api/games/0123456789ab")
    assert_error(response, 503, "database_unavailable")
    assert "secret" not in response.text


def test_serves_the_web_app(database_url, tmp_path):
    (tmp_path / "index.html").write_text("the web app")
    client = TestClient(create_app(database_url, tmp_path))
    page = {"accept": "text/html"}
    assert client.get("/", headers=page).text == "the web app"
    assert client.get("/games/0123456789ab", headers=page).text == "the web app"
    assert_error(client.get("/api/nope"), 404, "not_found")
    assert client.get("/api/levels", headers=page).json()[0]["level_id"] == "film_lot_defect"
