"""Games in Postgres: create one, lock one to change it, read its state."""

import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg.rows import DictRow, dict_row

from sim.levels import LEVEL_ORDER, PLAYABLE_LEVELS, Level
from sim.rules import clock_time, plant_oee, plant_shift_stars, shift_stars

type Connection = psycopg.Connection[DictRow]
type Row = dict[str, Any]

GAME_ID = re.compile(r"[a-f0-9]{12}")
LINES = ("L1", "L2")
STATIONS = (("FORM", "forming"), ("FLOW", "flowpack"), ("INSP", "inspection"))
SKUS = ("SKU-CHOC", "SKU-MOR", "SKU-BAUN")
OPEN_INCIDENTS_LIMIT = 50


class LevelNotFound(Exception):
    pass


class LevelNotAvailable(Exception):
    pass


class GameNotFound(Exception):
    pass


class GameFinished(Exception):
    pass


class DatabaseUnavailable(Exception):
    pass


class GameStore:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url

    def create(self, level_id: str, seed: int | None = None) -> str:
        """Record a new game in one transaction: it exists complete or not at all."""
        level = PLAYABLE_LEVELS.get(level_id)
        if level is None:
            raise (LevelNotAvailable if level_id in LEVEL_ORDER else LevelNotFound)(level_id)
        game_id = secrets.token_hex(6)
        with self.connect() as conn:
            _insert_level(conn, game_id, level, level.default_seed if seed is None else seed)
        return game_id

    @contextmanager
    def connect(self) -> Iterator[Connection]:
        """One connection, one transaction: commits at the end, rolls back on any error."""
        try:
            conn = psycopg.connect(
                self.database_url,
                row_factory=dict_row,
                connect_timeout=5,
                # Supabase's transaction pooler does not support prepared statements.
                prepare_threshold=None,
            )
        except psycopg.OperationalError as error:
            raise DatabaseUnavailable from error
        with conn:
            yield conn

    @contextmanager
    def write(self, game_id: str) -> Iterator[tuple[Connection, Row]]:
        """Lock the game before reading anything else, so its writers go one at a time."""
        with self.connect() as conn:
            yield conn, find_game(conn, game_id, "FOR UPDATE")

    @contextmanager
    def read(self, game_id: str) -> Iterator[Connection]:
        """A read-only snapshot of one game: every query sees the same moment."""
        with self.connect() as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            find_game(conn, game_id)
            yield conn

    def state(self, game_id: str) -> Row:
        with self.connect() as conn:
            # One snapshot for every query below, even if a shift ends in between.
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            return read_state(conn, game_id)


def find_game(conn: Connection, game_id: str, lock: str = "") -> Row:
    game = None
    if GAME_ID.fullmatch(game_id):
        game = conn.execute(
            f"SELECT * FROM app.games WHERE game_id = %s {lock}", (game_id,)
        ).fetchone()
    if game is None:
        raise GameNotFound(game_id)
    return game


