"""The continuous 15-minute tick engine: runs ticks and shifts and records them in the MES tables.

Same level, seed, tick/shift sequence and actions always give the exact same MES tables (AD-026).
State for the active shift is buffered in memory across the ticks of one call and flushed cleanly
at shift/batch end so both 1-tick calls and 32-tick shifts stay fast and bit-for-bit identical.
"""

import hashlib
import math
import random
from dataclasses import dataclass
from decimal import Decimal
from typing import LiteralString

from sim.levels import PLAYABLE_LEVELS, Level
from sim.rules import (
    SHIFT_MINUTES,
    SHIFT_NAMES,
    TICK_MINUTES,
    TICKS_PER_SHIFT,
    Downtime,
    calculate_oee_from_ideal,
    dominant_symptom,
    station_live_status,
    station_status,
)
from sim.store import Connection, GameFinished, GameStore, Row, insert, read_state

PACKS_PER_MINUTE = 100

# Material used by one pack (S2 moves this to mes.sku_bom). Film is used by the roll per shift.
USE_PER_PACK = {"DOUGH": 0.06, "FILL": 0.03, "BOX": 1 / 24}
DEFAULT_LOT_SPEC: dict[str, tuple[Decimal, str]] = {
    "DOUGH": (Decimal("6000"), "kg"),
    "FILL": (Decimal("3000"), "kg"),
    "FILM": (Decimal("2"), "roll"),
    "BOX": (Decimal("4000"), "unit"),
}

JAM_SEAL = "jam_seal"
MATERIAL_SHORTAGE = "material_shortage"
MINOR_SYMPTOM = {"FORM": "feed_gap", "FLOW": "film_splice", "INSP": "case_misfeed"}
STATION_CODES = ("FORM", "FLOW", "INSP")


class InvalidSteps(Exception):
    pass


@dataclass(frozen=True)
class PlannedStop:
    tick_index: int
    offset_in_tick: int
    station_code: str
    symptom: str
    minutes: int


@dataclass(frozen=True)
class TickDraw:
    stops: tuple[PlannedStop, ...]
    speed: float
    scrap_rates: dict[str, float]


def run_shift(store: GameStore, game_id: str) -> Row:
    """Finish the current shift (or run a full 480-minute shift) via the 15-minute tick engine."""
    with store.write(game_id) as (conn, game):
        if game["status"] == "finished":
            raise GameFinished(game_id)
        current = _current_shift(conn, game_id)
        if current and current["status"] == "in_progress":
            steps = (SHIFT_MINUTES - current["elapsed_minutes"]) // TICK_MINUTES
        else:
            steps = TICKS_PER_SHIFT
        _advance_ticks(conn, game, steps)
        return read_state(conn, game_id)


def run_ticks(store: GameStore, game_id: str, steps: int = 1) -> Row:
    """Advance the game by `steps` 15-minute ticks (1..32) and return its new state."""
    if type(steps) is not int or not (1 <= steps <= TICKS_PER_SHIFT):
        raise InvalidSteps(steps)
    with store.write(game_id) as (conn, game):
        if game["status"] == "finished":
            raise GameFinished(game_id)
        _advance_ticks(conn, game, steps)
        return read_state(conn, game_id)


def shift_random(level_id: str, seed: int, number: int, *extra: object) -> random.Random:
    """SHA-256 and not hash(): Python salts hash() of strings differently in every process."""
    parts = "|".join(str(part) for part in (level_id, seed, number, *extra))
    digest = hashlib.sha256(parts.encode()).digest()
    return random.Random(int.from_bytes(digest))


def _current_shift(conn: Connection, game_id: str) -> Row | None:
    return conn.execute(
        "SELECT * FROM mes.shifts WHERE game_id = %s ORDER BY number DESC LIMIT 1",
        (game_id,),
    ).fetchone()


