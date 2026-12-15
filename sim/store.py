"""Game files: create one, open one, read its state."""

import os
import re
import secrets
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sim.levels import LEVEL_ORDER, LEVELS, Level

SCHEMA = Path(__file__).with_name("schema.sql").read_text()
GAME_ID = re.compile(r"[a-f0-9]{12}")
LINES = ("L1", "L2")
STATIONS = (("FORM", "forming"), ("FLOW", "flowpack"), ("INSP", "inspection"))
SKUS = ("SKU-CHOC", "SKU-MOR", "SKU-BAUN")


class LevelNotFound(Exception):
    pass


class LevelNotAvailable(Exception):
    pass


class GameNotFound(Exception):
    pass


class GameFinished(Exception):
    pass


class GameStore:
    def __init__(self, data_dir: Path) -> None:
        self.games_dir = data_dir / "games"
        self.tmp_dir = data_dir / "tmp"

    def create(self, level_id: str, seed: int | None = None) -> str:
        """Build the game in a temporary file and move it into place only when it is complete."""
        level = LEVELS.get(level_id)
        if level is None:
            raise (LevelNotAvailable if level_id in LEVEL_ORDER else LevelNotFound)(level_id)
        self.games_dir.mkdir(parents=True, exist_ok=True)
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        game_id = secrets.token_hex(6)
        tmp_path = self.tmp_dir / f"{game_id}.sqlite"
        try:
            conn = sqlite3.connect(tmp_path)
            try:
                conn.executescript(SCHEMA)
                _insert_level(conn, game_id, level, level.default_seed if seed is None else seed)
                conn.commit()
            finally:
                conn.close()
            os.replace(tmp_path, self.games_dir / f"{game_id}.sqlite")
        finally:
            tmp_path.unlink(missing_ok=True)
        return game_id

    @contextmanager
    def connect(self, game_id: str) -> Iterator[sqlite3.Connection]:
        """Open an existing game. Never creates a file: plain sqlite3.connect would."""
        path = self.games_dir / f"{game_id}.sqlite"
        if not GAME_ID.fullmatch(game_id) or not path.is_file():
            raise GameNotFound(game_id)
        conn = sqlite3.connect(
            f"{path.resolve().as_uri()}?mode=rw", uri=True, timeout=10, isolation_level=None
        )
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            yield conn
        finally:
            conn.close()

    @contextmanager
    def write(self, game_id: str) -> Iterator[sqlite3.Connection]:
        """One writer at a time: BEGIN IMMEDIATE takes the lock before anything is read."""
        with self.connect(game_id) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")

    def state(self, game_id: str) -> dict[str, Any]:
        with self.connect(game_id) as conn:
            conn.execute("BEGIN")  # one snapshot for every query below
            return read_state(conn)


def read_state(conn: sqlite3.Connection) -> dict[str, Any]:
    game = conn.execute("SELECT * FROM game").fetchone()
    last = conn.execute("SELECT * FROM shifts ORDER BY number DESC LIMIT 1").fetchone()
    shift_id = last["shift_id"] if last else None

    lines = []
    for (line_id,) in conn.execute("SELECT line_id FROM lines ORDER BY line_id").fetchall():
        metrics = conn.execute(
            "SELECT * FROM shift_metrics WHERE line_id = ? AND shift_id = ?", (line_id, shift_id)
        ).fetchone()
        stations = conn.execute(
            """SELECT s.station_id, s.kind, m.status, m.symptom,
                      COALESCE(m.downtime_min, 0) AS downtime_min
               FROM stations s
               LEFT JOIN station_metrics m ON m.station_id = s.station_id AND m.shift_id = ?
               WHERE s.line_id = ? ORDER BY s.position""",
            (shift_id, line_id),
        ).fetchall()
        rates = ("oee", "availability", "performance", "quality", "scrap_rate")
        lines.append(
            {
                "line_id": line_id,
                **{name: metrics[name] if metrics else None for name in rates},
                "produced": metrics["good_count"] if metrics else 0,
                "stations": [dict(station) for station in stations],
            }
        )

    incidents = []
    for row in conn.execute(
        "SELECT * FROM incidents WHERE status = 'open' ORDER BY incident_id"
    ).fetchall():
        involved = conn.execute(
            "SELECT station_id FROM incident_stations WHERE incident_id = ? ORDER BY station_id",
            (row["incident_id"],),
        ).fetchall()
        incidents.append(
            {
                "incident_id": row["incident_id"],
                "shift_id": row["shift_id"],
                "station_ids": [station["station_id"] for station in involved],
                "symptom": row["symptom"],
            }
        )

    return {
        "game_id": game["game_id"],
        "level_id": game["level_id"],
        "seed": game["seed"],
        "status": game["status"],
        "shift_count": game["shift_count"],
        "shifts_run": game["shifts_run"],
        "day": last["day"] if last else 1,
        "shift": last["shift"] if last else None,
        "last_shift_id": shift_id,
        "lines": lines,
        "open_incidents": incidents,
    }


def _insert_level(conn: sqlite3.Connection, game_id: str, level: Level, seed: int) -> None:
    conn.execute(
        "INSERT INTO game (game_id, level_id, seed, shift_count) VALUES (?, ?, ?, ?)",
        (game_id, level.level_id, seed, level.shifts),
    )
    conn.executemany("INSERT INTO lines VALUES (?)", [(line_id,) for line_id in LINES])
    conn.executemany(
        "INSERT INTO stations VALUES (?, ?, ?, ?)",
        [
            (f"{line_id}-{code}", line_id, kind, position)
            for line_id in LINES
            for position, (code, kind) in enumerate(STATIONS, start=1)
        ],
    )
    conn.executemany("INSERT INTO skus VALUES (?)", [(sku_id,) for sku_id in SKUS])
    positions = dict.fromkeys(LINES, 0)
    for number, order in enumerate(level.orders, start=1):
        positions[order.line_id] += 1
        conn.execute(
            """INSERT INTO production_orders
                   (order_id, line_id, sku_id, quantity, position, origin)
               VALUES (?, ?, ?, ?, ?, 'level')""",
            (
                f"PO-{number:04d}",
                order.line_id,
                order.sku_id,
                order.quantity,
                positions[order.line_id],
            ),
        )
    conn.executemany(
        """INSERT INTO material_lots
               (lot_id, material, quantity, remaining, unit, received_order)
           VALUES (?, ?, ?, ?, ?, ?)""",
        [
            (lot.lot_id, lot.material, lot.quantity, lot.quantity, lot.unit, number)
            for number, lot in enumerate(level.lots, start=1)
        ],
    )
