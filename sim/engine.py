"""The shift engine: plays one shift of one game and records it in the MES tables.

Same level, seed, shift number and orders always give the same shift.
"""

import hashlib
import math
import random
import sqlite3
from dataclasses import dataclass
from typing import Any

from sim.levels import LEVELS, Level
from sim.rules import Downtime, calculate_oee, dominant_symptom, station_status
from sim.store import GameFinished, GameStore, read_state

SHIFT_MINUTES = 480
PACKS_PER_MINUTE = 100
SHIFT_NAMES = ("T1", "T2", "T3")

# Material used by one pack. Film is not here: it is used by the roll, one per line and shift.
USE_PER_PACK = {"DOUGH": 0.06, "FILL": 0.03, "BOX": 1 / 24}

JAM_SEAL = "jam_seal"
MINOR_SYMPTOM = {"FORM": "feed_gap", "FLOW": "film_splice", "INSP": "case_misfeed"}


@dataclass(frozen=True)
class Stop:
    """A stop placed after `at` minutes of running time."""

    at: float
    event: Downtime


@dataclass(frozen=True)
class LineConditions:
    """What the shift holds for a line, drawn before looking at how much it has to produce."""

    stops: list[Stop]
    speed: float
    scrap_rates: dict[str, float]


def run_shift(store: GameStore, game_id: str) -> dict[str, Any]:
    """Advance the game by exactly one shift and return its new state."""
    with store.write(game_id) as conn:
        game = conn.execute("SELECT * FROM game").fetchone()
        if game["status"] == "finished":
            raise GameFinished(game_id)
        level = LEVELS[game["level_id"]]
        number = game["shifts_run"] + 1
        shift_id = _insert_shift(conn, number)

        rng = shift_random(level.level_id, game["seed"], number)
        abnormal: list[str] = []
        abnormal_events: list[Downtime] = []
        for (line_id,) in conn.execute("SELECT line_id FROM lines ORDER BY line_id").fetchall():
            # Each line has its own generator, so one line's plan never changes the other's luck.
            line_rng = random.Random(rng.getrandbits(64))
            stations, events = _run_line(conn, level, shift_id, line_id, line_rng)
            abnormal += stations
            abnormal_events += events

        if abnormal:
            _open_incident(conn, shift_id, abnormal, dominant_symptom(abnormal_events))
        conn.execute(
            "UPDATE game SET shifts_run = ?, status = ?",
            (number, "finished" if number == game["shift_count"] else "running"),
        )
        return read_state(conn)


def shift_random(level_id: str, seed: int, number: int) -> random.Random:
    """SHA-256 and not hash(): Python salts hash() of strings differently in every process."""
    digest = hashlib.sha256(f"{level_id}|{seed}|{number}".encode()).digest()
    return random.Random(int.from_bytes(digest))


def _run_line(
    conn: sqlite3.Connection, level: Level, shift_id: str, line_id: str, rng: random.Random
) -> tuple[list[str], list[Downtime]]:
    """Run one line. Returns its abnormal stations and their stops."""
    queue = conn.execute(
        """SELECT * FROM production_orders
           WHERE line_id = ? AND status IN ('planned', 'running') ORDER BY position""",
        (line_id,),
    ).fetchall()
    if not queue:
        _record_idle(conn, shift_id, line_id)
        return [], []

    film_lot = _next_lot(conn, "FILM")
    conditions = _draw_conditions(
        rng, line_id, film_is_bad=film_lot["lot_id"] == level.defective_film_lot
    )
    full_run = SHIFT_MINUTES - sum(stop.event.minutes for stop in conditions.stops)
    packs_per_minute = PACKS_PER_MINUTE * conditions.speed

    # The line stops when the shift ends or when its queue is done, whichever comes first.
    wanted = sum(order["quantity"] - order["produced"] for order in queue)
    total = math.floor(full_run * packs_per_minute)
    scrap = _scrap(total, conditions)
    good = total - sum(scrap.values())
    if good > wanted:
        good = wanted
        scrap = _scrap(good, conditions)
        total = good + sum(scrap.values())
    run_time = total / packs_per_minute

    stops = [stop for stop in conditions.stops if stop.at < run_time]
    events = [stop.event for stop in stops]
    planned_time = run_time + sum(event.minutes for event in events)

    _record_stops(conn, shift_id, stops)
    made = _fill_orders(conn, queue, good)
    _consume_materials(conn, shift_id, line_id, film_lot["lot_id"], made, total)
    _record_line(conn, shift_id, line_id, planned_time, run_time, total, good)

    abnormal = []
    for station_id, scrap_count in scrap.items():
        own = [event for event in events if event.station_id == station_id]
        rate = scrap_count / total
        status = station_status(own, rate, has_order=True)
        symptom = dominant_symptom(own) if status != "ok" else None
        _record_station(conn, shift_id, station_id, status, own, scrap_count, rate, symptom)
        if status != "ok":
            abnormal.append(station_id)
    return abnormal, [event for event in events if event.station_id in abnormal]