def _advance_ticks(conn: Connection, game: Row, steps: int) -> None:
    level = PLAYABLE_LEVELS[game["level_id"]]
    remaining = steps
    shifts_run = game["shifts_run"]
    shift_count = game["shift_count"]

    while remaining > 0:
        if shift_count is not None and shifts_run >= shift_count:
            break
        current = _current_shift(conn, game["game_id"])
        if current and current["status"] == "in_progress":
            number = current["number"]
            elapsed = current["elapsed_minutes"]
            is_new = False
        else:
            number = (current["number"] + 1) if current else 1
            elapsed = 0
            is_new = True

        ticks_left_in_shift = (SHIFT_MINUTES - elapsed) // TICK_MINUTES
        batch = min(remaining, ticks_left_in_shift)

        shift_runner = _Shift(conn, game, level, number)
        if is_new:
            shift_runner.open_shift()
        shift_runner.load_state()

        start_tick = elapsed // TICK_MINUTES
        for offset in range(batch):
            shift_runner.run_tick(start_tick + offset)

        new_elapsed = elapsed + batch * TICK_MINUTES
        completed = new_elapsed >= SHIFT_MINUTES
        shift_runner.flush(new_elapsed=new_elapsed, completed=completed)

        if completed:
            shift_runner.close_shift()
            shifts_run += 1
            new_status = (
                "finished" if shift_count is not None and shifts_run >= shift_count else "running"
            )
            conn.execute(
                "UPDATE app.games SET shifts_run = %s, status = %s WHERE game_id = %s",
                (shifts_run, new_status, game["game_id"]),
            )
        remaining -= batch


