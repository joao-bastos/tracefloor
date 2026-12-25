"""Regression tests for the 8 findings from the tlc-spec-lean independent review."""

import secrets
from decimal import Decimal

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from api.main import create_app
from sim.store import GameStore
from tests.database import LOCAL_URL, MIGRATIONS


@pytest.fixture
def client(database_url, tmp_path):
    return TestClient(create_app(database_url, tmp_path), raise_server_exceptions=False)


def _assert_lot_invariants(store: GameStore, game_id: str) -> None:
    with store.read(game_id) as conn:
        rows = conn.execute(
            """SELECT l.lot_id, l.quantity, l.remaining,
                      COALESCE(SUM(c.quantity), 0) AS consumed
               FROM mes.material_lots l
               LEFT JOIN mes.material_consumption c USING (game_id, lot_id)
               WHERE l.game_id = %s
               GROUP BY l.lot_id, l.quantity, l.remaining""",
            (game_id,),
        ).fetchall()
    for r in rows:
        expected = Decimal(str(r["quantity"])) - Decimal(str(r["remaining"]))
        actual = Decimal(str(r["consumed"]))
        assert expected == actual, f"Lot {r['lot_id']}: {expected} != {actual}"


def test_finding_1_migrations_apply_cleanly_over_existing_saved_games() -> None:
    """Finding 1: 20261225* migrations must succeed when mes.station_metrics already has rows."""
    name = f"tracefloor_mig_{secrets.token_hex(4)}"
    with psycopg.connect(LOCAL_URL, autocommit=True, connect_timeout=5) as admin:
        admin.execute(f"CREATE DATABASE {name}")
    try:
        url = make_conninfo(LOCAL_URL, dbname=name)
        all_migs = sorted(MIGRATIONS.glob("*.sql"))
        pre = [m for m in all_migs if m.name < "20261225"]
        new = [m for m in all_migs if m.name >= "20261225"]
        with psycopg.connect(url) as conn:
            for mig in pre:
                conn.execute(mig.read_text())
            conn.execute(
                """INSERT INTO app.games (game_id, level_id, seed, shift_count, shifts_run, status)
                   VALUES ('aabbccddeeff', 'film_lot_defect', 42, 6, 1, 'running')"""
            )
            conn.execute(
                """INSERT INTO mes.lines (game_id, line_id) VALUES ('aabbccddeeff', 'L1')"""
            )
            conn.execute(
                """INSERT INTO mes.stations (game_id, station_id, line_id, kind, position)
                   VALUES ('aabbccddeeff', 'L1-FORM', 'L1', 'forming', 1),
                          ('aabbccddeeff', 'L1-FLOW', 'L1', 'flowpack', 2),
                          ('aabbccddeeff', 'L1-INSP', 'L1', 'inspection', 3)"""
            )
            conn.execute(
                """INSERT INTO mes.shifts (game_id, shift_id, number, day, shift)
                   VALUES ('aabbccddeeff', 'D001-T1', 1, 1, 'T1')"""
            )
            conn.execute(
                """INSERT INTO mes.station_metrics
                   (game_id, shift_id, station_id, status, downtime_min, scrap_count, scrap_rate)
                   VALUES ('aabbccddeeff', 'D001-T1', 'L1-FORM', 'ok', 0, 0, 0),
                          ('aabbccddeeff', 'D001-T1', 'L1-FLOW', 'stopped', 60, 10, 0.05),
                          ('aabbccddeeff', 'D001-T1', 'L1-INSP', 'idle', 0, 0, 0)"""
            )
            for mig in new:
                conn.execute(mig.read_text())

            rows = dict(
                conn.execute(
                    """SELECT station_id, live_status FROM mes.station_metrics
                       WHERE game_id = 'aabbccddeeff'"""
                ).fetchall()
            )
            assert rows == {"L1-FORM": "running", "L1-FLOW": "stopped", "L1-INSP": "idle"}
    finally:
        with psycopg.connect(LOCAL_URL, autocommit=True) as admin:
            admin.execute(f"DROP DATABASE {name} WITH (FORCE)")


