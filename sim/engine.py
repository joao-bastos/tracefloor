"""The shift engine: plays one shift of one game and records it in the MES tables.

Same level, seed, shift number and orders always give the same shift.
"""

import hashlib
import math
import random
from dataclasses import dataclass
from decimal import Decimal
from typing import LiteralString

from sim.levels import LEVELS, Level
from sim.rules import Downtime, calculate_oee, dominant_symptom, station_status
from sim.store import Connection, GameFinished, GameStore, Row, insert, read_state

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


def run_shift(store: GameStore, game_id: str) -> Row:
    """Advance the game by exactly one shift and return its new state."""
    with store.write(game_id) as (conn, game):
        if game["status"] == "finished":
            raise GameFinished(game_id)
        number = game["shifts_run"] + 1
        _Shift(conn, game_id, LEVELS[game["level_id"]], number).run(game["seed"])
        conn.execute(
            "UPDATE app.games SET shifts_run = %s, status = %s WHERE game_id = %s",
            (number, "finished" if number == game["shift_count"] else "running", game_id),
        )
        return read_state(conn, game_id)


def shift_random(level_id: str, seed: int, number: int) -> random.Random:
    """SHA-256 and not hash(): Python salts hash() of strings differently in every process."""
    digest = hashlib.sha256(f"{level_id}|{seed}|{number}".encode()).digest()
    return random.Random(int.from_bytes(digest))