def _draw_conditions(rng: random.Random, line_id: str, film_is_bad: bool) -> LineConditions:
    full = SHIFT_MINUTES
    stops = []
    for code in rng.sample(sorted(MINOR_SYMPTOM), k=2):
        event = Downtime(f"{line_id}-{code}", MINOR_SYMPTOM[code], rng.randint(2, 6))
        stops.append(Stop(rng.uniform(0, full * 0.9), event))
    speed = rng.uniform(0.95, 0.98)
    scrap_rates = {f"{line_id}-{code}": rng.uniform(0.002, 0.006) for code in MINOR_SYMPTOM}

    if film_is_bad:
        # The seal does not hold on this film: the wrapper jams early and often, and leaks packs.
        flowpack = f"{line_id}-FLOW"
        for _ in range(4):
            event = Downtime(flowpack, JAM_SEAL, rng.randint(10, 18))
            stops.append(Stop(rng.uniform(0, full * 0.4), event))
        scrap_rates[flowpack] = rng.uniform(0.04, 0.06)

    return LineConditions(sorted(stops, key=lambda stop: stop.at), speed, scrap_rates)


def _scrap(packs: int, conditions: LineConditions) -> dict[str, int]:
    return {station: round(packs * rate) for station, rate in conditions.scrap_rates.items()}


def _insert_shift(conn: sqlite3.Connection, number: int) -> str:
    day, index = divmod(number - 1, len(SHIFT_NAMES))
    shift_id = f"D{day + 1:03d}-{SHIFT_NAMES[index]}"
    conn.execute(
        "INSERT INTO shifts VALUES (?, ?, ?, ?)", (shift_id, number, day + 1, SHIFT_NAMES[index])
    )
    return shift_id


def _record_idle(conn: sqlite3.Connection, shift_id: str, line_id: str) -> None:
    _record_line(conn, shift_id, line_id, planned_time=0, run_time=0, total=0, good=0)
    for code in MINOR_SYMPTOM:
        status = station_status([], 0, has_order=False)
        _record_station(conn, shift_id, f"{line_id}-{code}", status, [], 0, 0, None)


def _record_line(
    conn: sqlite3.Connection,
    shift_id: str,
    line_id: str,
    planned_time: float,
    run_time: float,
    total: int,
    good: int,
) -> None:
    oee = calculate_oee(planned_time, run_time, total, good, 1 / PACKS_PER_MINUTE)
    conn.execute(
        "INSERT INTO shift_metrics VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            f"SM-{shift_id}-{line_id}",
            shift_id,
            line_id,
            round(planned_time, 2),
            round(run_time, 2),
            total,
            good,
            oee.availability,
            oee.performance,
            oee.quality,
            oee.oee,
            round((total - good) / total, 4) if total else None,
        ),
    )


def _record_station(
    conn: sqlite3.Connection,
    shift_id: str,
    station_id: str,
    status: str,
    events: list[Downtime],
    scrap_count: int,
    scrap_rate: float,
    symptom: str | None,
) -> None:
    conn.execute(
        "INSERT INTO station_metrics VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            shift_id,
            station_id,
            status,
            sum(event.minutes for event in events),
            scrap_count,
            round(scrap_rate, 4),
            symptom,
        ),
    )