def test_finding_2a_film_invariant_when_starved_on_dough(client: TestClient, store: GameStore):
    """Finding 2a: mounting FILM must not deduct a roll if DOUGH starvation yields 0 packs."""
    game_id = client.post("/api/games", json={"level_id": "sandbox", "seed": 1}).json()["game_id"]
    assert (
        client.patch(f"/api/games/{game_id}/settings", json={"auto_replenish": False}).status_code
        == 200
    )
    for lot in client.get(f"/api/games/{game_id}/lots").json():
        if lot["material"] == "DOUGH" and lot["segregable"]:
            assert (
                client.post(f"/api/games/{game_id}/lots/{lot['lot_id']}/segregate").status_code
                == 200
            )

    assert client.post(f"/api/games/{game_id}/ticks", json={"steps": 1}).status_code == 200
    _assert_lot_invariants(store, game_id)


def test_finding_2b_film_invariant_when_swapped_back_same_shift(
    client: TestClient, store: GameStore
):
    """Finding 2b: swapping A -> B -> A on same line/shift keeps film stock invariant."""
    game_id = client.post("/api/games", json={"level_id": "sandbox", "seed": 2}).json()["game_id"]
    assert (
        client.put(
            f"/api/games/{game_id}/lines/L2/lots/FILM", json={"lot_id": "LOT-FILM-0041"}
        ).status_code
        == 200
    )
    assert client.post(f"/api/games/{game_id}/ticks", json={"steps": 1}).status_code == 200
    assert (
        client.put(
            f"/api/games/{game_id}/lines/L1/lots/FILM", json={"lot_id": "LOT-FILM-0040"}
        ).status_code
        == 200
    )
    assert client.post(f"/api/games/{game_id}/ticks", json={"steps": 1}).status_code == 200
    assert (
        client.put(
            f"/api/games/{game_id}/lines/L1/lots/FILM", json={"lot_id": "LOT-FILM-0039"}
        ).status_code
        == 200
    )
    assert client.post(f"/api/games/{game_id}/ticks", json={"steps": 1}).status_code == 200
    _assert_lot_invariants(store, game_id)


def test_finding_3_no_overlap_when_pause_interrupts_active_stop(
    client: TestClient, store: GameStore
):
    """Finding 3: pausing L1 during an active_stop must not create overlapping downtime_events."""
    game_id = client.post("/api/games", json={"level_id": "film_lot_defect", "seed": 42}).json()[
        "game_id"
    ]
    for _ in range(3):
        assert client.post(f"/api/games/{game_id}/shifts").status_code == 200

    # Advance tick by tick in D002-T1 until L1 has an active_stop_remaining_min > 0
    found = False
    for _ in range(16):
        assert client.post(f"/api/games/{game_id}/ticks", json={"steps": 1}).status_code == 200
        with store.read(game_id) as conn:
            rem = conn.execute(
                """SELECT active_stop_remaining_min FROM mes.lines
                   WHERE game_id = %s AND line_id = 'L1'""",
                (game_id,),
            ).fetchone()["active_stop_remaining_min"]
        if rem > 0:
            found = True
            break
    assert found

    assert client.patch(f"/api/games/{game_id}/lines/L1", json={"paused": True}).status_code == 200
    assert client.post(f"/api/games/{game_id}/ticks", json={"steps": 1}).status_code == 200
    assert client.patch(f"/api/games/{game_id}/lines/L1", json={"paused": False}).status_code == 200
    assert client.post(f"/api/games/{game_id}/ticks", json={"steps": 1}).status_code == 200

    with store.read(game_id) as conn:
        events = conn.execute(
            """SELECT event_id, start_minute, minutes
               FROM mes.downtime_events d
               JOIN mes.stations s USING (game_id, station_id)
               WHERE d.game_id = %s AND d.shift_id = 'D002-T1' AND s.line_id = 'L1'
               ORDER BY start_minute, event_id""",
            (game_id,),
        ).fetchall()
    for prev, nxt in zip(events, events[1:], strict=False):
        assert prev["start_minute"] + prev["minutes"] <= nxt["start_minute"], (prev, nxt)


