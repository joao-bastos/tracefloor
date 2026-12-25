"""Daily MES line operations under FOR UPDATE game locking (AD-028, AD-029)."""

import math
from decimal import Decimal

from sim.engine import DEFAULT_LOT_SPEC
from sim.pcp import InvalidQuantity, LineNotFound, list_orders_for_line
from sim.store import Connection, GameFinished, GameStore, Row, insert, read_state

VALID_MATERIALS = ("DOUGH", "FILL", "FILM", "BOX")
VALID_MAINTENANCE_DURATIONS = (15, 30, 45, 60)
OPERATOR_REASONS = (
    "mechanical_failure",
    "material_defect",
    "changeover_setup",
    "electrical_fault",
    "sensor_drift",
    "operator_pause",
    "material_shortage",
    "planned_maintenance",
    "other",
)


class InvalidMaterial(Exception):
    pass


class LotNotFound(Exception):
    pass


class LotNotSegregable(Exception):
    pass


class LotNotAvailable(Exception):
    pass


class MaterialMismatch(Exception):
    pass


class OrderNotReorderable(Exception):
    pass


class InvalidReorder(Exception):
    pass


class StationNotFound(Exception):
    pass


class InvalidDuration(Exception):
    pass


class MaintenanceAlreadyActive(Exception):
    pass


class DowntimeNotFound(Exception):
    pass


class InvalidReason(Exception):
    pass


class InvalidNote(Exception):
    pass


def receive_lot(
    store: GameStore, game_id: str, material: str, quantity: int | float | None = None
) -> Row:
    with store.write(game_id) as (conn, game):
        if game["status"] == "finished":
            raise GameFinished(game_id)
        if material not in VALID_MATERIALS:
            raise InvalidMaterial(material)
        default_qty, unit = DEFAULT_LOT_SPEC[material]
        if quantity is None:
            qty = default_qty
        else:
            if isinstance(quantity, bool) or not isinstance(quantity, (int, float)):
                raise InvalidQuantity(quantity)
            if not math.isfinite(quantity) or quantity <= 0 or quantity >= 100_000_000:
                raise InvalidQuantity(quantity)
            if material == "FILM" and float(quantity) != int(quantity):
                raise InvalidQuantity(quantity)
            qty = Decimal(str(round(float(quantity), 4)))
            if qty <= 0 or qty >= Decimal("100000000"):
                raise InvalidQuantity(quantity)

        max_order = conn.execute(
            """SELECT COALESCE(MAX(received_order), 0) + 1 AS next
               FROM mes.material_lots WHERE game_id = %s""",
            (game_id,),
        ).fetchone()["next"]
        prefix = f"LOT-{material}-"
        existing = conn.execute(
            "SELECT lot_id FROM mes.material_lots WHERE game_id = %s AND material = %s",
            (game_id, material),
        ).fetchall()
        max_num = max((int(r["lot_id"].removeprefix(prefix)) for r in existing), default=0)
        lot_id = f"{prefix}{max_num + 1:04d}"
        insert(
            conn,
            "mes.material_lots",
            [
                {
                    "game_id": game_id,
                    "lot_id": lot_id,
                    "material": material,
                    "quantity": qty,
                    "remaining": qty,
                    "unit": unit,
                    "received_order": max_order,
                    "status": "released",
                }
            ],
        )
        return _read_lot(conn, game_id, lot_id)


def segregate_lot(store: GameStore, game_id: str, lot_id: str) -> Row:
    with store.write(game_id) as (conn, game):
        if game["status"] == "finished":
            raise GameFinished(game_id)
        lot = conn.execute(
            "SELECT * FROM mes.material_lots WHERE game_id = %s AND lot_id = %s",
            (game_id, lot_id),
        ).fetchone()
        if lot is None:
            raise LotNotFound(lot_id)
        if lot["status"] not in ("released", "in_use"):
            raise LotNotSegregable(lot_id)

        conn.execute(
            """UPDATE mes.material_lots SET status = 'segregated'
               WHERE game_id = %s AND lot_id = %s""",
            (game_id, lot_id),
        )
        conn.execute(
            "DELETE FROM mes.line_lot_allocations WHERE game_id = %s AND lot_id = %s",
            (game_id, lot_id),
        )
        # Immediately unmount from any line using this FILM roll (AD-028 / criterion 20).
        conn.execute(
            """UPDATE mes.lines
                  SET mounted_film_lot_id = NULL, mounted_film_shift_id = NULL
                WHERE game_id = %s AND mounted_film_lot_id = %s""",
            (game_id, lot_id),
        )
        return _read_lot(conn, game_id, lot_id)


