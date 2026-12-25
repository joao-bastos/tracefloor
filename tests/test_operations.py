"""S3 tests: daily MES line operations — lots, replenish, pause, reorder, maintenance, downtime."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from ai.tools import mes_reader
from api.main import create_app
from sim.engine import run_shift, run_ticks
from sim.store import GameStore


@pytest.fixture
def client(database_url, tmp_path):
    return TestClient(create_app(database_url, tmp_path), raise_server_exceptions=False)


def assert_error(response, status, code):
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_receive_lot_and_validation(client):  # criterion 19
    game_id = client.post("/api/games", json={"level_id": "sandbox"}).json()["game_id"]
    r = client.post(f"/api/games/{game_id}/lots", json={"material": "DOUGH"})
    assert r.status_code == 201
    lot = r.json()
    assert lot["lot_id"].startswith("LOT-DOUGH-")
    assert (lot["status"], lot["quantity"], lot["remaining"], lot["unit"], lot["segregable"]) == (
        "released",
        6000.0,
        6000.0,
        "kg",
        True,
    )
    r2 = client.post(f"/api/games/{game_id}/lots", json={"material": "FILM", "quantity": 4})
    assert r2.status_code == 201
    assert r2.json()["quantity"] == 4.0

    assert_error(
        client.post(f"/api/games/{game_id}/lots", json={"material": "SUGAR"}),
        422,
        "invalid_material",
    )
    assert_error(
        client.post(f"/api/games/{game_id}/lots", json={"material": "DOUGH", "quantity": 0}),
        422,
        "invalid_quantity",
    )


def test_mid_shift_segregation_of_bad_film_stops_new_jams(
    client, store: GameStore
):  # criteria 20, 24
    game_id = client.post("/api/games", json={"level_id": "film_lot_defect"}).json()["game_id"]
    for _ in range(3):
        run_shift(store, game_id)

    # Run first 2 ticks of shift 4: LOT-FILM-0042 is mounted on both lines (remaining==0, in_use!).
    run_ticks(store, game_id, 2)
    lots = {lot["lot_id"]: lot for lot in client.get(f"/api/games/{game_id}/lots").json()}
    assert lots["LOT-FILM-0042"]["status"] == "in_use"
    assert lots["LOT-FILM-0042"]["remaining"] == 0.0
    assert lots["LOT-FILM-0042"]["segregable"] is True

    # Segregate LOT-FILM-0042 mid-shift -> unmounts from both lines!
    seg = client.post(f"/api/games/{game_id}/lots/LOT-FILM-0042/segregate")
    assert seg.status_code == 200
    assert (seg.json()["status"], seg.json()["segregable"]) == ("segregated", False)
    assert_error(
        client.post(f"/api/games/{game_id}/lots/LOT-FILM-0042/segregate"), 409, "lot_not_segregable"
    )

    with store.connect() as conn:
        jams_before = conn.execute(
            """SELECT COUNT(*) AS n FROM mes.downtime_events
               WHERE game_id = %s AND symptom = 'jam_seal'""",
            (game_id,),
        ).fetchone()["n"]

    # Finish remaining 30 ticks of shift 4 -> mounts LOT-FILM-0043, zero new jam_seal events!
    run_shift(store, game_id)

    with store.connect() as conn:
        jams_after = conn.execute(
            """SELECT COUNT(*) AS n FROM mes.downtime_events
               WHERE game_id = %s AND symptom = 'jam_seal'""",
            (game_id,),
        ).fetchone()["n"]
        # Stock invariant: quantity - remaining == SUM(consumption) for ALL lots!
        rows = conn.execute(
            """SELECT l.lot_id, l.quantity - l.remaining AS used,
                      COALESCE(SUM(c.quantity), 0) AS cons
               FROM mes.material_lots l
               LEFT JOIN mes.material_consumption c USING (game_id, lot_id)
               WHERE l.game_id = %s GROUP BY l.game_id, l.lot_id""",
            (game_id,),
        ).fetchall()
    assert jams_after == jams_before
    for r in rows:
        assert r["used"] == r["cons"], r["lot_id"]


def test_allocate_line_lot_and_mes_reader_grant(client, store: GameStore):  # criteria 21, 25
    game_id = client.post("/api/games", json={"level_id": "sandbox"}).json()["game_id"]
    # Allocate a newer DOUGH lot explicitly to L1.
    alloc = client.put(
        f"/api/games/{game_id}/lines/L1/lots/DOUGH", json={"lot_id": "LOT-DOUGH-0014"}
    )
    assert alloc.status_code == 200
    assert alloc.json() == {"line_id": "L1", "material": "DOUGH", "lot_id": "LOT-DOUGH-0014"}

    lots = {lot["lot_id"]: lot for lot in client.get(f"/api/games/{game_id}/lots").json()}
    assert lots["LOT-DOUGH-0014"]["allocated_lines"] == ["L1"]

    run_ticks(store, game_id, 1)
    with mes_reader(store) as conn:
        alloc_rows = conn.execute(
            "SELECT * FROM mes.line_lot_allocations WHERE game_id = %s", (game_id,)
        ).fetchall()
        assert len(alloc_rows) == 1
        cons = conn.execute(
            """SELECT lot_id FROM mes.material_consumption
               WHERE game_id = %s AND line_id = 'L1' AND lot_id = 'LOT-DOUGH-0014'""",
            (game_id,),
        ).fetchall()
        assert len(cons) > 0

    # Validation errors.
    assert_error(
        client.put(f"/api/games/{game_id}/lines/L1/lots/FILM", json={"lot_id": "LOT-DOUGH-0011"}),
        422,
        "material_mismatch",
    )
    assert_error(
        client.put(f"/api/games/{game_id}/lines/L1/lots/DOUGH", json={"lot_id": "LOT-DOUGH-9999"}),
        404,
        "lot_not_found",
    )
    # Reset to FIFO.
    reset = client.put(f"/api/games/{game_id}/lines/L1/lots/DOUGH", json={"lot_id": None})
    assert reset.status_code == 200
    assert reset.json()["lot_id"] is None


def test_partial_stock_shortage_and_auto_replenish(client, store: GameStore):  # criteria 22, 23, 24
    game_id = client.post("/api/games", json={"level_id": "sandbox", "seed": 4}).json()["game_id"]
    # Turn off auto_replenish.
    s = client.patch(f"/api/games/{game_id}/settings", json={"auto_replenish": False})
    assert s.status_code == 200
    assert s.json()["auto_replenish"] is False

    # Set only 7.35 kg of DOUGH remaining across the whole plant (BOM = 0.06 kg/pack -> max 122).
    with store.connect() as conn:
        conn.execute(
            """UPDATE mes.material_lots SET remaining = 0, status = 'consumed'
               WHERE game_id = %s AND material = 'DOUGH' AND lot_id != 'LOT-DOUGH-0011'""",
            (game_id,),
        )
        conn.execute(
            """UPDATE mes.material_lots SET quantity = 7.35, remaining = 7.35, status = 'released'
               WHERE game_id = %s AND lot_id = 'LOT-DOUGH-0011'""",
            (game_id,),
        )
        # Pause L2 so L1 gets the exact 7.35 kg.
        conn.execute(
            "UPDATE mes.lines SET paused = true WHERE game_id = %s AND line_id = 'L2'",
            (game_id,),
        )

    st = run_ticks(store, game_id, 1)
    l1_form = next(s for s in st["lines"][0]["stations"] if s["station_id"] == "L1-FORM")
    assert l1_form["live_status"] == "starved"
    with store.connect() as conn:
        rem = conn.execute(
            """SELECT remaining FROM mes.material_lots
               WHERE game_id = %s AND lot_id = 'LOT-DOUGH-0011'""",
            (game_id,),
        ).fetchone()["remaining"]
        # 122 packs * 0.06 = 7.32 kg consumed -> 0.03 kg left!
        assert rem == Decimal("0.0300")

    # Next tick with no replenishment: 0 packs, 15 min material_shortage, no crash!
    st2 = run_ticks(store, game_id, 1)
    assert st2["lines"][0]["produced"] == st["lines"][0]["produced"]

    # Receive new DOUGH lot -> resumes production and consumes residual 0.03 kg first!
    client.post(f"/api/games/{game_id}/lots", json={"material": "DOUGH"})
    st3 = run_ticks(store, game_id, 1)
    assert st3["lines"][0]["produced"] > st2["lines"][0]["produced"]


def test_pause_line_reorder_orders_maintenance_and_classify_downtime(
    client, store: GameStore
):  # criteria 26, 27, 28, 29
    game_id = client.post("/api/games", json={"level_id": "sandbox", "seed": 11}).json()["game_id"]

    # Pause L1 -> planned operator_pause, 0 packs, live_status='paused'.
    p = client.patch(f"/api/games/{game_id}/lines/L1", json={"paused": True})
    assert p.status_code == 200
    assert p.json()["lines"][0]["paused"] is True
    st = run_ticks(store, game_id, 1)
    assert st["lines"][0]["produced"] == 0
    assert all(s["live_status"] == "paused" for s in st["lines"][0]["stations"])
    client.patch(f"/api/games/{game_id}/lines/L1", json={"paused": False})

    # Reorder L1's planned orders.
    orders = [o for o in client.get(f"/api/games/{game_id}/orders").json() if o["line_id"] == "L1"]
    assert all(o["reorderable"] for o in orders)
    reversed_ids = [o["order_id"] for o in reversed(orders)]
    reord = client.put(
        f"/api/games/{game_id}/lines/L1/orders/reorder", json={"order_ids": reversed_ids}
    )
    assert reord.status_code == 200
    assert [o["order_id"] for o in reord.json()] == reversed_ids

    # Invalid reorder rejected.
    assert_error(
        client.put(
            f"/api/games/{game_id}/lines/L1/orders/reorder", json={"order_ids": [reversed_ids[0]]}
        ),
        422,
        "invalid_reorder",
    )

    # Schedule 30-min maintenance on L1-FLOW; second maintenance on L1 rejected (409).
    m = client.post(
        f"/api/games/{game_id}/stations/L1-FLOW/maintenance", json={"duration_minutes": 30}
    )
    assert m.status_code == 200
    assert_error(
        client.post(
            f"/api/games/{game_id}/stations/L1-FORM/maintenance", json={"duration_minutes": 15}
        ),
        409,
        "maintenance_already_active",
    )
    assert_error(
        client.post(
            f"/api/games/{game_id}/stations/L2-FORM/maintenance", json={"duration_minutes": 20}
        ),
        422,
        "invalid_duration",
    )
    t_m1 = run_ticks(store, game_id, 1)
    l1_flow = next(s for s in t_m1["lines"][0]["stations"] if s["station_id"] == "L1-FLOW")
    assert l1_flow["live_status"] == "maintenance"
    run_ticks(store, game_id, 1)
    with store.connect() as conn:
        tuned = conn.execute(
            """SELECT tuned_until_shift FROM mes.stations
               WHERE game_id = %s AND station_id = 'L1-FLOW'""",
            (game_id,),
        ).fetchone()["tuned_until_shift"]
        ev = conn.execute(
            "SELECT event_id, class, symptom FROM mes.downtime_events WHERE game_id = %s LIMIT 1",
            (game_id,),
        ).fetchone()
    assert tuned == 3  # shift 1 + 2

    # Classify downtime without altering raw class/symptom!
    cl = client.patch(
        f"/api/games/{game_id}/downtime/{ev['event_id']}",
        json={"operator_reason": "planned_maintenance", "operator_note": "Checked seal jaws."},
    )
    assert cl.status_code == 200
    body = cl.json()
    assert (body["downtime_class"], body["symptom"]) == (ev["class"], ev["symptom"])
    assert (body["operator_reason"], body["operator_note"]) == (
        "planned_maintenance",
        "Checked seal jaws.",
    )
    assert_error(
        client.patch(
            f"/api/games/{game_id}/downtime/{ev['event_id']}",
            json={"operator_reason": "bad_code"},
        ),
        422,
        "invalid_reason",
    )
    assert_error(
        client.patch(
            f"/api/games/{game_id}/downtime/{ev['event_id']}",
            json={"operator_reason": "other", "operator_note": "x" * 201},
        ),
        422,
        "invalid_note",
    )


def test_maintenance_never_masks_defective_film_lot(client, store: GameStore):  # criterion 28
    game_id = client.post("/api/games", json={"level_id": "film_lot_defect"}).json()["game_id"]
    for _ in range(3):
        run_shift(store, game_id)
    # Schedule maintenance on L1-FLOW right before shift 4!
    client.post(f"/api/games/{game_id}/stations/L1-FLOW/maintenance", json={"duration_minutes": 15})
    st = run_shift(store, game_id)
    l1_flow = next(s for s in st["lines"][0]["stations"] if s["station_id"] == "L1-FLOW")
    assert l1_flow["status"] in ("alert", "stopped")
    assert l1_flow["symptom"] == "jam_seal"