def test_finding_4_precedence_active_stop_before_film_shortage(
    client: TestClient, store: GameStore
):
    """Finding 4: active_stop must run before material_shortage when FILM is absent."""
    game_id = client.post("/api/games", json={"level_id": "film_lot_defect", "seed": 42}).json()[
        "game_id"
    ]
    for _ in range(3):
        assert client.post(f"/api/games/{game_id}/shifts").status_code == 200

    rem_before = 0
    for _ in range(16):
        assert client.post(f"/api/games/{game_id}/ticks", json={"steps": 1}).status_code == 200
        with store.read(game_id) as conn:
            rem_before = conn.execute(
                """SELECT active_stop_remaining_min FROM mes.lines
                   WHERE game_id = %s AND line_id = 'L1'""",
                (game_id,),
            ).fetchone()["active_stop_remaining_min"]
        if rem_before > 0:
            break
    assert rem_before > 0

    for lot in client.get(f"/api/games/{game_id}/lots").json():
        if lot["material"] == "FILM" and lot["segregable"]:
            assert (
                client.post(f"/api/games/{game_id}/lots/{lot['lot_id']}/segregate").status_code
                == 200
            )

    assert client.post(f"/api/games/{game_id}/ticks", json={"steps": 1}).status_code == 200
    with store.read(game_id) as conn:
        rem_after = conn.execute(
            "SELECT active_stop_remaining_min FROM mes.lines WHERE game_id = %s AND line_id = 'L1'",
            (game_id,),
        ).fetchone()["active_stop_remaining_min"]
    assert rem_after < rem_before


def test_finding_5_film_bom_quantity_gt_1_consumed(client: TestClient, store: GameStore):
    """Finding 5: SKU BOM with FILM quantity=2 consumes 2.0 rolls in the shift."""
    game_id = client.post("/api/games", json={"level_id": "sandbox", "seed": 3}).json()["game_id"]
    skus = client.get(f"/api/games/{game_id}/skus").json()
    choc = next(s for s in skus if s["sku_id"] == "SKU-CHOC")
    bom = [
        {**item, "quantity": 2 if item["material"] == "FILM" else item["quantity"]}
        for item in choc["bom"]
    ]
    assert client.patch(f"/api/games/{game_id}/skus/SKU-CHOC", json={"bom": bom}).status_code == 200
    assert client.patch(f"/api/games/{game_id}/lines/L2", json={"paused": True}).status_code == 200
    assert client.post(f"/api/games/{game_id}/shifts").status_code == 200

    with store.read(game_id) as conn:
        consumed = conn.execute(
            """SELECT COALESCE(SUM(c.quantity), 0) AS total
               FROM mes.material_consumption c
               JOIN mes.material_lots l USING (game_id, lot_id)
               WHERE c.game_id = %s AND c.line_id = 'L1' AND l.material = 'FILM'""",
            (game_id,),
        ).fetchone()["total"]
    assert Decimal(str(consumed)) == Decimal("2.0000")
    _assert_lot_invariants(store, game_id)


def test_finding_6_tuned_until_shift_null_when_not_tuned(client: TestClient):
    """Finding 6: fresh station has tuned_until_shift = None, not 0."""
    game_id = client.post("/api/games", json={"level_id": "sandbox", "seed": 42}).json()["game_id"]
    detail = client.get(f"/api/games/{game_id}/stations/L1-FORM").json()
    assert detail["tuned_until_shift"] is None


def test_finding_7_maintenance_reduces_random_stops_in_level_mode(
    client: TestClient, store: GameStore
):
    """Finding 7: completing maintenance reduces random minor stops in mode='level'."""
    baseline_stops = 0
    tuned_stops = 0
    for seed in range(20):
        g_base = client.post(
            "/api/games", json={"level_id": "film_lot_defect", "seed": seed}
        ).json()["game_id"]
        g_tuned = client.post(
            "/api/games", json={"level_id": "film_lot_defect", "seed": seed}
        ).json()["game_id"]
        assert (
            client.post(
                f"/api/games/{g_tuned}/stations/L1-FORM/maintenance", json={"duration_minutes": 15}
            ).status_code
            == 200
        )
        for _ in range(2):
            assert client.post(f"/api/games/{g_base}/shifts").status_code == 200
            assert client.post(f"/api/games/{g_tuned}/shifts").status_code == 200
        with store.read(g_base) as conn:
            baseline_stops += conn.execute(
                """SELECT COUNT(*) AS n FROM mes.downtime_events
                   WHERE game_id = %s AND shift_id = 'D001-T2'
                     AND station_id = 'L1-FORM' AND class = 'unplanned'""",
                (g_base,),
            ).fetchone()["n"]
        with store.read(g_tuned) as conn:
            tuned_stops += conn.execute(
                """SELECT COUNT(*) AS n FROM mes.downtime_events
                   WHERE game_id = %s AND shift_id = 'D001-T2'
                     AND station_id = 'L1-FORM' AND class = 'unplanned'""",
                (g_tuned,),
            ).fetchone()["n"]
    assert baseline_stops > 0
    assert tuned_stops < baseline_stops


