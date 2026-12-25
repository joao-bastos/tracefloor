"""Criteria 31-32: Read-only MES visibility queries for T2 Station Detail and T4 Lot Trace."""

import pytest
from fastapi.testclient import TestClient

from api.main import create_app


@pytest.fixture
def client(database_url, tmp_path):
    return TestClient(create_app(database_url, tmp_path), raise_server_exceptions=False)


def test_station_detail_before_and_after_shifts(client: TestClient) -> None:
    """Criterion 31: before tick 1 returns empty metrics/history; after shifts returns live metrics,
    active order, 4 active lots, shift downtime events (including operator classification), and
    up to 10 shifts of history in descending order."""
    game_id = client.post("/api/games", json={"level_id": "film_lot_defect", "seed": 42}).json()[
        "game_id"
    ]

    # Before tick 1
    r0 = client.get(f"/api/games/{game_id}/stations/L1-FLOW")
    assert r0.status_code == 200
    d0 = r0.json()
    assert d0["station_id"] == "L1-FLOW"
    assert d0["line_id"] == "L1"
    assert d0["kind"] == "flowpack"
    assert d0["status"] is None
    assert d0["live_status"] is None
    assert d0["downtime_events"] == []
    assert d0["history"] == []
    assert d0["active_order"] is not None
    assert len(d0["active_lots"]) == 4
    assert {a["material"] for a in d0["active_lots"]} == {"DOUGH", "FILL", "FILM", "BOX"}

    # Advance 4 shifts to trigger film_lot_defect on D002-T1
    for _ in range(4):
        assert client.post(f"/api/games/{game_id}/shifts").status_code == 200

    r4 = client.get(f"/api/games/{game_id}/stations/L1-FLOW")
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["status"] == "stopped"
    assert d4["current_shift_id"] == "D002-T1"
    assert d4["oee"] is not None
    assert d4["availability"] is not None
    assert d4["performance"] is not None
    assert d4["quality"] is not None
    assert d4["produced"] > 0
    assert len(d4["downtime_events"]) > 0
    jam = next(ev for ev in d4["downtime_events"] if ev["symptom"] == "jam_seal")

    # Classify the downtime event and verify station detail exposes operator_reason + note
    classified = client.patch(
        f"/api/games/{game_id}/downtime/{jam['event_id']}",
        json={"operator_reason": "material_defect", "operator_note": "Bad film roll"},
    )
    assert classified.status_code == 200

    r4b = client.get(f"/api/games/{game_id}/stations/L1-FLOW").json()
    jam_after = next(ev for ev in r4b["downtime_events"] if ev["event_id"] == jam["event_id"])
    assert jam_after["operator_reason"] == "material_defect"
    assert jam_after["operator_note"] == "Bad film roll"
    assert jam_after["symptom"] == "jam_seal"

    # History in descending order (4 shifts)
    assert [h["shift_id"] for h in r4b["history"]] == ["D002-T1", "D001-T3", "D001-T2", "D001-T1"]

    # Errors: unknown station, unknown game
    missing_st = client.get(f"/api/games/{game_id}/stations/L9-FLOW")
    assert missing_st.status_code == 404
    assert missing_st.json()["error"]["code"] == "station_not_found"

    missing_game = client.get("/api/games/nonexistent/stations/L1-FLOW")
    assert missing_game.status_code == 404
    assert missing_game.json()["error"]["code"] == "game_not_found"


def test_station_detail_history_capped_at_10_shifts(client: TestClient) -> None:
    """Criterion 31: history returns at most the last 10 shifts in descending order."""
    game_id = client.post("/api/games", json={"level_id": "sandbox", "seed": 7}).json()["game_id"]
    for _ in range(12):
        assert client.post(f"/api/games/{game_id}/shifts").status_code == 200

    detail = client.get(f"/api/games/{game_id}/stations/L1-FORM").json()
    assert len(detail["history"]) == 10
    assert detail["history"][0]["shift_id"] == "D004-T3"
    assert detail["history"][-1]["shift_id"] == "D001-T3"


def test_lot_trace_film_lot_defect_and_unconsumed_lot(client: TestClient) -> None:
    """Criterion 32: LOT-FILM-0042 trace returns L1 & L2 consumptions on D002-T1, jam_seal
    downtime events on L1-FLOW & L2-FLOW, and INC-0001; unconsumed lot returns empty lists."""
    game_id = client.post("/api/games", json={"level_id": "film_lot_defect", "seed": 42}).json()[
        "game_id"
    ]

    # Receive a fresh lot that is never consumed
    fresh = client.post(f"/api/games/{game_id}/lots", json={"material": "BOX", "quantity": 500})
    assert fresh.status_code == 201
    fresh_lot_id = fresh.json()["lot_id"]

    for _ in range(4):
        assert client.post(f"/api/games/{game_id}/shifts").status_code == 200

    # Defective film lot trace
    r = client.get(f"/api/games/{game_id}/lots/LOT-FILM-0042/trace")
    assert r.status_code == 200
    trace = r.json()
    assert trace["lot"]["lot_id"] == "LOT-FILM-0042"
    assert trace["lot"]["material"] == "FILM"
    assert trace["lot"]["status"] == "consumed"

    consumed_lines = {c["line_id"] for c in trace["consumptions"]}
    consumed_shifts = {c["shift_id"] for c in trace["consumptions"]}
    assert consumed_lines == {"L1", "L2"}
    assert consumed_shifts == {"D002-T1"}
    assert all(c["quantity"] > 0 and c["order_produced"] > 0 for c in trace["consumptions"])

    jam_stations = {
        ev["station_id"] for ev in trace["related_downtime"] if ev["symptom"] == "jam_seal"
    }
    assert jam_stations == {"L1-FLOW", "L2-FLOW"}

    inc_ids = [inc["incident_id"] for inc in trace["related_incidents"]]
    assert "INC-0001" in inc_ids

    # Never-consumed lot
    empty_r = client.get(f"/api/games/{game_id}/lots/{fresh_lot_id}/trace")
    assert empty_r.status_code == 200
    empty_trace = empty_r.json()
    assert empty_trace["lot"]["lot_id"] == fresh_lot_id
    assert empty_trace["consumptions"] == []
    assert empty_trace["related_downtime"] == []
    assert empty_trace["related_incidents"] == []

    # 404 cases
    missing = client.get(f"/api/games/{game_id}/lots/LOT-FILM-9999/trace")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "lot_not_found"

    missing_game = client.get("/api/games/no-such-game/lots/LOT-FILM-0042/trace")
    assert missing_game.status_code == 404
    assert missing_game.json()["error"]["code"] == "game_not_found"