def read_state(conn: Connection, game_id: str) -> Row:
    game = find_game(conn, game_id)
    last = conn.execute(
        "SELECT * FROM mes.shifts WHERE game_id = %s ORDER BY number DESC LIMIT 1", (game_id,)
    ).fetchone()
    shift_id = last["shift_id"] if last else None
    shift_minute = last["elapsed_minutes"] if last else 0
    shift_in_progress = bool(last and last["status"] == "in_progress")

    lines = conn.execute(
        """SELECT l.line_id, l.paused, m.planned_time, m.oee, m.availability, m.performance,
                  m.quality, m.scrap_rate, COALESCE(m.good_count, 0) AS produced
           FROM mes.lines l
           LEFT JOIN mes.shift_metrics m
                  ON m.game_id = l.game_id AND m.line_id = l.line_id AND m.shift_id = %s
           WHERE l.game_id = %s ORDER BY l.line_id""",
        (shift_id, game_id),
    ).fetchall()
    stations = conn.execute(
        """SELECT s.line_id, s.station_id, s.kind, m.status, m.live_status, m.symptom,
                  COALESCE(m.downtime_min, 0) AS downtime_min
           FROM mes.stations s
           LEFT JOIN mes.station_metrics m
                  ON m.game_id = s.game_id AND m.station_id = s.station_id AND m.shift_id = %s
           WHERE s.game_id = %s ORDER BY s.line_id, s.position""",
        (shift_id, game_id),
    ).fetchall()
    oee_inputs: list[tuple[float | None, float | None]] = []
    for line in lines:
        line["stations"] = [s for s in stations if s["line_id"] == line["line_id"]]
        line["stars"] = shift_stars(line["oee"], line["scrap_rate"])
        oee_inputs.append((line["oee"], line.pop("planned_time", None)))

    overall_oee = plant_oee(oee_inputs)
    overall_stars = plant_shift_stars([line["stars"] for line in lines])

    incidents = conn.execute(
        """SELECT sub.incident_id, sub.shift_id, sub.symptom, sub.station_ids
           FROM (
               SELECT i.incident_id, i.shift_id, i.symptom,
                      array_agg(s.station_id ORDER BY s.station_id) AS station_ids
               FROM mes.incidents i JOIN mes.incident_stations s USING (game_id, incident_id)
               WHERE i.game_id = %s AND i.status = 'open'
               GROUP BY i.incident_id, i.shift_id, i.symptom
               ORDER BY i.incident_id DESC
               LIMIT %s
           ) sub
           ORDER BY sub.incident_id""",
        (game_id, OPEN_INCIDENTS_LIMIT),
    ).fetchall()

    skus = conn.execute(
        "SELECT sku_id FROM mes.skus WHERE game_id = %s ORDER BY sku_id", (game_id,)
    ).fetchall()

    return {
        "game_id": game["game_id"],
        "level_id": game["level_id"],
        "mode": game["mode"],
        "seed": game["seed"],
        "status": game["status"],
        "shift_count": game["shift_count"],
        "shifts_run": game["shifts_run"],
        "day": last["day"] if last else 1,
        "shift": last["shift"] if last else None,
        "shift_minute": shift_minute,
        "clock_time": clock_time(last["shift"] if last else None, shift_minute),
        "shift_in_progress": shift_in_progress,
        "auto_replenish": game["auto_replenish"],
        "last_shift_id": shift_id,
        "plant_oee": overall_oee,
        "shift_stars": overall_stars,
        "lines": lines,
        "skus": [sku["sku_id"] for sku in skus],
        "open_incidents": incidents,
    }


def insert(conn: Connection, table: str, rows: list[Row]) -> None:
    """Insert rows that share the same columns. Table and column names come from code only."""
    if not rows:
        return
    columns = list(rows[0])
    values = ", ".join(f"%({column})s" for column in columns)
    with conn.cursor() as cursor:
        cursor.executemany(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({values})", rows)


def _insert_level(conn: Connection, game_id: str, level: Level, seed: int) -> None:
    game = {"game_id": game_id}
    insert(
        conn,
        "app.games",
        [
            game
            | {
                "level_id": level.level_id,
                "mode": level.mode,
                "seed": seed,
                "shift_count": level.shifts,
                "auto_replenish": level.auto_replenish,
            }
        ],
    )
    insert(conn, "mes.lines", [game | {"line_id": line_id} for line_id in LINES])
    insert(
        conn,
        "mes.stations",
        [
            game
            | {
                "station_id": f"{line_id}-{code}",
                "line_id": line_id,
                "kind": kind,
                "position": position,
            }
            for line_id in LINES
            for position, (code, kind) in enumerate(STATIONS, start=1)
        ],
    )
    from sim.recipes import seed_builtin_skus

    seed_builtin_skus(conn, game_id)

    positions = dict.fromkeys(LINES, 0)
    orders = []
    for number, order in enumerate(level.orders, start=1):
        positions[order.line_id] += 1
        orders.append(
            game
            | {
                "order_id": f"PO-{number:04d}",
                "line_id": order.line_id,
                "sku_id": order.sku_id,
                "quantity": order.quantity,
                "position": positions[order.line_id],
                "origin": level.order_origin,
            }
        )
    insert(conn, "mes.production_orders", orders)
    insert(
        conn,
        "mes.material_lots",
        [
            game
            | {
                "lot_id": lot.lot_id,
                "material": lot.material,
                "quantity": lot.quantity,
                "remaining": lot.quantity,
                "unit": lot.unit,
                "received_order": number,
            }
            for number, lot in enumerate(level.lots, start=1)
        ],
    )