def _record_stops(conn: sqlite3.Connection, shift_id: str, stops: list[Stop]) -> None:
    elapsed_stops = 0
    number = _count(conn, "downtime_events")
    for stop in stops:
        number += 1
        event = stop.event
        conn.execute(
            "INSERT INTO downtime_events VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                f"DT-{number:04d}",
                shift_id,
                event.station_id,
                event.downtime_class,
                event.symptom,
                int(stop.at) + elapsed_stops,
                event.minutes,
            ),
        )
        elapsed_stops += event.minutes


def _fill_orders(
    conn: sqlite3.Connection, queue: list[sqlite3.Row], good: int
) -> list[tuple[str, int]]:
    """Give the good packs to the orders, first in the queue first."""
    made = []
    for order in queue:
        if good == 0:
            break
        packs = min(good, order["quantity"] - order["produced"])
        produced = order["produced"] + packs
        conn.execute(
            "UPDATE production_orders SET produced = ?, status = ? WHERE order_id = ?",
            (
                produced,
                "completed" if produced == order["quantity"] else "running",
                order["order_id"],
            ),
        )
        made.append((order["order_id"], packs))
        good -= packs
    return made


def _consume_materials(
    conn: sqlite3.Connection,
    shift_id: str,
    line_id: str,
    film_lot_id: str,
    made: list[tuple[str, int]],
    total: int,
) -> None:
    """Charge the material to the orders, scrap included, in proportion to their good packs."""
    good = sum(packs for _, packs in made)
    for order_id, packs in made:
        share = packs / good
        _take(conn, shift_id, line_id, order_id, film_lot_id, round(share, 4))
        for material, use in USE_PER_PACK.items():
            needed = round(total * share * use, 3)
            while needed > 0:
                lot = _next_lot(conn, material)
                quantity = min(needed, lot["remaining"])
                _take(conn, shift_id, line_id, order_id, lot["lot_id"], quantity)
                needed = round(needed - quantity, 3)
    _close_roll(conn, film_lot_id)


def _next_lot(conn: sqlite3.Connection, material: str) -> sqlite3.Row:
    """FIFO: the oldest lot of the material that still has stock."""
    lot = conn.execute(
        """SELECT * FROM material_lots WHERE material = ? AND remaining > 0
           ORDER BY received_order LIMIT 1""",
        (material,),
    ).fetchone()
    if lot is None:
        raise RuntimeError(f"level has too little {material} for its shifts")
    return lot


def _take(
    conn: sqlite3.Connection,
    shift_id: str,
    line_id: str,
    order_id: str,
    lot_id: str,
    quantity: float,
) -> None:
    conn.execute(
        """INSERT INTO material_consumption (shift_id, line_id, order_id, lot_id, quantity)
           VALUES (?, ?, ?, ?, ?)""",
        (shift_id, line_id, order_id, lot_id, quantity),
    )
    conn.execute(
        """UPDATE material_lots
           SET remaining = MAX(0, ROUND(remaining - :quantity, 4)),
               status = CASE WHEN ROUND(remaining - :quantity, 4) <= 0
                             THEN 'consumed' ELSE 'in_use' END
           WHERE lot_id = :lot_id""",
        {"quantity": quantity, "lot_id": lot_id},
    )


def _close_roll(conn: sqlite3.Connection, film_lot_id: str) -> None:
    """A line takes a whole roll, so drop the crumbs left by rounding the orders' shares."""
    conn.execute(
        """UPDATE material_lots
           SET remaining = ROUND(remaining),
               status = CASE WHEN ROUND(remaining) = 0 THEN 'consumed' ELSE 'in_use' END
           WHERE lot_id = ?""",
        (film_lot_id,),
    )


def _open_incident(
    conn: sqlite3.Connection, shift_id: str, station_ids: list[str], symptom: str
) -> None:
    incident_id = f"INC-{_count(conn, 'incidents') + 1:04d}"
    conn.execute(
        "INSERT INTO incidents (incident_id, shift_id, symptom) VALUES (?, ?, ?)",
        (incident_id, shift_id, symptom),
    )
    conn.executemany(
        "INSERT INTO incident_stations VALUES (?, ?)",
        [(incident_id, station_id) for station_id in station_ids],
    )


def _count(conn: sqlite3.Connection, table: str) -> int:
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