def test_finding_8_numeric_overflow_returns_422_not_500(client: TestClient):
    """Finding 8: numeric quantities exceeding DB precision return 422, not 500."""
    game_id = client.post("/api/games", json={"level_id": "sandbox", "seed": 42}).json()["game_id"]
    r_lot = client.post(
        f"/api/games/{game_id}/lots", json={"material": "DOUGH", "quantity": 100_000_000}
    )
    assert r_lot.status_code == 422
    assert r_lot.json()["error"]["code"] == "invalid_quantity"

    r_sku = client.post(
        f"/api/games/{game_id}/skus",
        json={
            "sku_id": "SKU-BIG",
            "name": "Overflow",
            "ideal_rate_ppm": 100,
            "setup_minutes": 10,
            "bom": [
                {"material": "DOUGH", "quantity": 1_000_000, "unit": "kg", "basis": "per_pack"},
                {"material": "FILL", "quantity": 0.03, "unit": "kg", "basis": "per_pack"},
                {"material": "FILM", "quantity": 1, "unit": "roll", "basis": "per_shift_roll"},
                {"material": "BOX", "quantity": 0.041667, "unit": "unit", "basis": "per_pack"},
            ],
        },
    )
    assert r_sku.status_code == 422
    assert r_sku.json()["error"]["code"] == "invalid_bom"


def test_polish_allocatable_flag_and_consumed_allocation_cleanup(
    client: TestClient, store: GameStore
):
    """Consumed lots clear line_lot_allocations and expose allocatable=False from sim/."""
    game_id = client.post("/api/games", json={"level_id": "sandbox", "seed": 42}).json()["game_id"]
    lot = client.post(f"/api/games/{game_id}/lots", json={"material": "FILM", "quantity": 1}).json()
    assert lot["allocatable"] is True

    assert (
        client.put(
            f"/api/games/{game_id}/lines/L1/lots/FILM", json={"lot_id": lot["lot_id"]}
        ).status_code
        == 200
    )
    assert client.post(f"/api/games/{game_id}/shifts").status_code == 200

    lots = client.get(f"/api/games/{game_id}/lots").json()
    updated = next(item for item in lots if item["lot_id"] == lot["lot_id"])
    assert updated["status"] == "consumed"
    assert updated["allocatable"] is False
    assert updated["allocated_lines"] == []


def test_polish_setup_cleared_when_reordered_back_to_last_sku(client: TestClient, store: GameStore):
    """If an in-progress changeover setup is invalidated by reordering to last_sku_id, clear it."""
    game_id = client.post("/api/games", json={"level_id": "sandbox", "seed": 1}).json()["game_id"]
    # Make SKU-MOR setup 30 min so it spans multiple ticks.
    assert (
        client.patch(f"/api/games/{game_id}/skus/SKU-MOR", json={"setup_minutes": 30}).status_code
        == 200
    )

    # Simulate an in-progress setup for SKU-MOR while PO-0001 (SKU-CHOC) is next on L1.
    with store.write(game_id) as (conn, _):
        conn.execute(
            """UPDATE mes.lines
                  SET last_sku_id = 'SKU-CHOC',
                      setup_target_sku_id = 'SKU-MOR',
                      setup_remaining_min = 15
                WHERE game_id = %s AND line_id = 'L1'""",
            (game_id,),
        )
    # PO-0001 matches last_sku_id, so the next tick clears the stale setup and produces.
    assert client.post(f"/api/games/{game_id}/ticks", json={"steps": 1}).status_code == 200
    with store.read(game_id) as conn:
        line = conn.execute(
            """SELECT setup_remaining_min, setup_target_sku_id
               FROM mes.lines WHERE game_id = %s AND line_id = 'L1'""",
            (game_id,),
        ).fetchone()
    assert line["setup_remaining_min"] == 0
    assert line["setup_target_sku_id"] is None