class _Shift:
    """One shift of one game, advanced 15 minutes at a time. Every row carries the game_id."""

    def __init__(self, conn: Connection, game: Row, level: Level, number: int) -> None:
        day, index = divmod(number - 1, len(SHIFT_NAMES))
        self.conn = conn
        self.game = game
        self.game_id = game["game_id"]
        self.level = level
        self.number = number
        self.day = day + 1
        self.name = SHIFT_NAMES[index]
        self.shift_id = f"D{self.day:03d}-{self.name}"
        self.seed = game["seed"]
        self.auto_replenish = bool(game["auto_replenish"])

        # Buffered shift state (loaded once per batch, flushed once at batch/shift end).
        self.lines: dict[str, Row] = {}
        self.queues: dict[str, list[Row]] = {}
        self.dirty_orders: dict[str, Row] = {}
        self.lots: list[Row] = []
        self.dirty_lots: set[str] = set()
        self.new_lots: list[Row] = []
        self.max_received_order: int = 0
        self.line_metrics: dict[str, Row] = {}
        self.station_metrics: dict[str, Row] = {}
        self.downtime_events: list[Row] = []
        self.new_events: list[Row] = []
        self.updated_events: dict[str, int] = {}
        self.next_event_num: int = 1
        self.consumptions: dict[tuple[str, str, str], Row] = {}
        self.new_consumptions: list[Row] = []
        self.dirty_consumptions: set[tuple[str, str, str]] = set()
        self.next_consumption_num: int = 1
        self.film_rebalance_targets: set[tuple[str, str]] = set()

    def open_shift(self) -> None:
        self._insert(
            "mes.shifts",
            [
                {
                    "number": self.number,
                    "day": self.day,
                    "shift": self.name,
                    "elapsed_minutes": 0,
                    "status": "in_progress",
                }
            ],
        )
        for line in self._all("SELECT line_id FROM mes.lines WHERE game_id = %s ORDER BY line_id"):
            line_id = line["line_id"]
            self._insert(
                "mes.shift_metrics",
                [
                    {
                        "metric_id": f"SM-{self.shift_id}-{line_id}",
                        "line_id": line_id,
                        "planned_time": 0.0,
                        "run_time": 0.0,
                        "ideal_run_time": 0.0,
                        "total_count": 0,
                        "good_count": 0,
                        "availability": None,
                        "performance": None,
                        "quality": None,
                        "oee": None,
                        "scrap_rate": None,
                    }
                ],
            )
            self._insert(
                "mes.station_metrics",
                [
                    {
                        "station_id": f"{line_id}-{code}",
                        "status": "idle",
                        "live_status": "idle",
                        "downtime_min": 0,
                        "scrap_count": 0,
                        "scrap_rate": 0.0,
                        "symptom": None,
                    }
                    for code in STATION_CODES
                ],
            )

    def load_state(self) -> None:
        for row in self._all("SELECT * FROM mes.lines WHERE game_id = %s ORDER BY line_id"):
            self.lines[row["line_id"]] = dict(row)
            self.queues[row["line_id"]] = []

        for row in self._all(
            """SELECT * FROM mes.production_orders
               WHERE game_id = %s AND status IN ('planned', 'running')
               ORDER BY line_id, position"""
        ):
            self.queues[row["line_id"]].append(dict(row))

        self.lots = [
            dict(r)
            for r in self._all(
                "SELECT * FROM mes.material_lots WHERE game_id = %s ORDER BY received_order"
            )
        ]
        self.max_received_order = max((r["received_order"] for r in self.lots), default=0)

        for row in self._all(
            "SELECT * FROM mes.shift_metrics WHERE game_id = %s AND shift_id = %s",
            self.shift_id,
        ):
            self.line_metrics[row["line_id"]] = dict(row)

        for row in self._all(
            "SELECT * FROM mes.station_metrics WHERE game_id = %s AND shift_id = %s",
            self.shift_id,
        ):
            self.station_metrics[row["station_id"]] = dict(row)

        self.downtime_events = [
            dict(r)
            for r in self._all(
                "SELECT * FROM mes.downtime_events WHERE game_id = %s AND shift_id = %s",
                self.shift_id,
            )
        ]
        self.next_event_num = self._count("mes.downtime_events") + 1

        for row in self._all(
            "SELECT * FROM mes.material_consumption WHERE game_id = %s AND shift_id = %s",
            self.shift_id,
        ):
            key = (row["line_id"], row["order_id"], row["lot_id"])
            self.consumptions[key] = dict(row)
        self.next_consumption_num = self.conn.execute(
            """SELECT COALESCE(MAX(number), 0) + 1 AS next
               FROM mes.material_consumption WHERE game_id = %s""",
            (self.game_id,),
        ).fetchone()["next"]

    def run_tick(self, tick_index: int) -> None:
        for line_id in sorted(self.lines):
            self._run_line_tick(line_id, tick_index)

    def flush(self, *, new_elapsed: int, completed: bool) -> None:
        # 1. New lots and updated lots.
        if self.new_lots:
            insert(self.conn, "mes.material_lots", self.new_lots)
        for lot in self.lots:
            if lot["lot_id"] in self.dirty_lots:
                self.conn.execute(
                    """UPDATE mes.material_lots SET remaining = %s, status = %s
                       WHERE game_id = %s AND lot_id = %s""",
                    (lot["remaining"], lot["status"], self.game_id, lot["lot_id"]),
                )

        # 2. Updated orders.
        for order in self.dirty_orders.values():
            self.conn.execute(
                """UPDATE mes.production_orders SET produced = %s, status = %s
                   WHERE game_id = %s AND order_id = %s""",
                (order["produced"], order["status"], self.game_id, order["order_id"]),
            )

        # 3. Downtime events (new + extended).
        if self.new_events:
            self._insert("mes.downtime_events", self.new_events)
        for event_id, minutes in self.updated_events.items():
            self.conn.execute(
                """UPDATE mes.downtime_events SET minutes = %s
                   WHERE game_id = %s AND event_id = %s""",
                (minutes, self.game_id, event_id),
            )

        # 4. Pack material consumption (new + aggregated updates).
        if self.new_consumptions:
            self._insert("mes.material_consumption", self.new_consumptions)
        for key in self.dirty_consumptions:
            row = self.consumptions[key]
            self.conn.execute(
                """UPDATE mes.material_consumption SET quantity = %s
                   WHERE game_id = %s AND number = %s""",
                (row["quantity"], self.game_id, row["number"]),
            )

        # 5. Rebalance mounted FILM rolls proportionally across orders produced under each roll.
        for line_id, film_lot_id in sorted(self.film_rebalance_targets):
            self._rebalance_film_consumption(line_id, film_lot_id)

        # 6. Line state, shift_metrics and station_metrics.
        for line_id, line in self.lines.items():
            self.conn.execute(
                """UPDATE mes.lines
                      SET active_stop_station_id = %s,
                          active_stop_event_id = %s,
                          active_stop_class = %s,
                          active_stop_symptom = %s,
                          active_stop_remaining_min = %s,
                          mounted_film_lot_id = %s,
                          mounted_film_shift_id = %s
                    WHERE game_id = %s AND line_id = %s""",
                (
                    line["active_stop_station_id"],
                    line["active_stop_event_id"],
                    line["active_stop_class"],
                    line["active_stop_symptom"],
                    line["active_stop_remaining_min"],
                    line["mounted_film_lot_id"],
                    line["mounted_film_shift_id"],
                    self.game_id,
                    line_id,
                ),
            )
            m = self.line_metrics[line_id]
            self.conn.execute(
                """UPDATE mes.shift_metrics
                      SET planned_time = %s, run_time = %s, ideal_run_time = %s,
                          total_count = %s, good_count = %s,
                          availability = %s, performance = %s, quality = %s,
                          oee = %s, scrap_rate = %s
                    WHERE game_id = %s AND shift_id = %s AND line_id = %s""",
                (
                    round(m["planned_time"], 4),
                    round(m["run_time"], 4),
                    m["ideal_run_time"],
                    m["total_count"],
                    m["good_count"],
                    m["availability"],
                    m["performance"],
                    m["quality"],
                    m["oee"],
                    m["scrap_rate"],
                    self.game_id,
                    self.shift_id,
                    line_id,
                ),
            )

        for station_id, sm in self.station_metrics.items():
            self.conn.execute(
                """UPDATE mes.station_metrics
                      SET status = %s, live_status = %s, downtime_min = %s,
                          scrap_count = %s, scrap_rate = %s, symptom = %s
                    WHERE game_id = %s AND shift_id = %s AND station_id = %s""",
                (
                    sm["status"],
                    sm["live_status"],
                    sm["downtime_min"],
                    sm["scrap_count"],
                    sm["scrap_rate"],
                    sm["symptom"],
                    self.game_id,
                    self.shift_id,
                    station_id,
                ),
            )

        # 7. Shift progress.
        self.conn.execute(
            """UPDATE mes.shifts SET elapsed_minutes = %s, status = %s
               WHERE game_id = %s AND shift_id = %s""",
            (new_elapsed, "completed" if completed else "in_progress", self.game_id, self.shift_id),
        )

    def close_shift(self) -> None:
        mounted_lots = {
            line["mounted_film_lot_id"]
            for line in self.lines.values()
            if line["mounted_film_lot_id"] is not None
        }
        self.conn.execute(
            """UPDATE mes.lines
                  SET mounted_film_lot_id = NULL,
                      mounted_film_shift_id = NULL,
                      active_stop_event_id = NULL
                WHERE game_id = %s""",
            (self.game_id,),
        )
        for lot_id in sorted(mounted_lots):
            self._finalize_film_lot_if_empty(lot_id)

        abnormal_ids = sorted(
            sid for sid, sm in self.station_metrics.items() if sm["status"] in ("alert", "stopped")
        )
        if not abnormal_ids:
            return
        abnormal_set = set(abnormal_ids)
        events = [
            Downtime(e["station_id"], e["symptom"], e["minutes"], e["class"])
            for e in self.downtime_events
            if e["station_id"] in abnormal_set
        ]
        self._open_incident(abnormal_ids, dominant_symptom(events))

    def _run_line_tick(self, line_id: str, tick_index: int) -> None:
        line = self.lines[line_id]
        tick_start = tick_index * TICK_MINUTES
        tick_end = tick_start + TICK_MINUTES
        queue = [o for o in self.queues[line_id] if o["status"] in ("planned", "running")]
        self.queues[line_id] = queue

        if not queue:
            self._update_station_metrics_for_line(
                line_id,
                tick_scrap=dict.fromkeys(STATION_CODES, 0),
                tick_unplanned_stations=set(),
                starved=False,
                has_order_in_tick=False,
            )
            return

        film_lot_id = line["mounted_film_lot_id"]
        if film_lot_id is None or line["mounted_film_shift_id"] != self.shift_id:
            film_lot_id = self._mount_film(line_id)

        if film_lot_id is None:
            self._record_new_stop(
                f"{line_id}-FORM", "unplanned", MATERIAL_SHORTAGE, tick_start, TICK_MINUTES
            )
            self._accumulate_line_metrics(
                line_id,
                planned_delta=float(TICK_MINUTES),
                run_delta=0.0,
                total_delta=0,
                good_delta=0,
            )
            self._update_station_metrics_for_line(
                line_id,
                tick_scrap=dict.fromkeys(STATION_CODES, 0),
                tick_unplanned_stations={f"{line_id}-FORM"},
                starved=True,
                has_order_in_tick=True,
            )
            return

        film_is_bad = (
            self.level.defective_film_lot is not None
            and film_lot_id == self.level.defective_film_lot
        )
        draw = _tick_draw(
            self.level.level_id,
            self.seed,
            self.number,
            line_id,
            tick_index,
            film_is_bad=film_is_bad,
            is_sandbox=self.level.mode == "sandbox",
        )
        packs_per_minute = PACKS_PER_MINUTE * draw.speed
        cursor = tick_start
        unplanned_stations: set[str] = set()
        unplanned_minutes_in_tick = 0
        starved = False

        # 1. Continue any active stop persisted from a previous tick.
        active_rem = int(line["active_stop_remaining_min"] or 0)
        active_station = line["active_stop_station_id"]
        active_event_id = line["active_stop_event_id"]
        active_class = line["active_stop_class"] or "unplanned"
        active_symptom = line["active_stop_symptom"]
        if active_rem > 0 and active_station and active_symptom:
            take = min(active_rem, tick_end - cursor)
            if active_event_id:
                self._extend_stop(active_event_id, take)
            else:
                active_event_id = self._record_new_stop(
                    active_station, active_class, active_symptom, cursor, take
                )
            active_rem -= take
            cursor += take
            if active_class == "unplanned":
                unplanned_minutes_in_tick += take
                unplanned_stations.add(active_station)
            if active_rem == 0:
                self._clear_active_stop(line)
            else:
                self._set_active_stop(
                    line, active_station, active_event_id, active_class, active_symptom, active_rem
                )

        # 2. Run scheduled stops in [cursor, tick_end) keeping cursor strictly monotonic.
        wanted = sum(order["quantity"] - order["produced"] for order in queue)
        remaining_window = tick_end - cursor
        tick_stops = list(draw.stops) if active_rem == 0 and remaining_window > 0 else []

        run_minutes_available = 0.0
        if tick_stops:
            est_scrap_ratio = sum(draw.scrap_rates.values())
            est_needed_run = wanted / max(1.0, packs_per_minute * (1.0 - est_scrap_ratio))
            for stop in tick_stops:
                if cursor >= tick_end or run_minutes_available >= est_needed_run:
                    break
                stop_at = max(cursor, tick_start + stop.offset_in_tick)
                if stop_at >= tick_end:
                    break
                pre_run = stop_at - cursor
                if run_minutes_available + pre_run >= est_needed_run:
                    run_minutes_available = est_needed_run
                    cursor = tick_end
                    break
                run_minutes_available += pre_run
                cursor = stop_at

                take = min(stop.minutes, tick_end - cursor)
                station_id = f"{line_id}-{stop.station_code}"
                event_id = self._record_new_stop(
                    station_id, "unplanned", stop.symptom, cursor, take
                )
                unplanned_minutes_in_tick += take
                unplanned_stations.add(station_id)
                cursor += take
                if stop.minutes > take:
                    self._set_active_stop(
                        line,
                        station_id,
                        event_id,
                        "unplanned",
                        stop.symptom,
                        stop.minutes - take,
                    )
                    break
            if cursor < tick_end and int(line["active_stop_remaining_min"] or 0) == 0:
                run_minutes_available += tick_end - cursor
        else:
            run_minutes_available = float(remaining_window)

        # 3. Produce packs during run_minutes_available, bounded by queue demand and stock.
        total = math.floor(run_minutes_available * packs_per_minute)
        scrap_by_code = _scrap_by_code(total, draw.scrap_rates)
        good = max(0, total - sum(scrap_by_code.values()))
        if good > wanted:
            good = wanted
            scrap_by_code = _scrap_by_code(good, draw.scrap_rates)
            total = good + sum(scrap_by_code.values())

        if total > 0:
            max_total = self._max_producible_packs(total)
            if max_total < total:
                starved = True
                actual_run = max_total / packs_per_minute if max_total > 0 else 0.0
                shortage_min = max(1, round(run_minutes_available - actual_run))
                shortage_start = max(tick_start, tick_end - shortage_min)
                shortage_min = tick_end - shortage_start
                if shortage_min > 0:
                    self._record_new_stop(
                        f"{line_id}-FORM",
                        "unplanned",
                        MATERIAL_SHORTAGE,
                        shortage_start,
                        shortage_min,
                    )
                    unplanned_minutes_in_tick += shortage_min
                    unplanned_stations.add(f"{line_id}-FORM")
                total = max_total
                scrap_by_code = _scrap_by_code(total, draw.scrap_rates)
                good = max(0, total - sum(scrap_by_code.values()))
                if good > wanted:
                    good = wanted
                    total = good + sum(scrap_by_code.values())

        actual_run_time = total / packs_per_minute if total > 0 else 0.0
        planned_delta = actual_run_time + unplanned_minutes_in_tick

        if good > 0:
            made = self._fill_orders(queue, good)
            self._consume_pack_materials(line_id, made, total)
            for order_id, _ in made:
                self._ensure_film_consumption_row(line_id, order_id, film_lot_id)
            self.film_rebalance_targets.add((line_id, film_lot_id))

        self._accumulate_line_metrics(
            line_id,
            planned_delta=planned_delta,
            run_delta=actual_run_time,
            total_delta=total,
            good_delta=good,
        )
        self._update_station_metrics_for_line(
            line_id,
            tick_scrap=scrap_by_code,
            tick_unplanned_stations=unplanned_stations,
            starved=starved,
            has_order_in_tick=True,
        )

    def _set_active_stop(
        self,
        line: Row,
        station_id: str,
        event_id: str,
        downtime_class: str,
        symptom: str,
        remaining_min: int,
    ) -> None:
        line["active_stop_station_id"] = station_id
        line["active_stop_event_id"] = event_id
        line["active_stop_class"] = downtime_class
        line["active_stop_symptom"] = symptom
        line["active_stop_remaining_min"] = remaining_min

    def _clear_active_stop(self, line: Row) -> None:
        line["active_stop_station_id"] = None
        line["active_stop_event_id"] = None
        line["active_stop_class"] = None
        line["active_stop_symptom"] = None
        line["active_stop_remaining_min"] = 0

    def _record_new_stop(
        self, station_id: str, downtime_class: str, symptom: str, start_minute: int, minutes: int
    ) -> str:
        event_id = f"DT-{self.next_event_num:04d}"
        self.next_event_num += 1
        row = {
            "event_id": event_id,
            "station_id": station_id,
            "class": downtime_class,
            "symptom": symptom,
            "start_minute": start_minute,
            "minutes": minutes,
        }
        self.downtime_events.append(row)
        self.new_events.append(row)
        return event_id

    def _extend_stop(self, event_id: str, extra_minutes: int) -> None:
        for ev in self.downtime_events:
            if ev["event_id"] == event_id:
                ev["minutes"] += extra_minutes
                if ev not in self.new_events:
                    self.updated_events[event_id] = ev["minutes"]
                return

    def _accumulate_line_metrics(
        self,
        line_id: str,
        *,
        planned_delta: float,
        run_delta: float,
        total_delta: int,
        good_delta: int,
    ) -> None:
        m = self.line_metrics[line_id]
        m["planned_time"] = round(m["planned_time"] + planned_delta, 4)
        m["run_time"] = round(m["run_time"] + run_delta, 4)
        m["ideal_run_time"] = m["ideal_run_time"] + (total_delta / PACKS_PER_MINUTE)
        m["total_count"] += total_delta
        m["good_count"] += good_delta
        oee = calculate_oee_from_ideal(
            m["planned_time"], m["run_time"], m["total_count"], m["good_count"], m["ideal_run_time"]
        )
        m["availability"] = oee.availability
        m["performance"] = oee.performance
        m["quality"] = oee.quality
        m["oee"] = oee.oee
        m["scrap_rate"] = (
            round((m["total_count"] - m["good_count"]) / m["total_count"], 4)
            if m["total_count"]
            else None
        )

    def _update_station_metrics_for_line(
        self,
        line_id: str,
        *,
        tick_scrap: dict[str, int],
        tick_unplanned_stations: set[str],
        starved: bool,
        has_order_in_tick: bool,
    ) -> None:
        m = self.line_metrics[line_id]
        shift_total = m["total_count"]
        line_had_work = m["planned_time"] > 0 or has_order_in_tick

        for code in STATION_CODES:
            station_id = f"{line_id}-{code}"
            sm = self.station_metrics[station_id]
            sm["scrap_count"] += tick_scrap.get(code, 0)
            sm["scrap_rate"] = round(sm["scrap_count"] / shift_total, 4) if shift_total > 0 else 0.0

            events = [
                Downtime(e["station_id"], e["symptom"], e["minutes"], e["class"])
                for e in self.downtime_events
                if e["station_id"] == station_id
            ]
            sm["downtime_min"] = sum(e.minutes for e in events)
            sm["status"] = station_status(events, sm["scrap_rate"], has_order=line_had_work)
            sm["symptom"] = (
                dominant_symptom(events) if sm["status"] in ("alert", "stopped") else None
            )
            sm["live_status"] = station_live_status(
                has_order=has_order_in_tick,
                starved=starved and code == "FORM",
                unplanned_stop_in_tick=station_id in tick_unplanned_stations,
            )

    def _fill_orders(self, queue: list[Row], good: int) -> list[tuple[str, int]]:
        made = []
        for order in queue:
            if good == 0:
                break
            packs = min(good, order["quantity"] - order["produced"])
            order["produced"] += packs
            order["status"] = "completed" if order["produced"] == order["quantity"] else "running"
            self.dirty_orders[order["order_id"]] = order
            made.append((order["order_id"], packs))
            good -= packs
        return made

    def _mount_film(self, line_id: str) -> str | None:
        lot = self._next_lot("FILM", min_qty=Decimal("1"))
        if lot is None:
            return None
        lot["remaining"] -= Decimal("1")
        # Stays 'in_use' while mounted on any line even when remaining == 0 (AD-028).
        lot["status"] = "in_use"
        self.dirty_lots.add(lot["lot_id"])
        line = self.lines[line_id]
        line["mounted_film_lot_id"] = lot["lot_id"]
        line["mounted_film_shift_id"] = self.shift_id
        return lot["lot_id"]

    def _finalize_film_lot_if_empty(self, lot_id: str) -> None:
        still_mounted = self.conn.execute(
            """SELECT 1 FROM mes.lines
               WHERE game_id = %s AND mounted_film_lot_id = %s LIMIT 1""",
            (self.game_id, lot_id),
        ).fetchone()
        if still_mounted:
            return
        self.conn.execute(
            """UPDATE mes.material_lots
                  SET status = 'consumed'
                WHERE game_id = %s AND lot_id = %s AND remaining = 0 AND status = 'in_use'""",
            (self.game_id, lot_id),
        )

    def _ensure_film_consumption_row(self, line_id: str, order_id: str, film_lot_id: str) -> None:
        """Reserve the film consumption row's `number` in deterministic tick order."""
        key = (line_id, order_id, film_lot_id)
        if key not in self.consumptions:
            row = {
                "number": self.next_consumption_num,
                "line_id": line_id,
                "order_id": order_id,
                "lot_id": film_lot_id,
                "quantity": Decimal("0.0000"),
            }
            self.next_consumption_num += 1
            self.consumptions[key] = row
            self.new_consumptions.append(row)

    def _rebalance_film_consumption(self, line_id: str, film_lot_id: str) -> None:
        """Distribute the mounted 1.0000 roll proportionally across orders produced on this line."""
        rows = self._all(
            """SELECT c.order_id, SUM(c.quantity) AS weight
               FROM mes.material_consumption c
               JOIN mes.material_lots l USING (game_id, lot_id)
               WHERE c.game_id = %s AND c.shift_id = %s AND c.line_id = %s AND l.material = 'DOUGH'
               GROUP BY c.order_id ORDER BY c.order_id""",
            self.shift_id,
            line_id,
        )
        if not rows:
            return
        existing_rows = {
            r["order_id"]: r["number"]
            for r in self._all(
                """SELECT order_id, number FROM mes.material_consumption
                   WHERE game_id = %s AND shift_id = %s AND line_id = %s AND lot_id = %s""",
                self.shift_id,
                line_id,
                film_lot_id,
            )
        }
        total_weight = sum(row["weight"] for row in rows)
        roll = Decimal("1.0000")
        next_num = self.conn.execute(
            """SELECT COALESCE(MAX(number), 0) + 1 AS next
               FROM mes.material_consumption WHERE game_id = %s""",
            (self.game_id,),
        ).fetchone()["next"]
        inserts = []
        for idx, row in enumerate(rows, start=1):
            share = roll if idx == len(rows) else _decimal(float(row["weight"] / total_weight))
            roll -= share
            existing_num = existing_rows.get(row["order_id"])
            if existing_num is not None:
                self.conn.execute(
                    """UPDATE mes.material_consumption SET quantity = %s
                       WHERE game_id = %s AND number = %s""",
                    (share, self.game_id, existing_num),
                )
            else:
                inserts.append(
                    {
                        "number": next_num,
                        "line_id": line_id,
                        "order_id": row["order_id"],
                        "lot_id": film_lot_id,
                        "quantity": share,
                    }
                )
                next_num += 1
        if inserts:
            self._insert("mes.material_consumption", inserts)

    def _max_producible_packs(self, desired_total: int) -> int:
        if self.auto_replenish:
            return desired_total
        cap = desired_total
        for material, use in USE_PER_PACK.items():
            avail = sum(
                float(lot["remaining"])
                for lot in self.lots
                if lot["material"] == material and lot["status"] in ("released", "in_use")
            )
            cap = min(cap, math.floor(avail / use))
        return max(0, cap)

    def _consume_pack_materials(
        self, line_id: str, made: list[tuple[str, int]], total: int
    ) -> None:
        good = sum(packs for _, packs in made)
        for order_id, packs in made:
            for material, use in USE_PER_PACK.items():
                needed = _decimal(total * packs / good * use)
                while needed > 0:
                    lot = self._next_lot(material)
                    if lot is None:
                        break
                    quantity = min(needed, lot["remaining"])
                    self._take(line_id, order_id, lot, quantity)
                    needed -= quantity

    def _next_lot(self, material: str, min_qty: Decimal = Decimal("0")) -> Row | None:
        for lot in self.lots:
            if lot["material"] != material or lot["status"] not in ("released", "in_use"):
                continue
            if min_qty > 0 and lot["remaining"] >= min_qty:
                return lot
            if min_qty == 0 and lot["remaining"] > 0:
                return lot
        if not self.auto_replenish:
            return None
        return self._create_replenishment_lot(material)

    def _create_replenishment_lot(self, material: str) -> Row:
        qty, unit = DEFAULT_LOT_SPEC[material]
        self.max_received_order += 1
        prefix = f"LOT-{material}-"
        max_num = max(
            (
                int(lot["lot_id"].removeprefix(prefix))
                for lot in self.lots
                if lot["material"] == material
            ),
            default=0,
        )
        row: Row = {
            "game_id": self.game_id,
            "lot_id": f"{prefix}{max_num + 1:04d}",
            "material": material,
            "quantity": qty,
            "remaining": qty,
            "unit": unit,
            "received_order": self.max_received_order,
            "status": "released",
        }
        self.lots.append(row)
        self.new_lots.append(row)
        return row

    def _take(self, line_id: str, order_id: str, lot: Row, quantity: Decimal) -> None:
        lot["remaining"] -= quantity
        lot["status"] = "consumed" if lot["remaining"] == 0 else "in_use"
        self.dirty_lots.add(lot["lot_id"])

        key = (line_id, order_id, lot["lot_id"])
        existing = self.consumptions.get(key)
        if existing is not None:
            existing["quantity"] += quantity
            if existing not in self.new_consumptions:
                self.dirty_consumptions.add(key)
        else:
            row = {
                "number": self.next_consumption_num,
                "line_id": line_id,
                "order_id": order_id,
                "lot_id": lot["lot_id"],
                "quantity": quantity,
            }
            self.next_consumption_num += 1
            self.consumptions[key] = row
            self.new_consumptions.append(row)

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


