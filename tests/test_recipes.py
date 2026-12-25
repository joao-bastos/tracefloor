"""S2 tests: Products & Recipes (SKUs, BOM, ideal_rate_ppm, setup_minutes) (criteria 13-17)."""

import pytest
from fastapi.testclient import TestClient

from ai.ids import record_exists
from ai.tools import mes_reader
from api.main import create_app
from sim.engine import run_shift, run_ticks
from sim.pcp import create_order
from sim.store import GameStore


@pytest.fixture
def client(database_url, tmp_path):
    return TestClient(create_app(database_url, tmp_path), raise_server_exceptions=False)


def default_bom(**overrides):
    base = {
        "DOUGH": {"material": "DOUGH", "quantity": 0.06, "unit": "kg", "basis": "per_pack"},
        "FILL": {"material": "FILL", "quantity": 0.03, "unit": "kg", "basis": "per_pack"},
        "FILM": {"material": "FILM", "quantity": 1, "unit": "roll", "basis": "per_shift_roll"},
        "BOX": {"material": "BOX", "quantity": 0.041667, "unit": "unit", "basis": "per_pack"},
    }
    base.update(overrides)
    return list(base.values())


def test_builtin_skus_seeded_with_bom_and_sorted(client):  # criterion 13
    game_id = client.post("/api/games", json={"level_id": "film_lot_defect"}).json()["game_id"]
    skus = client.get(f"/api/games/{game_id}/skus").json()
    assert [s["sku_id"] for s in skus] == ["SKU-BAUN", "SKU-CHOC", "SKU-MOR"]
    by_id = {s["sku_id"]: s for s in skus}
    for sku in skus:
        assert (sku["origin"], sku["ideal_rate_ppm"], sku["setup_minutes"]) == ("builtin", 100, 10)
        assert len(sku["bom"]) == 4
    choc_bom = {b["material"]: b for b in by_id["SKU-CHOC"]["bom"]}
    assert choc_bom["DOUGH"]["quantity"] == pytest.approx(0.06)
    assert choc_bom["FILL"]["quantity"] == pytest.approx(0.03)
    assert choc_bom["FILM"] == {
        "material": "FILM",
        "quantity": 1.0,
        "unit": "roll",
        "basis": "per_shift_roll",
    }
    mor_bom = {b["material"]: b for b in by_id["SKU-MOR"]["bom"]}
    assert mor_bom["FILL"]["quantity"] == pytest.approx(0.032)
    baun_bom = {b["material"]: b for b in by_id["SKU-BAUN"]["bom"]}
    assert baun_bom["DOUGH"]["quantity"] == pytest.approx(0.058)
    assert baun_bom["FILL"]["quantity"] == pytest.approx(0.028)


def test_create_and_validate_skus_and_bom(client):  # criterion 14
    game_id = client.post("/api/games", json={"level_id": "sandbox"}).json()["game_id"]
    payload = {
        "sku_id": "SKU-LIMAO",
        "name": "Lemon Sandwich",
        "ideal_rate_ppm": 50,
        "setup_minutes": 30,
        "bom": default_bom(
            DOUGH={"material": "DOUGH", "quantity": 0.12, "unit": "kg", "basis": "per_pack"}
        ),
    }
    created = client.post(f"/api/games/{game_id}/skus", json=payload)
    assert created.status_code == 201
    assert created.json()["origin"] == "player"
    assert "SKU-LIMAO" in client.get(f"/api/games/{game_id}").json()["skus"]

    # Duplicate -> 409 sku_already_exists
    dup = client.post(f"/api/games/{game_id}/skus", json=payload)
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "sku_already_exists"

    # Invalid SKU shapes/bounds -> 422 invalid_sku
    for bad in (
        {"sku_id": "CHOC"},
        {"sku_id": "sku-12"},
        {"sku_id": "SKU-A B"},
        {"sku_id": "SKU-OK", "name": "   "},
        {"sku_id": "SKU-OK", "name": "x" * 61},
        {"sku_id": "SKU-OK", "ideal_rate_ppm": 9},
        {"sku_id": "SKU-OK", "ideal_rate_ppm": 501},
        {"sku_id": "SKU-OK", "setup_minutes": -1},
        {"sku_id": "SKU-OK", "setup_minutes": 121},
    ):
        resp = client.post(f"/api/games/{game_id}/skus", json=payload | bad)
        assert resp.status_code == 422
        assert resp.json()["error"]["code"] == "invalid_sku"

    # Invalid BOM -> 422 invalid_bom
    for bad_bom in (
        default_bom()[:3],
        default_bom(DOUGH={"material": "DOUGH", "quantity": 0, "unit": "kg", "basis": "per_pack"}),
        default_bom(
            DOUGH={"material": "DOUGH", "quantity": 0.06, "unit": "unit", "basis": "per_pack"}
        ),
        default_bom(
            FILM={"material": "FILM", "quantity": 1.5, "unit": "roll", "basis": "per_shift_roll"}
        ),
    ):
        resp = client.post(
            f"/api/games/{game_id}/skus", json=payload | {"sku_id": "SKU-BAD", "bom": bad_bom}
        )
        assert resp.status_code == 422
        assert resp.json()["error"]["code"] == "invalid_bom"

    # Finished game rejects SKU creation.
    lvl_id = client.post("/api/games", json={"level_id": "film_lot_defect"}).json()["game_id"]
    for _ in range(6):
        client.post(f"/api/games/{lvl_id}/shifts")
    fin = client.post(f"/api/games/{lvl_id}/skus", json=payload)
    assert fin.status_code == 409
    assert fin.json()["error"]["code"] == "game_finished"


