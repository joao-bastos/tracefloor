"""The continuous 15-minute tick engine: runs ticks and shifts and records them in the MES tables.

Same level, seed, tick/shift sequence and actions always give the exact same MES tables (AD-026).
Recipes (ideal_rate_ppm, setup_minutes, BOM) are read from Postgres (AD-027).
"""

import hashlib
import math
import random
from dataclasses import dataclass
from decimal import Decimal
from typing import LiteralString

from sim.levels import PLAYABLE_LEVELS, Level
from sim.recipes import load_recipes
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

DEFAULT_LOT_SPEC: dict[str, tuple[Decimal, str]] = {
    "DOUGH": (Decimal("6000"), "kg"),
    "FILL": (Decimal("3000"), "kg"),
    "FILM": (Decimal("2"), "roll"),
    "BOX": (Decimal("4000"), "unit"),
}

JAM_SEAL = "jam_seal"
CHANGEOVER_SETUP = "changeover_setup"
OPERATOR_PAUSE = "operator_pause"
PLANNED_MAINTENANCE = "planned_maintenance"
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


def _bom_per_pack(recipe: Row) -> dict[str, float]:
    return {
        item["material"]: float(item["quantity"])
        for item in recipe["bom"]
        if item["basis"] == "per_pack"
    }


def _bom_film_rolls(recipe: Row) -> int:
    for item in recipe["bom"]:
        if item["material"] == "FILM":
            return max(1, int(item["quantity"]))
    return 1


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

        self.recipes: dict[str, Row] = {}
        self.lines: dict[str, Row] = {}
        self.stations: dict[str, Row] = {}
        self.allocations: dict[tuple[str, str], str] = {}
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
        self.recipes = load_recipes(self.conn, self.game_id)
        for row in self._all("SELECT * FROM mes.lines WHERE game_id = %s ORDER BY line_id"):
            self.lines[row["line_id"]] = dict(row)
            self.queues[row["line_id"]] = []

        for row in self._all("SELECT * FROM mes.stations WHERE game_id = %s ORDER BY station_id"):
            self.stations[row["station_id"]] = dict(row)

        self.allocations = {
            (row["line_id"], row["material"]): row["lot_id"]
            for row in self._all(
                "SELECT line_id, material, lot_id FROM mes.line_lot_allocations WHERE game_id = %s"
            )
        }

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
        if self.new_lots:
            insert(self.conn, "mes.material_lots", self.new_lots)
        for lot in self.lots:
            if lot["lot_id"] in self.dirty_lots:
                self.conn.execute(
                    """UPDATE mes.material_lots SET remaining = %s, status = %s
                       WHERE game_id = %s AND lot_id = %s""",
                    (lot["remaining"], lot["status"], self.game_id, lot["lot_id"]),
                )
                if lot["status"] == "consumed":
                    self.conn.execute(
                        """DELETE FROM mes.line_lot_allocations
                           WHERE game_id = %s AND lot_id = %s""",
                        (self.game_id, lot["lot_id"]),
                    )

        for order in self.dirty_orders.values():
            self.conn.execute(
                """UPDATE mes.production_orders SET produced = %s, status = %s
                   WHERE game_id = %s AND order_id = %s""",
                (order["produced"], order["status"], self.game_id, order["order_id"]),
            )

        if self.new_events:
            self._insert("mes.downtime_events", self.new_events)
        for event_id, minutes in self.updated_events.items():
            self.conn.execute(
                """UPDATE mes.downtime_events SET minutes = %s
                   WHERE game_id = %s AND event_id = %s""",
                (minutes, self.game_id, event_id),
            )

        if self.new_consumptions:
            self._insert("mes.material_consumption", self.new_consumptions)
        for key in self.dirty_consumptions:
            row = self.consumptions[key]
            self.conn.execute(
                """UPDATE mes.material_consumption SET quantity = %s
                   WHERE game_id = %s AND number = %s""",
                (row["quantity"], self.game_id, row["number"]),
            )

        for line_id, film_lot_id in sorted(self.film_rebalance_targets):
            self._rebalance_film_consumption(line_id, film_lot_id)

        for line_id, line in self.lines.items():
            self.conn.execute(
                """UPDATE mes.lines
                      SET active_stop_station_id = %s,
                          active_stop_event_id = %s,
                          active_stop_class = %s,
                          active_stop_symptom = %s,
                          active_stop_remaining_min = %s,
                          mounted_film_lot_id = %s,
                          mounted_film_shift_id = %s,
                          last_sku_id = %s,
                          setup_remaining_min = %s,
                          setup_target_sku_id = %s
                    WHERE game_id = %s AND line_id = %s""",
                (
                    line["active_stop_station_id"],
                    line["active_stop_event_id"],
                    line["active_stop_class"],
                    line["active_stop_symptom"],
                    line["active_stop_remaining_min"],
                    line["mounted_film_lot_id"],
                    line["mounted_film_shift_id"],
                    line["last_sku_id"],
                    line["setup_remaining_min"],
                    line["setup_target_sku_id"],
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

        for station_id, st in self.stations.items():
            self.conn.execute(
                """UPDATE mes.stations
                      SET maintenance_remaining_min = %s, tuned_until_shift = %s
                    WHERE game_id = %s AND station_id = %s""",
                (
                    st["maintenance_remaining_min"],
                    st["tuned_until_shift"],
                    self.game_id,
                    station_id,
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
                paused=False,
                maintenance_station=None,
                in_setup=False,
                starved=False,
                has_order_in_tick=False,
            )
            return

        # Strict precedence 1: operator pause freezes setup, maintenance and active stops (crit 26).
        if line["paused"]:
            # Detach active_stop_event_id so resuming after pause opens a new non-overlapping event.
            line["active_stop_event_id"] = None
            self._record_new_stop(
                f"{line_id}-FORM", "planned", OPERATOR_PAUSE, tick_start, TICK_MINUTES
            )
            self._update_station_metrics_for_line(
                line_id,
                tick_scrap=dict.fromkeys(STATION_CODES, 0),
                tick_unplanned_stations=set(),
                paused=True,
                maintenance_station=None,
                in_setup=False,
                starved=False,
                has_order_in_tick=True,
            )
            return

        cursor: float = float(tick_start)
        last_ev_end = tick_start
        unplanned_stations: set[str] = set()
        unplanned_minutes_in_tick = 0
        maintenance_station: str | None = None
        in_setup = False
        starved = False
        tick_scrap = dict.fromkeys(STATION_CODES, 0)
        tick_run_time = 0.0
        tick_ideal_run = 0.0
        tick_total = 0
        tick_good = 0

        # Strict precedence 2: scheduled maintenance on one station of the line (criterion 28).
        maint_st = next(
            (
                self.stations[f"{line_id}-{code}"]
                for code in STATION_CODES
                if self.stations[f"{line_id}-{code}"]["maintenance_remaining_min"] > 0
            ),
            None,
        )
        if maint_st is not None:
            line["active_stop_event_id"] = None
            take = min(int(maint_st["maintenance_remaining_min"]), tick_end - tick_start)
            self._record_new_stop(
                maint_st["station_id"], "planned", PLANNED_MAINTENANCE, tick_start, take
            )
            maintenance_station = maint_st["station_id"]
            maint_st["maintenance_remaining_min"] -= take
            if maint_st["maintenance_remaining_min"] == 0:
                maint_st["tuned_until_shift"] = self.number + 2
            cursor = float(tick_start + take)
            last_ev_end = tick_start + take

        # Strict precedence 3: continue any active stop persisted from a previous tick.
        active_rem = int(line["active_stop_remaining_min"] or 0)
        active_station = line["active_stop_station_id"]
        active_event_id = line["active_stop_event_id"]
        active_class = line["active_stop_class"] or "unplanned"
        active_symptom = line["active_stop_symptom"]
        if cursor < tick_end and active_rem > 0 and active_station and active_symptom:
            start_min = int(cursor)
            take = min(active_rem, tick_end - start_min)
            if active_event_id:
                self._extend_stop(active_event_id, take)
            else:
                active_event_id = self._record_new_stop(
                    active_station, active_class, active_symptom, start_min, take
                )
            active_rem -= take
            cursor = float(start_min + take)
            last_ev_end = start_min + take
            if active_class == "unplanned":
                unplanned_minutes_in_tick += take
                unplanned_stations.add(active_station)
            if active_rem == 0:
                self._clear_active_stop(line)
            else:
                self._set_active_stop(
                    line, active_station, active_event_id, active_class, active_symptom, active_rem
                )

        # Strict precedence 4: continue any active setup persisted from a previous tick.
        if int(line["setup_remaining_min"] or 0) > 0:
            next_sku = queue[0]["sku_id"]
            if next_sku == line["last_sku_id"]:
                line["setup_remaining_min"] = 0
                line["setup_target_sku_id"] = None
            elif line["setup_target_sku_id"] and next_sku != line["setup_target_sku_id"]:
                line["setup_target_sku_id"] = next_sku
                line["setup_remaining_min"] = int(self.recipes[next_sku]["setup_minutes"])
                if line["setup_remaining_min"] == 0:
                    line["last_sku_id"] = next_sku
                    line["setup_target_sku_id"] = None
        if cursor < tick_end and int(line["setup_remaining_min"] or 0) > 0:
            start_min = max(last_ev_end, math.ceil(cursor))
            if start_min < tick_end:
                take = min(int(line["setup_remaining_min"]), tick_end - start_min)
                self._record_new_stop(
                    f"{line_id}-FORM", "planned", CHANGEOVER_SETUP, start_min, take
                )
                in_setup = True
                line["setup_remaining_min"] -= take
                cursor = float(start_min + take)
                last_ev_end = start_min + take
                if line["setup_remaining_min"] == 0:
                    line["last_sku_id"] = line["setup_target_sku_id"]
                    line["setup_target_sku_id"] = None

        if cursor >= tick_end:
            if unplanned_minutes_in_tick > 0:
                self._accumulate_line_metrics(
                    line_id,
                    planned_delta=float(unplanned_minutes_in_tick),
                    run_delta=0.0,
                    ideal_delta=0.0,
                    total_delta=0,
                    good_delta=0,
                )
            self._update_station_metrics_for_line(
                line_id,
                tick_scrap=tick_scrap,
                tick_unplanned_stations=unplanned_stations,
                paused=False,
                maintenance_station=maintenance_station,
                in_setup=in_setup,
                starved=False,
                has_order_in_tick=True,
            )
            return

        # Determine active or next FILM lot (without mutating stock yet) for defect draw.
        mounted_lot_id = (
            line["mounted_film_lot_id"] if line["mounted_film_shift_id"] == self.shift_id else None
        )
        candidate_film = mounted_lot_id or self._peek_film_lot(line_id)
        film_is_bad = (
            self.level.defective_film_lot is not None
            and candidate_film == self.level.defective_film_lot
        )
        tuned_codes = {
            code
            for code in STATION_CODES
            if self.stations[f"{line_id}-{code}"]["tuned_until_shift"] >= self.number
        }
        draw = _tick_draw(
            self.level.level_id,
            self.seed,
            self.number,
            line_id,
            tick_index,
            film_is_bad=film_is_bad,
            is_sandbox=self.level.mode == "sandbox",
            tuned_codes=tuned_codes,
        )

        # Strict precedence 5: walk remaining tick across setup, production/shortage, and stops.
        pending_stops = list(draw.stops) if int(line["active_stop_remaining_min"] or 0) == 0 else []
        stop_idx = 0

        while cursor < tick_end - 1e-9 and queue:
            if int(line["active_stop_remaining_min"] or 0) > 0:
                break
            if int(line["setup_remaining_min"] or 0) > 0:
                break

            order = queue[0]
            sku_id = order["sku_id"]
            recipe = self.recipes[sku_id]

            # SKU changeover setup check (AD-027 / criterion 16).
            if line["last_sku_id"] is None:
                line["last_sku_id"] = sku_id
            elif line["last_sku_id"] != sku_id:
                setup_min = int(recipe["setup_minutes"])
                if setup_min > 0:
                    start_min = max(last_ev_end, math.ceil(cursor))
                    line["setup_target_sku_id"] = sku_id
                    if start_min >= tick_end:
                        line["setup_remaining_min"] = setup_min
                        break
                    take = min(setup_min, tick_end - start_min)
                    self._record_new_stop(
                        f"{line_id}-FORM", "planned", CHANGEOVER_SETUP, start_min, take
                    )
                    in_setup = True
                    line["setup_remaining_min"] = setup_min - take
                    cursor = float(start_min + take)
                    last_ev_end = start_min + take
                    if line["setup_remaining_min"] == 0:
                        line["last_sku_id"] = sku_id
                        line["setup_target_sku_id"] = None
                    continue
                line["last_sku_id"] = sku_id

            # Determine next scheduled unplanned stop inside [cursor, tick_end).
            next_stop: PlannedStop | None = None
            while stop_idx < len(pending_stops):
                candidate = pending_stops[stop_idx]
                stop_at = max(last_ev_end, math.ceil(cursor), tick_start + candidate.offset_in_tick)
                if stop_at < tick_end:
                    next_stop = candidate
                    break
                stop_idx += 1

            seg_end = float(tick_end)
            if next_stop is not None:
                stop_at = max(last_ev_end, math.ceil(cursor), tick_start + next_stop.offset_in_tick)
                seg_end = min(float(tick_end), float(stop_at))

            # Produce for this order during [cursor, seg_end).
            seg_minutes = seg_end - cursor
            if seg_minutes > 1e-9:
                ideal_rate = float(recipe["ideal_rate_ppm"])
                packs_per_minute = ideal_rate * draw.speed
                bom = _bom_per_pack(recipe)
                film_rolls = _bom_film_rolls(recipe)
                film_needed = (
                    line["mounted_film_lot_id"] is None
                    or line["mounted_film_shift_id"] != self.shift_id
                )
                wanted = order["quantity"] - order["produced"]

                if film_needed and not self._can_mount_film(film_rolls):
                    starved = True
                    total = 0
                    scrap = dict.fromkeys(STATION_CODES, 0)
                    good = 0
                else:
                    total = math.floor(seg_minutes * packs_per_minute)
                    scrap = _scrap_by_code(total, draw.scrap_rates)
                    good = max(0, total - sum(scrap.values()))
                    if good > wanted:
                        good = wanted
                        scrap = _scrap_by_code(good, draw.scrap_rates)
                        total = good + sum(scrap.values())

                    if total > 0:
                        max_total = self._max_producible_packs(total, bom)
                        if max_total < total:
                            starved = True
                            total = max_total
                            scrap = _scrap_by_code(total, draw.scrap_rates)
                            good = max(0, total - sum(scrap.values()))
                            if good > wanted:
                                good = wanted
                                total = good + sum(scrap.values())

                run_used = total / packs_per_minute if total > 0 else 0.0
                if good > 0:
                    order["produced"] += good
                    order["status"] = (
                        "completed" if order["produced"] == order["quantity"] else "running"
                    )
                    self.dirty_orders[order["order_id"]] = order
                    self._consume_order_materials(line_id, order["order_id"], total, bom)
                    if film_needed:
                        self._mount_film(line_id, order["order_id"], film_rolls)
                    else:
                        film_lot_id = line["mounted_film_lot_id"]
                        self._ensure_film_consumption_row(line_id, order["order_id"], film_lot_id)
                        self.film_rebalance_targets.add((line_id, film_lot_id))

                for code in STATION_CODES:
                    tick_scrap[code] += scrap.get(code, 0)
                tick_run_time += run_used
                tick_ideal_run += total / ideal_rate
                tick_total += total
                tick_good += good

                if starved:
                    shortage_start = max(last_ev_end, math.ceil(cursor + run_used))
                    shortage_min = tick_end - shortage_start
                    if shortage_min <= 0 and last_ev_end < tick_end:
                        shortage_start = tick_end - 1
                        shortage_min = 1
                    if shortage_min > 0:
                        self._record_new_stop(
                            f"{line_id}-FORM",
                            "unplanned",
                            MATERIAL_SHORTAGE,
                            shortage_start,
                            shortage_min,
                        )
                        unplanned_minutes_in_tick += shortage_min
                        last_ev_end = shortage_start + shortage_min
                    cursor = float(tick_end)
                    break

                if order["status"] == "completed":
                    queue.pop(0)
                    cursor = min(seg_end, cursor + run_used)
                    continue
                cursor = seg_end

            # Fire the scheduled stop at `cursor` if queue still has work.
            if next_stop is not None and queue and cursor < tick_end:
                stop_idx += 1
                stop_start = max(last_ev_end, math.ceil(cursor))
                if stop_start < tick_end:
                    take = min(next_stop.minutes, tick_end - stop_start)
                    station_id = f"{line_id}-{next_stop.station_code}"
                    event_id = self._record_new_stop(
                        station_id, "unplanned", next_stop.symptom, stop_start, take
                    )
                    unplanned_minutes_in_tick += take
                    unplanned_stations.add(station_id)
                    cursor = float(stop_start + take)
                    last_ev_end = stop_start + take
                    if next_stop.minutes > take:
                        self._set_active_stop(
                            line,
                            station_id,
                            event_id,
                            "unplanned",
                            next_stop.symptom,
                            next_stop.minutes - take,
                        )
                        break
            elif next_stop is None:
                break

        self.queues[line_id] = queue
        planned_delta = tick_run_time + unplanned_minutes_in_tick
        self._accumulate_line_metrics(
            line_id,
            planned_delta=planned_delta,
            run_delta=tick_run_time,
            ideal_delta=tick_ideal_run,
            total_delta=tick_total,
            good_delta=tick_good,
        )
        self._update_station_metrics_for_line(
            line_id,
            tick_scrap=tick_scrap,
            tick_unplanned_stations=unplanned_stations,
            paused=False,
            maintenance_station=maintenance_station,
            in_setup=in_setup,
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
        ideal_delta: float,
        total_delta: int,
        good_delta: int,
    ) -> None:
        m = self.line_metrics[line_id]
        m["planned_time"] = round(m["planned_time"] + planned_delta, 4)
        m["run_time"] = round(m["run_time"] + run_delta, 4)
        m["ideal_run_time"] = round(m["ideal_run_time"] + ideal_delta, 6)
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
        paused: bool,
        maintenance_station: str | None,
        in_setup: bool,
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
            sm["downtime_min"] = sum(e.minutes for e in events if e.downtime_class == "unplanned")
            sm["status"] = station_status(events, sm["scrap_rate"], has_order=line_had_work)
            sm["symptom"] = (
                dominant_symptom(events) if sm["status"] in ("alert", "stopped") else None
            )
            sm["live_status"] = station_live_status(
                has_order=has_order_in_tick,
                paused=paused,
                in_maintenance=maintenance_station == station_id,
                in_setup=in_setup and code == "FORM",
                starved=starved and code == "FORM",
                unplanned_stop_in_tick=station_id in tick_unplanned_stations,
            )

    def _peek_film_lot(self, line_id: str) -> str | None:
        alloc_id = self.allocations.get((line_id, "FILM"))
        if alloc_id is not None:
            for lot in self.lots:
                if (
                    lot["lot_id"] == alloc_id
                    and lot["status"] in ("released", "in_use")
                    and lot["remaining"] >= Decimal("1")
                ):
                    return lot["lot_id"]
        for lot in self.lots:
            if (
                lot["material"] == "FILM"
                and lot["status"] in ("released", "in_use")
                and lot["remaining"] >= Decimal("1")
            ):
                return lot["lot_id"]
        return None

    def _can_mount_film(self, rolls_needed: int) -> bool:
        if self.auto_replenish:
            return True
        avail = sum(
            int(lot["remaining"])
            for lot in self.lots
            if lot["material"] == "FILM" and lot["status"] in ("released", "in_use")
        )
        return avail >= rolls_needed

    def _mount_film(self, line_id: str, order_id: str, rolls_needed: int) -> str | None:
        if not self._can_mount_film(rolls_needed):
            return None
        remaining_need = rolls_needed
        used_lots: list[Row] = []
        while remaining_need > 0:
            lot = self._next_lot("FILM", line_id=line_id, min_qty=Decimal("1"))
            if lot is None:
                return None
            take = min(remaining_need, int(lot["remaining"]))
            qty = Decimal(take)
            lot["remaining"] -= qty
            lot["status"] = "in_use"
            self.dirty_lots.add(lot["lot_id"])
            self._add_film_consumption(line_id, order_id, lot["lot_id"], qty)
            self.film_rebalance_targets.add((line_id, lot["lot_id"]))
            used_lots.append(lot)
            remaining_need -= take

        mounted = used_lots[-1]
        line = self.lines[line_id]
        line["mounted_film_lot_id"] = mounted["lot_id"]
        line["mounted_film_shift_id"] = self.shift_id
        for prev in used_lots[:-1]:
            if prev["remaining"] == 0 and not any(
                other["mounted_film_lot_id"] == prev["lot_id"] for other in self.lines.values()
            ):
                prev["status"] = "consumed"
        return mounted["lot_id"]

    def _add_film_consumption(
        self, line_id: str, order_id: str, film_lot_id: str, quantity: Decimal
    ) -> None:
        key = (line_id, order_id, film_lot_id)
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
                "lot_id": film_lot_id,
                "quantity": quantity,
            }
            self.next_consumption_num += 1
            self.consumptions[key] = row
            self.new_consumptions.append(row)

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
        self.conn.execute(
            """DELETE FROM mes.line_lot_allocations
               WHERE game_id = %s AND lot_id = %s
                 AND EXISTS (
                     SELECT 1 FROM mes.material_lots
                     WHERE game_id = %s AND lot_id = %s AND status = 'consumed'
                 )""",
            (self.game_id, lot_id, self.game_id, lot_id),
        )

    def _ensure_film_consumption_row(self, line_id: str, order_id: str, film_lot_id: str) -> None:
        key = (line_id, order_id, film_lot_id)
        if key not in self.consumptions:
            self._add_film_consumption(line_id, order_id, film_lot_id, Decimal("0.0000"))

    def _rebalance_film_consumption(self, line_id: str, film_lot_id: str) -> None:
        """Distribute mounted FILM rolls proportionally across orders produced under that lot."""
        existing = self._all(
            """SELECT order_id, number, quantity FROM mes.material_consumption
               WHERE game_id = %s AND shift_id = %s AND line_id = %s AND lot_id = %s""",
            self.shift_id,
            line_id,
            film_lot_id,
        )
        if not existing:
            return
        existing_rows = {r["order_id"]: r["number"] for r in existing}
        total_film = sum((r["quantity"] for r in existing), Decimal("0.0000"))
        if total_film <= 0:
            return
        rows = self._all(
            """SELECT c.order_id, SUM(c.quantity) AS weight
               FROM mes.material_consumption c
               JOIN mes.material_lots l USING (game_id, lot_id)
               WHERE c.game_id = %s AND c.shift_id = %s AND c.line_id = %s
                 AND l.material = 'DOUGH' AND c.order_id = ANY(%s)
               GROUP BY c.order_id ORDER BY c.order_id""",
            self.shift_id,
            line_id,
            list(existing_rows),
        )
        if not rows:
            return
        total_weight = sum(row["weight"] for row in rows)
        remaining_film = total_film
        for idx, row in enumerate(rows, start=1):
            share = (
                remaining_film
                if idx == len(rows)
                else _decimal(float(total_film) * float(row["weight"] / total_weight))
            )
            remaining_film -= share
            self.conn.execute(
                """UPDATE mes.material_consumption SET quantity = %s
                   WHERE game_id = %s AND number = %s""",
                (share, self.game_id, existing_rows[row["order_id"]]),
            )

    def _max_producible_packs(self, desired_total: int, bom: dict[str, float]) -> int:
        if self.auto_replenish:
            return desired_total
        cap = desired_total
        for material, use in bom.items():
            avail = sum(
                float(lot["remaining"])
                for lot in self.lots
                if lot["material"] == material and lot["status"] in ("released", "in_use")
            )
            cap = min(cap, math.floor(avail / use))
        return max(0, cap)

    def _consume_order_materials(
        self, line_id: str, order_id: str, total: int, bom: dict[str, float]
    ) -> None:
        for material in ("DOUGH", "FILL", "BOX"):
            use = bom[material]
            needed = _decimal(total * use)
            while needed > 0:
                lot = self._next_lot(material, line_id=line_id)
                if lot is None:
                    break
                quantity = min(needed, lot["remaining"])
                self._take(line_id, order_id, lot, quantity)
                needed -= quantity

    def _next_lot(
        self, material: str, *, line_id: str | None = None, min_qty: Decimal = Decimal("0")
    ) -> Row | None:
        # Prefer explicit line allocation if active with sufficient stock; otherwise FIFO (AD-028).
        if line_id is not None:
            alloc_id = self.allocations.get((line_id, material))
            if alloc_id is not None:
                for lot in self.lots:
                    if lot["lot_id"] != alloc_id:
                        continue
                    if lot["status"] in ("released", "in_use") and (
                        (min_qty > 0 and lot["remaining"] >= min_qty)
                        or (min_qty == 0 and lot["remaining"] > 0)
                    ):
                        return lot
                    break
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
    tuned_codes: set[str] | None = None,
) -> TickDraw:
    """Pure deterministic draw for one (shift, line, tick), independent of step size."""
    shift_rng = shift_random(level_id, seed, shift_number, line_id)
    tick_rng = shift_random(level_id, seed, shift_number, line_id, tick_index)
    tuned = tuned_codes or set()

    stops: list[PlannedStop] = []

    if is_sandbox:
        speed = tick_rng.uniform(0.91, 0.99)
        scrap_rates = {code: tick_rng.uniform(0.002, 0.008) for code in STATION_CODES}
        roll = tick_rng.random()
        if roll < 0.025:
            code = tick_rng.choice(STATION_CODES)
            if code not in tuned or tick_rng.random() < 0.3:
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
            if code not in tuned or tick_rng.random() < 0.3:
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
                if (
                    code not in tuned
                    or shift_random(
                        level_id, seed, shift_number, line_id, tick_index, "tuned"
                    ).random()
                    < 0.3
                ):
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