def allocate_line_lot(
    store: GameStore, game_id: str, line_id: str, material: str, lot_id: str | None
) -> Row:
    with store.write(game_id) as (conn, game):
        if game["status"] == "finished":
            raise GameFinished(game_id)
        line = conn.execute(
            "SELECT * FROM mes.lines WHERE game_id = %s AND line_id = %s", (game_id, line_id)
        ).fetchone()
        if line is None:
            raise LineNotFound(line_id)
        if material not in VALID_MATERIALS:
            raise InvalidMaterial(material)

        if lot_id is None:
            conn.execute(
                """DELETE FROM mes.line_lot_allocations
                   WHERE game_id = %s AND line_id = %s AND material = %s""",
                (game_id, line_id, material),
            )
            return {"line_id": line_id, "material": material, "lot_id": None}

        lot = conn.execute(
            "SELECT * FROM mes.material_lots WHERE game_id = %s AND lot_id = %s",
            (game_id, lot_id),
        ).fetchone()
        if lot is None:
            raise LotNotFound(lot_id)
        if lot["material"] != material:
            raise MaterialMismatch(lot_id)
        if lot["status"] not in ("released", "in_use") or lot["remaining"] <= 0:
            raise LotNotAvailable(lot_id)

        conn.execute(
            """INSERT INTO mes.line_lot_allocations (game_id, line_id, material, lot_id)
               VALUES (%s, %s, %s, %s)
               ON CONFLICT (game_id, line_id, material)
               DO UPDATE SET lot_id = EXCLUDED.lot_id""",
            (game_id, line_id, material, lot_id),
        )
        # If swapping FILM mid-shift, unmount the previous roll so next tick mounts the new one.
        if material == "FILM" and line["mounted_film_lot_id"] not in (None, lot_id):
            old_lot_id = line["mounted_film_lot_id"]
            conn.execute(
                """UPDATE mes.lines
                      SET mounted_film_lot_id = NULL, mounted_film_shift_id = NULL
                    WHERE game_id = %s AND line_id = %s""",
                (game_id, line_id),
            )
            still_mounted = conn.execute(
                """SELECT 1 FROM mes.lines
                   WHERE game_id = %s AND mounted_film_lot_id = %s LIMIT 1""",
                (game_id, old_lot_id),
            ).fetchone()
            if not still_mounted:
                conn.execute(
                    """UPDATE mes.material_lots SET status = 'consumed'
                       WHERE game_id = %s AND lot_id = %s
                         AND remaining = 0 AND status = 'in_use'""",
                    (game_id, old_lot_id),
                )

        return {"line_id": line_id, "material": material, "lot_id": lot_id}


def update_settings(store: GameStore, game_id: str, auto_replenish: bool) -> Row:
    with store.write(game_id) as (conn, game):
        if game["status"] == "finished":
            raise GameFinished(game_id)
        conn.execute(
            "UPDATE app.games SET auto_replenish = %s WHERE game_id = %s",
            (auto_replenish, game_id),
        )
        return read_state(conn, game_id)


def set_line_paused(store: GameStore, game_id: str, line_id: str, paused: bool) -> Row:
    with store.write(game_id) as (conn, game):
        if game["status"] == "finished":
            raise GameFinished(game_id)
        exists = conn.execute(
            "SELECT 1 FROM mes.lines WHERE game_id = %s AND line_id = %s", (game_id, line_id)
        ).fetchone()
        if exists is None:
            raise LineNotFound(line_id)
        conn.execute(
            "UPDATE mes.lines SET paused = %s WHERE game_id = %s AND line_id = %s",
            (paused, game_id, line_id),
        )
        return read_state(conn, game_id)


def reorder_orders(store: GameStore, game_id: str, line_id: str, order_ids: list[str]) -> list[Row]:
    with store.write(game_id) as (conn, game):
        if game["status"] == "finished":
            raise GameFinished(game_id)
        exists = conn.execute(
            "SELECT 1 FROM mes.lines WHERE game_id = %s AND line_id = %s", (game_id, line_id)
        ).fetchone()
        if exists is None:
            raise LineNotFound(line_id)

        if len(order_ids) != len(set(order_ids)):
            raise InvalidReorder("duplicate order_ids")

        # Check if any supplied order is non-reorderable (running, completed, cancelled, or level).
        if order_ids:
            found = conn.execute(
                """SELECT order_id, line_id, status, origin FROM mes.production_orders
                   WHERE game_id = %s AND order_id = ANY(%s)""",
                (game_id, order_ids),
            ).fetchall()
            found_by_id = {row["order_id"]: row for row in found}
            for oid in order_ids:
                row = found_by_id.get(oid)
                if row is None or row["line_id"] != line_id:
                    raise InvalidReorder(oid)
                if row["status"] != "planned" or row["origin"] != "player":
                    raise OrderNotReorderable(oid)

        reorderable = conn.execute(
            """SELECT order_id, position FROM mes.production_orders
               WHERE game_id = %s AND line_id = %s AND origin = 'player' AND status = 'planned'
               ORDER BY position""",
            (game_id, line_id),
        ).fetchall()
        expected_ids = [r["order_id"] for r in reorderable]
        if set(order_ids) != set(expected_ids):
            raise InvalidReorder("must include all reorderable planned orders of the line")

        positions = [r["position"] for r in reorderable]
        # Shift to negative temp positions first to avoid UNIQUE (game_id, line_id, position).
        for idx, oid in enumerate(order_ids, start=1):
            conn.execute(
                """UPDATE mes.production_orders SET position = %s
                   WHERE game_id = %s AND order_id = %s""",
                (-idx, game_id, oid),
            )
        for oid, pos in zip(order_ids, positions, strict=True):
            conn.execute(
                """UPDATE mes.production_orders SET position = %s
                   WHERE game_id = %s AND order_id = %s""",
                (pos, game_id, oid),
            )
        return list_orders_for_line(conn, game_id, line_id)