def test_patch_sku_does_not_alter_past_shifts(client, store: GameStore):  # criterion 15
    game_id = client.post("/api/games", json={"level_id": "sandbox", "seed": 5}).json()["game_id"]
    run_shift(store, game_id)
    with store.connect() as conn:
        before_metrics = conn.execute(
            "SELECT * FROM mes.shift_metrics WHERE game_id = %s ORDER BY metric_id", (game_id,)
        ).fetchall()

    missing = client.patch(f"/api/games/{game_id}/skus/SKU-NOPE", json={"ideal_rate_ppm": 80})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "sku_not_found"

    upd = client.patch(
        f"/api/games/{game_id}/skus/SKU-CHOC",
        json={"name": "Dark Choc", "ideal_rate_ppm": 80, "setup_minutes": 20},
    )
    assert upd.status_code == 200
    assert (upd.json()["name"], upd.json()["ideal_rate_ppm"], upd.json()["setup_minutes"]) == (
        "Dark Choc",
        80,
        20,
    )

    with store.connect() as conn:
        after_metrics = conn.execute(
            "SELECT * FROM mes.shift_metrics WHERE game_id = %s ORDER BY metric_id", (game_id,)
        ).fetchall()
    assert after_metrics == before_metrics


def test_engine_reads_recipe_rate_bom_and_changeover_setup(
    client, store: GameStore
):  # criterion 16
    game_id = client.post("/api/games", json={"level_id": "film_lot_defect"}).json()["game_id"]
    for _ in range(4):
        run_shift(store, game_id)

    # Create SKU-LIMAO: 50 ppm, 30 min setup, 0.12 kg DOUGH per pack.
    resp = client.post(
        f"/api/games/{game_id}/skus",
        json={
            "sku_id": "SKU-LIMAO",
            "name": "Lemon",
            "ideal_rate_ppm": 50,
            "setup_minutes": 30,
            "bom": default_bom(
                DOUGH={"material": "DOUGH", "quantity": 0.12, "unit": "kg", "basis": "per_pack"}
            ),
        },
    )
    assert resp.status_code == 201
    create_order(store, game_id, "SKU-LIMAO", "L1", 5_000)

    # First 2 ticks (30 min): changeover_setup (planned, live_status='setup'), 0 packs produced.
    t1 = run_ticks(store, game_id, 1)
    l1_form = next(s for s in t1["lines"][0]["stations"] if s["station_id"] == "L1-FORM")
    assert l1_form["live_status"] == "setup"
    assert t1["lines"][0]["produced"] == 0

    t2 = run_ticks(store, game_id, 1)
    l1_form2 = next(s for s in t2["lines"][0]["stations"] if s["station_id"] == "L1-FORM")
    assert l1_form2["live_status"] == "setup"
    assert t2["lines"][0]["produced"] == 0

    # 3rd tick: produces at ~50 packs/min (~700 packs in 15 min) consuming 0.12 kg DOUGH/pack.
    t3 = run_ticks(store, game_id, 1)
    produced = t3["lines"][0]["produced"]
    assert 600 < produced < 760

    with store.connect() as conn:
        setup_events = conn.execute(
            """SELECT class, symptom, SUM(minutes) AS mins FROM mes.downtime_events
               WHERE game_id = %s AND shift_id = 'D002-T2' AND station_id = 'L1-FORM'
                 AND symptom = 'changeover_setup'
               GROUP BY class, symptom""",
            (game_id,),
        ).fetchall()
        dough = conn.execute(
            """SELECT SUM(c.quantity) AS kg FROM mes.material_consumption c
               JOIN mes.material_lots l USING (game_id, lot_id)
               WHERE c.game_id = %s AND c.shift_id = 'D002-T2' AND c.line_id = 'L1'
                 AND l.material = 'DOUGH'""",
            (game_id,),
        ).fetchone()["kg"]
    assert setup_events == [{"class": "planned", "symptom": "changeover_setup", "mins": 30}]
    assert float(dough) == pytest.approx(produced * 0.12, rel=0.05)


def test_mes_reader_reads_sku_bom_and_ai_ids_recognizes_player_sku(
    client, store: GameStore
):  # criterion 17
    game_id = client.post("/api/games", json={"level_id": "sandbox"}).json()["game_id"]
    client.post(
        f"/api/games/{game_id}/skus",
        json={
            "sku_id": "SKU-LIMAO",
            "name": "Lemon",
            "ideal_rate_ppm": 90,
            "setup_minutes": 15,
            "bom": default_bom(),
        },
    )
    with mes_reader(store) as conn:
        rows = conn.execute(
            "SELECT material FROM mes.sku_bom WHERE game_id = %s AND sku_id = 'SKU-LIMAO'",
            (game_id,),
        ).fetchall()
        assert len(rows) == 4
        assert record_exists(conn, game_id, "SKU-LIMAO") is True