def _scrap_by_code(packs: int, scrap_rates: dict[str, float]) -> dict[str, int]:
    return {code: round(packs * rate) for code, rate in scrap_rates.items()}


def _tick_draw(
    level_id: str,
    seed: int,
    shift_number: int,
    line_id: str,
    tick_index: int,
    *,
    film_is_bad: bool,
    is_sandbox: bool,
) -> TickDraw:
    """Pure deterministic draw for one (shift, line, tick), independent of step size."""
    shift_rng = shift_random(level_id, seed, shift_number, line_id)
    tick_rng = shift_random(level_id, seed, shift_number, line_id, tick_index)

    stops: list[PlannedStop] = []

    if is_sandbox:
        speed = tick_rng.uniform(0.91, 0.99)
        scrap_rates = {code: tick_rng.uniform(0.002, 0.008) for code in STATION_CODES}
        roll = tick_rng.random()
        if roll < 0.025:
            code = tick_rng.choice(STATION_CODES)
            stops.append(
                PlannedStop(
                    tick_index=tick_index,
                    offset_in_tick=tick_rng.randint(2, 12),
                    station_code=code,
                    symptom=MINOR_SYMPTOM[code],
                    minutes=tick_rng.randint(16, 26),
                )
            )
        elif roll < 0.11:
            code = tick_rng.choice(STATION_CODES)
            stops.append(
                PlannedStop(
                    tick_index=tick_index,
                    offset_in_tick=tick_rng.randint(0, 9),
                    station_code=code,
                    symptom=MINOR_SYMPTOM[code],
                    minutes=tick_rng.randint(3, 8),
                )
            )
        if tick_rng.random() < 0.06:
            spike_code = tick_rng.choice(STATION_CODES)
            scrap_rates[spike_code] = tick_rng.uniform(0.035, 0.06)
    else:
        minor_codes = shift_rng.sample(sorted(MINOR_SYMPTOM), k=2)
        minor_ticks = shift_rng.sample(range(TICKS_PER_SHIFT - 1), k=2)
        for code, t_idx in zip(minor_codes, minor_ticks, strict=True):
            dur = shift_rng.randint(2, 6)
            off = shift_rng.randint(0, TICK_MINUTES - dur)
            if t_idx == tick_index:
                stops.append(PlannedStop(t_idx, off, code, MINOR_SYMPTOM[code], dur))
        speed = tick_rng.uniform(0.95, 0.98)
        scrap_rates = {code: tick_rng.uniform(0.002, 0.006) for code in STATION_CODES}

    if film_is_bad:
        bad_rng = shift_random(level_id, seed, shift_number, line_id, "seal")
        jam_ticks = sorted(bad_rng.sample(range(1, 15, 2), k=4))
        for t_idx in jam_ticks:
            dur = bad_rng.randint(10, 18)
            off = bad_rng.randint(0, 6)
            if t_idx == tick_index:
                stops.append(PlannedStop(t_idx, off, "FLOW", JAM_SEAL, dur))
        scrap_rates["FLOW"] = tick_rng.uniform(0.04, 0.06)

    stops.sort(key=lambda s: s.offset_in_tick)
    return TickDraw(tuple(stops), speed, scrap_rates)
