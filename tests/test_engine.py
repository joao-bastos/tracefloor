import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from sim.engine import run_shift
from sim.store import GameFinished, GameStore

LEVEL = "film_lot_defect"
MES_TABLES = (
    "lines",
    "stations",
    "skus",
    "shifts",
    "production_orders",
    "material_lots",
    "material_consumption",
    "downtime_events",
    "shift_metrics",
    "station_metrics",
    "incidents",
    "incident_stations",
)


def play(store, shifts, seed=None):
    game_id = store.create(LEVEL, seed)
    return game_id, [run_shift(store, game_id) for _ in range(shifts)]


def query(store, game_id, sql, *params):
    with store.connect(game_id) as conn:
        return [tuple(row) for row in conn.execute(sql, params)]


def mes_digest(store, game_id):
    content = [query(store, game_id, f"SELECT * FROM {table}") for table in MES_TABLES]
    return hashlib.sha256(repr(content).encode()).hexdigest()


def statuses(state):
    return {s["station_id"]: s["status"] for line in state["lines"] for s in line["stations"]}


def test_same_seed_same_game_and_other_seed_other_game(store):  # criterion 4
    first, second, other = (play(store, 6, seed)[0] for seed in (1, 1, 2))
    assert mes_digest(store, first) == mes_digest(store, second)
    assert mes_digest(store, first) != mes_digest(store, other)


def test_same_game_in_another_process(store, tmp_path):  # criterion 4
    script = (
        "import sys; from pathlib import Path; from sim.store import GameStore\n"
        "from tests.test_engine import mes_digest, play\n"
        "store = GameStore(Path(sys.argv[1])); print(mes_digest(store, play(store, 6, 7)[0]))"
    )
    digests = {
        subprocess.run(
            [sys.executable, "-c", script, str(tmp_path / salt)],
            cwd=Path(__file__).parent.parent,
            env={**os.environ, "PYTHONHASHSEED": salt},
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        for salt in ("1", "2")
    }
    assert digests == {mes_digest(store, play(store, 6, 7)[0])}


@pytest.mark.parametrize("seed", [None, *range(200)])
def test_the_planted_problem(store, seed):  # criteria 7, 8, 32
    game_id, states = play(store, 6, seed)

    for state in states[:3]:
        assert set(statuses(state).values()) == {"ok"}
        assert state["open_incidents"] == []

    fourth = states[3]
    (incident,) = fourth["open_incidents"]
    assert incident == {
        "incident_id": "INC-0001",
        "shift_id": "D002-T1",
        "station_ids": ["L1-FLOW", "L2-FLOW"],
        "symptom": "jam_seal",
    }
    for station_id, status in statuses(fourth).items():
        expected = {"alert", "stopped"} if station_id.endswith("FLOW") else {"ok"}
        assert status in expected

    for state in states[4:]:
        assert set(statuses(state).values()) == {"idle"}
        assert [line["oee"] for line in state["lines"]] == [None, None]
        assert len(state["open_incidents"]) == 1

    orders = query(store, game_id, "SELECT quantity, produced, status FROM production_orders")
    assert set(orders) == {(40_000, 40_000, "completed")}


@pytest.mark.parametrize("seed", range(20))
def test_seal_jams_come_only_from_the_bad_film(store, seed):  # criterion 38
    game_id, _ = play(store, 6, seed)
    jams = query(
        store,
        game_id,
        """SELECT DISTINCT shift_id, line_id FROM downtime_events JOIN stations USING (station_id)
           WHERE symptom = 'jam_seal'""",
    )
    bad_film = query(
        store,
        game_id,
        """SELECT DISTINCT shift_id, line_id FROM material_consumption
           WHERE lot_id = 'LOT-FILM-0042'""",
    )
    assert jams and set(jams) == set(bad_film)


def test_film_is_used_one_roll_per_line_and_shift(store):  # criteria 9, 33
    game_id, _ = play(store, 6)
    rolls = query(
        store,
        game_id,
        """SELECT number, line_id, lot_id, ROUND(SUM(quantity), 2) FROM material_consumption
           JOIN shifts USING (shift_id) WHERE lot_id LIKE 'LOT-FILM-%'
           GROUP BY number, line_id, lot_id ORDER BY number, line_id""",
    )
    assert rolls == [
        (number, line, f"LOT-FILM-{38 + number:04d}", 1.0)
        for number in range(1, 5)
        for line in ("L1", "L2")
    ]
    lots = query(store, game_id, "SELECT remaining, status FROM material_lots WHERE lot_id = ?",
                 "LOT-FILM-0042")  # fmt: skip
    assert lots == [(0, "consumed")]


def test_the_bad_lot_traces_to_orders_of_both_lines(store):  # criterion 9
    game_id, _ = play(store, 4)
    orders = query(
        store,
        game_id,
        """SELECT DISTINCT o.order_id, o.line_id FROM material_consumption c
           JOIN production_orders o USING (order_id) WHERE c.lot_id = 'LOT-FILM-0042'""",
    )
    assert {line for _, line in orders} == {"L1", "L2"}


def test_stock_matches_what_was_consumed(store):  # criterion 9
    game_id, _ = play(store, 6)
    lots = query(
        store,
        game_id,
        """SELECT l.lot_id, l.quantity - l.remaining,
                  (SELECT COALESCE(SUM(c.quantity), 0) FROM material_consumption c
                   WHERE c.lot_id = l.lot_id)
           FROM material_lots l""",
    )
    for lot_id, used, consumed in lots:
        assert used == pytest.approx(consumed, abs=0.01), lot_id


def test_stops_fit_in_the_shift_without_overlap(store):
    game_id, _ = play(store, 4)
    events = query(
        store,
        game_id,
        """SELECT shift_id, line_id, start_minute, minutes FROM downtime_events
           JOIN stations USING (station_id) ORDER BY shift_id, line_id, start_minute""",
    )
    for before, after in zip(events, events[1:], strict=False):
        assert before[2] + before[3] <= 480
        if before[:2] == after[:2]:
            assert before[2] + before[3] <= after[2]


def test_a_tiny_order_is_not_an_incident(store):  # criterion 5
    for quantity in (1, 30, 84, 500):
        game_id, _ = play(store, 4)
        with store.write(game_id) as conn:
            conn.execute(
                """INSERT INTO production_orders
                       (order_id, line_id, sku_id, quantity, position, origin)
                   VALUES ('PO-0009', 'L1', 'SKU-CHOC', ?, 5, 'player')""",
                (quantity,),
            )
        state = run_shift(store, game_id)
        assert state["lines"][0]["produced"] == quantity
        assert {s["status"] for s in state["lines"][0]["stations"]} == {"ok"}


def test_a_finished_game_does_not_change(store):  # criterion 11
    game_id, states = play(store, 6)
    assert [state["status"] for state in states] == ["running"] * 5 + ["finished"]
    before = mes_digest(store, game_id)
    with pytest.raises(GameFinished):
        run_shift(store, game_id)
    assert mes_digest(store, game_id) == before


def test_a_crash_while_creating_leaves_no_game(store, monkeypatch):  # criterion 39
    def crash(*_):
        raise KeyboardInterrupt

    monkeypatch.setattr("sim.store._insert_level", crash)
    with pytest.raises(KeyboardInterrupt):
        store.create(LEVEL)
    assert list(store.games_dir.iterdir()) == []


def test_games_are_independent(store: GameStore):  # criterion 10
    first, _ = play(store, 2)
    second, _ = play(store, 0)
    assert store.state(first)["shifts_run"] == 2
    assert store.state(second)["shifts_run"] == 0
