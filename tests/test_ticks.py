"""S1 tests: 15-minute tick engine, 24h sandbox, live_status and concurrency (criteria 1-10)."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from sim.engine import run_shift, run_ticks
from sim.rules import clock_time, station_live_status
from sim.store import GameStore
from tests.test_engine import mes_digest


@pytest.fixture
def client(database_url, tmp_path):
    return TestClient(create_app(database_url, tmp_path), raise_server_exceptions=False)


def assert_error(response, status, code):
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_clock_time_and_live_status_pure_rules():  # criteria 2, 6
    assert clock_time(None, 0) == "06:00"
    assert clock_time("T1", 15) == "06:15"
    assert clock_time("T1", 450) == "13:30"
    assert clock_time("T2", 30) == "14:30"
    assert clock_time("T3", 465) == "05:45"
    assert clock_time("T3", 480) == "06:00"

    assert station_live_status(has_order=False) == "idle"
    assert station_live_status(has_order=True, paused=True, unplanned_stop_in_tick=True) == "paused"
    assert station_live_status(has_order=True, in_maintenance=True, in_setup=True) == "maintenance"
    assert (
        station_live_status(has_order=True, unplanned_stop_in_tick=True, in_setup=True) == "stopped"
    )
    assert station_live_status(has_order=True, in_setup=True, starved=True) == "setup"
    assert station_live_status(has_order=True, starved=True) == "starved"
    assert station_live_status(has_order=True) == "running"


def test_create_sandbox_and_level_modes(client):  # criterion 1
    levels = client.get("/api/levels").json()
    assert len(levels) == 5
    assert levels[0]["level_id"] == "film_lot_defect"

    sb = client.post("/api/games", json={"level_id": "sandbox", "seed": 12})
    assert sb.status_code == 201
    body = sb.json()
    assert body["mode"] == "sandbox"
    assert body["shift_count"] is None
    assert body["status"] == "running"
    assert (body["day"], body["shift"], body["shift_minute"], body["clock_time"]) == (
        1,
        None,
        0,
        "06:00",
    )
    assert body["shift_in_progress"] is False
    assert body["auto_replenish"] is True
    assert [
        [(s["status"], s["live_status"]) for s in line["stations"]] for line in body["lines"]
    ] == [[(None, None)] * 3] * 2

    # Sandbox initial orders have origin='player' -> cancellable=True.
    orders = client.get(f"/api/games/{body['game_id']}/orders").json()
    assert len(orders) == 8
    assert all(order["cancellable"] is True for order in orders)

    lvl = client.post("/api/games", json={"level_id": "film_lot_defect"}).json()
    assert (lvl["mode"], lvl["shift_count"], lvl["auto_replenish"]) == ("level", 6, False)


def test_ticks_advance_clock_rollover_and_validate_steps(client):  # criterion 2
    game_id = client.post("/api/games", json={"level_id": "sandbox", "seed": 7}).json()["game_id"]

    # First 15-min tick -> D001-T1, 06:15, in progress.
    t1 = client.post(f"/api/games/{game_id}/ticks", json={"steps": 1})
    assert t1.status_code == 200
    d = t1.json()
    assert (d["last_shift_id"], d["shift_minute"], d["clock_time"], d["shift_in_progress"]) == (
        "D001-T1",
        15,
        "06:15",
        True,
    )
    assert d["shifts_run"] == 0

    # Advance to minute 450 (29 more ticks).
    d = client.post(f"/api/games/{game_id}/ticks", json={"steps": 29}).json()
    assert (d["last_shift_id"], d["shift_minute"], d["clock_time"]) == ("D001-T1", 450, "13:30")

    # 4 ticks across boundary: closes D001-T1 at 480 and ends in D001-T2 at 14:30.
    d = client.post(f"/api/games/{game_id}/ticks", json={"steps": 4}).json()
    assert (d["last_shift_id"], d["shift_minute"], d["clock_time"], d["shifts_run"]) == (
        "D001-T2",
        30,
        "14:30",
        1,
    )

    # Advance to D001-T3 minute 465 (30 ticks to close T2 + 31 ticks into T3).
    client.post(f"/api/games/{game_id}/ticks", json={"steps": 30})
    d = client.post(f"/api/games/{game_id}/ticks", json={"steps": 31}).json()
    assert (d["last_shift_id"], d["shift_minute"], d["clock_time"]) == ("D001-T3", 465, "05:45")

    # 2 ticks across midnight/day boundary -> D002-T1, 06:15.
    d = client.post(f"/api/games/{game_id}/ticks", json={"steps": 2}).json()
    assert (d["last_shift_id"], d["day"], d["shift"], d["shift_minute"], d["clock_time"]) == (
        "D002-T1",
        2,
        "T1",
        15,
        "06:15",
    )

    for bad in (0, -1, 33):
        assert_error(
            client.post(f"/api/games/{game_id}/ticks", json={"steps": bad}), 422, "invalid_steps"
        )
    for bad in ("1", 1.5, True):
        assert_error(
            client.post(f"/api/games/{game_id}/ticks", json={"steps": bad}), 422, "invalid_request"
        )


def test_ticks_finish_level_at_last_shift_without_shift_7(client):  # criterion 3
    game_id = client.post("/api/games", json={"level_id": "film_lot_defect"}).json()["game_id"]
    for _ in range(5):
        client.post(f"/api/games/{game_id}/shifts")
    # Advance to minute 450 of shift 6.
    d = client.post(f"/api/games/{game_id}/ticks", json={"steps": 30}).json()
    assert (d["shifts_run"], d["status"], d["shift_minute"]) == (5, "running", 450)
    # Requesting 4 ticks stops cleanly at shift 6 minute 480 and marks finished.
    d = client.post(f"/api/games/{game_id}/ticks", json={"steps": 4}).json()
    assert (d["shifts_run"], d["status"], d["last_shift_id"], d["shift_minute"]) == (
        6,
        "finished",
        "D002-T3",
        480,
    )
    assert_error(
        client.post(f"/api/games/{game_id}/ticks", json={"steps": 1}), 409, "game_finished"
    )


def test_step_size_invariance_determinism(store: GameStore):  # criterion 4
    for level_id in ("film_lot_defect", "sandbox"):
        g1 = store.create(level_id, seed=19)
        for _ in range(32):
            run_ticks(store, g1, 1)

        g4 = store.create(level_id, seed=19)
        for _ in range(8):
            run_ticks(store, g4, 4)

        gs = store.create(level_id, seed=19)
        run_shift(store, gs)

        assert mes_digest(store, g1) == mes_digest(store, g4) == mes_digest(store, gs)


def test_concurrent_ticks_and_shifts_serialize(client):  # criterion 5
    game_id = client.post("/api/games", json={"level_id": "sandbox", "seed": 3}).json()["game_id"]
    with ThreadPoolExecutor(8) as pool:
        responses = list(
            pool.map(
                lambda _: client.post(f"/api/games/{game_id}/ticks", json={"steps": 1}), range(8)
            )
        )
    assert [r.status_code for r in responses] == [200] * 8
    final = client.get(f"/api/games/{game_id}").json()
    assert final["shift_minute"] == 120
    assert final["clock_time"] == "08:00"


def test_live_status_and_accumulated_status_diverge_correctly(store: GameStore):  # criterion 6
    game_id = store.create("film_lot_defect", seed=42)
    for _ in range(3):
        run_shift(store, game_id)

    saw_stopped_live_while_ok_or_alert = False
    saw_running_live_while_alert_or_stopped = False
    for _ in range(32):
        st = run_ticks(store, game_id, 1)
        flow = next(s for s in st["lines"][0]["stations"] if s["station_id"] == "L1-FLOW")
        if flow["live_status"] == "stopped" and flow["status"] in ("ok", "alert"):
            saw_stopped_live_while_ok_or_alert = True
        if flow["live_status"] == "running" and flow["status"] in ("alert", "stopped"):
            saw_running_live_while_alert_or_stopped = True
    assert saw_stopped_live_while_ok_or_alert
    assert saw_running_live_while_alert_or_stopped


def test_sandbox_24h_continuous_with_deterministic_seeds(store: GameStore):  # criteria 7, 8
    g1 = store.create("sandbox", seed=1)
    g2 = store.create("sandbox", seed=2)
    for _ in range(3):
        s1 = run_ticks(store, g1, 32)
        run_ticks(store, g2, 32)
    assert (s1["status"], s1["shifts_run"], s1["last_shift_id"]) == ("running", 3, "D001-T3")
    # Next tick rolls into Day 2 T1.
    next_day = run_ticks(store, g1, 1)
    assert (next_day["day"], next_day["shift"], next_day["clock_time"]) == (2, "T1", "06:15")
    assert mes_digest(store, g1) != mes_digest(store, g2)

    # Verify zero overlap and within [0, 480] for all downtime events across 24h.
    with store.connect() as conn:
        events = conn.execute(
            """SELECT shift_id, line_id, start_minute, minutes
               FROM mes.downtime_events JOIN mes.stations USING (game_id, station_id)
               WHERE game_id = %s ORDER BY shift_id, line_id, start_minute""",
            (g1,),
        ).fetchall()
    assert len(events) > 0
    for before, after in zip(events, events[1:], strict=False):
        assert before["start_minute"] + before["minutes"] <= 480
        if (before["shift_id"], before["line_id"]) == (after["shift_id"], after["line_id"]):
            assert before["start_minute"] + before["minutes"] <= after["start_minute"]


def test_tick_crash_rolls_back_completely(store: GameStore, monkeypatch):  # criterion 9
    game_id = store.create("sandbox", seed=9)
    run_ticks(store, game_id, 2)
    before = mes_digest(store, game_id)

    def crash(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr("sim.engine._Shift._accumulate_line_metrics", crash)
    with pytest.raises(KeyboardInterrupt):
        run_ticks(store, game_id, 1)
    assert mes_digest(store, game_id) == before
    assert store.state(game_id)["shift_minute"] == 30