def schedule_maintenance(
    store: GameStore, game_id: str, station_id: str, duration_minutes: int
) -> Row:
    with store.write(game_id) as (conn, game):
        if game["status"] == "finished":
            raise GameFinished(game_id)
        if type(duration_minutes) is not int or duration_minutes not in VALID_MAINTENANCE_DURATIONS:
            raise InvalidDuration(duration_minutes)
        station = conn.execute(
            "SELECT * FROM mes.stations WHERE game_id = %s AND station_id = %s",
            (game_id, station_id),
        ).fetchone()
        if station is None:
            raise StationNotFound(station_id)
        # Exclusive active maintenance per line (H5 / criterion 28).
        active = conn.execute(
            """SELECT 1 FROM mes.stations
               WHERE game_id = %s AND line_id = %s AND maintenance_remaining_min > 0 LIMIT 1""",
            (game_id, station["line_id"]),
        ).fetchone()
        if active is not None:
            raise MaintenanceAlreadyActive(station["line_id"])
        conn.execute(
            """UPDATE mes.stations SET maintenance_remaining_min = %s
               WHERE game_id = %s AND station_id = %s""",
            (duration_minutes, game_id, station_id),
        )
        return read_state(conn, game_id)


def classify_downtime(
    store: GameStore,
    game_id: str,
    event_id: str,
    operator_reason: str,
    operator_note: str | None = None,
) -> Row:
    with store.write(game_id) as (conn, _):
        if operator_reason not in OPERATOR_REASONS:
            raise InvalidReason(operator_reason)
        if operator_note is not None and (
            not isinstance(operator_note, str) or len(operator_note) > 200
        ):
            raise InvalidNote("note must be at most 200 characters")
        ev = conn.execute(
            "SELECT * FROM mes.downtime_events WHERE game_id = %s AND event_id = %s",
            (game_id, event_id),
        ).fetchone()
        if ev is None:
            raise DowntimeNotFound(event_id)
        last = conn.execute(
            "SELECT shift_id FROM mes.shifts WHERE game_id = %s ORDER BY number DESC LIMIT 1",
            (game_id,),
        ).fetchone()
        classified_at = last["shift_id"] if last else ev["shift_id"]
        conn.execute(
            """UPDATE mes.downtime_events
                  SET operator_reason = %s, operator_note = %s, classified_at_shift = %s
                WHERE game_id = %s AND event_id = %s""",
            (operator_reason, operator_note, classified_at, game_id, event_id),
        )
        updated = conn.execute(
            """SELECT event_id, shift_id, station_id, class AS downtime_class, symptom,
                      start_minute, minutes, operator_reason, operator_note, classified_at_shift
               FROM mes.downtime_events WHERE game_id = %s AND event_id = %s""",
            (game_id, event_id),
        ).fetchone()
        return dict(updated)


def _read_lot(conn: Connection, game_id: str, lot_id: str) -> Row:
    lot = conn.execute(
        """SELECT lot_id, material, status, quantity, remaining, unit,
                  (status IN ('released', 'in_use')) AS segregable,
                  (status IN ('released', 'in_use') AND remaining > 0) AS allocatable
           FROM mes.material_lots WHERE game_id = %s AND lot_id = %s""",
        (game_id, lot_id),
    ).fetchone()
    allocs = conn.execute(
        """SELECT line_id FROM mes.line_lot_allocations
           WHERE game_id = %s AND lot_id = %s ORDER BY line_id""",
        (game_id, lot_id),
    ).fetchall()
    return dict(lot) | {"allocated_lines": [r["line_id"] for r in allocs]}