class _Shift:
    """One shift of one game. Every query and every row carries the game_id."""

    def __init__(self, conn: Connection, game_id: str, level: Level, number: int) -> None:
        day, index = divmod(number - 1, len(SHIFT_NAMES))
        self.conn = conn
        self.game_id = game_id
        self.level = level
        self.number = number
        self.day = day + 1
        self.name = SHIFT_NAMES[index]
        self.shift_id = f"D{self.day:03d}-{self.name}"

    def run(self, seed: int) -> None:
        self._insert(
            "mes.shifts",
            [{"number": self.number, "day": self.day, "shift": self.name}],
        )
        rng = shift_random(self.level.level_id, seed, self.number)
        abnormal: list[str] = []
        abnormal_events: list[Downtime] = []
        for line in self._all("SELECT line_id FROM mes.lines WHERE game_id = %s ORDER BY line_id"):
            # Each line has its own generator, so one line's plan never changes the other's luck.
            line_rng = random.Random(rng.getrandbits(64))
            stations, events = self._run_line(line["line_id"], line_rng)
            abnormal += stations
            abnormal_events += events
        if abnormal:
            self._open_incident(abnormal, dominant_symptom(abnormal_events))

    def _run_line(self, line_id: str, rng: random.Random) -> tuple[list[str], list[Downtime]]:
        """Run one line. Returns its abnormal stations and their stops."""
        queue = self._all(
            """SELECT * FROM mes.production_orders
               WHERE game_id = %s AND line_id = %s AND status IN ('planned', 'running')
               ORDER BY position""",
            line_id,
        )
        if not queue:
            self._record_idle(line_id)
            return [], []

        film_lot = self._next_lot("FILM")["lot_id"]
        film_is_bad = film_lot == self.level.defective_film_lot
        conditions = _draw_conditions(rng, line_id, film_is_bad)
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

        self._record_stops(stops)
        made = self._fill_orders(queue, good)
        self._consume_materials(line_id, film_lot, made, total)
        self._record_line(line_id, planned_time, run_time, total, good)

        abnormal = []
        rows = []
        for station_id, scrap_count in scrap.items():
            own = [event for event in events if event.station_id == station_id]
            rate = scrap_count / total
            status = station_status(own, rate, has_order=True)
            if status != "ok":
                abnormal.append(station_id)
            rows.append(
                {
                    "station_id": station_id,
                    "status": status,
                    "downtime_min": sum(event.minutes for event in own),
                    "scrap_count": scrap_count,
                    "scrap_rate": round(rate, 4),
                    "symptom": dominant_symptom(own) if status != "ok" else None,
                }
            )
        self._insert("mes.station_metrics", rows)
        return abnormal, [event for event in events if event.station_id in abnormal]

    def _record_idle(self, line_id: str) -> None:
        self._record_line(line_id, planned_time=0, run_time=0, total=0, good=0)
        self._insert(
            "mes.station_metrics",
            [
                {
                    "station_id": f"{line_id}-{code}",
                    "status": station_status([], 0, has_order=False),
                    "downtime_min": 0,
                    "scrap_count": 0,
                    "scrap_rate": 0,
                }
                for code in MINOR_SYMPTOM
            ],
        )

    def _record_line(
        self, line_id: str, planned_time: float, run_time: float, total: int, good: int
    ) -> None:
        oee = calculate_oee(planned_time, run_time, total, good, 1 / PACKS_PER_MINUTE)
        self._insert(
            "mes.shift_metrics",
            [
                {
                    "metric_id": f"SM-{self.shift_id}-{line_id}",
                    "line_id": line_id,
                    "planned_time": round(planned_time, 2),
                    "run_time": round(run_time, 2),
                    "total_count": total,
                    "good_count": good,
                    "availability": oee.availability,
                    "performance": oee.performance,
                    "quality": oee.quality,
                    "oee": oee.oee,
                    "scrap_rate": round((total - good) / total, 4) if total else None,
                }
            ],
        )

    def _record_stops(self, stops: list[Stop]) -> None:
        first = self._count("mes.downtime_events") + 1
        elapsed_stops = 0
        rows = []
        for number, stop in enumerate(stops, start=first):
            event = stop.event
            rows.append(
                {
                    "event_id": f"DT-{number:04d}",
                    "station_id": event.station_id,
                    "class": event.downtime_class,
                    "symptom": event.symptom,
                    "start_minute": int(stop.at) + elapsed_stops,
                    "minutes": event.minutes,
                }
            )
            elapsed_stops += event.minutes
        self._insert("mes.downtime_events", rows)

    def _fill_orders(self, queue: list[Row], good: int) -> list[tuple[str, int]]:
        """Give the good packs to the orders, first in the queue first."""
        made = []
        for order in queue:
            if good == 0:
                break
            packs = min(good, order["quantity"] - order["produced"])
            produced = order["produced"] + packs
            status = "completed" if produced == order["quantity"] else "running"
            self.conn.execute(
                """UPDATE mes.production_orders SET produced = %s, status = %s
                   WHERE game_id = %s AND order_id = %s""",
                (produced, status, self.game_id, order["order_id"]),
            )
            made.append((order["order_id"], packs))
            good -= packs
        return made

    def _consume_materials(
        self, line_id: str, film_lot: str, made: list[tuple[str, int]], total: int
    ) -> None:
        """Charge the material to the orders, scrap included, in proportion to their good packs."""
        good = sum(packs for _, packs in made)
        used: list[Row] = []
        roll = Decimal(1)
        for index, (order_id, packs) in enumerate(made, start=1):
            # The last order takes what is left of the roll, so the shares always add up to one.
            share = roll if index == len(made) else _decimal(packs / good)
            roll -= share
            used.append(self._take(line_id, order_id, film_lot, share))
            for material, use in USE_PER_PACK.items():
                needed = _decimal(total * packs / good * use)
                while needed > 0:
                    lot = self._next_lot(material)
                    quantity = min(needed, lot["remaining"])
                    used.append(self._take(line_id, order_id, lot["lot_id"], quantity))
                    needed -= quantity
        first = self._count("mes.material_consumption") + 1
        self._insert(
            "mes.material_consumption",
            [{"number": number} | row for number, row in enumerate(used, start=first)],
        )

    def _next_lot(self, material: str) -> Row:
        """FIFO: the oldest lot of the material that still has stock."""
        lots = self._all(
            """SELECT * FROM mes.material_lots
               WHERE game_id = %s AND material = %s AND remaining > 0
               ORDER BY received_order LIMIT 1""",
            material,
        )
        if not lots:
            raise RuntimeError(f"level has too little {material} for its shifts")
        return lots[0]

    def _take(self, line_id: str, order_id: str, lot_id: str, quantity: Decimal) -> Row:
        self.conn.execute(
            """UPDATE mes.material_lots
               SET remaining = remaining - %(quantity)s,
                   status = CASE WHEN remaining = %(quantity)s THEN 'consumed' ELSE 'in_use' END
               WHERE game_id = %(game_id)s AND lot_id = %(lot_id)s""",
            {"quantity": quantity, "game_id": self.game_id, "lot_id": lot_id},
        )
        return {"line_id": line_id, "order_id": order_id, "lot_id": lot_id, "quantity": quantity}

    def _open_incident(self, station_ids: list[str], symptom: str) -> None:
        incident_id = f"INC-{self._count('mes.incidents') + 1:04d}"
        self._insert("mes.incidents", [{"incident_id": incident_id, "symptom": symptom}])
        insert(
            self.conn,
            "mes.incident_stations",
            [
                {"game_id": self.game_id, "incident_id": incident_id, "station_id": station_id}
                for station_id in station_ids
            ],
        )

    def _insert(self, table: str, rows: list[Row]) -> None:
        keys = {"game_id": self.game_id, "shift_id": self.shift_id}
        insert(self.conn, table, [keys | row for row in rows])

    def _all(self, query: LiteralString, *params: object) -> list[Row]:
        """Rows of this game: the query's first parameter is always the game_id."""
        return self.conn.execute(query, (self.game_id, *params)).fetchall()

    def _count(self, table: str) -> int:
        query = f"SELECT COUNT(*) AS total FROM {table} WHERE game_id = %s"
        return self.conn.execute(query, (self.game_id,)).fetchone()["total"]


def _decimal(value: float) -> Decimal:
    return Decimal(str(round(value, 4)))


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
