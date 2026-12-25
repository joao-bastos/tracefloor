"""Read-only MES visibility queries for T2 Station Detail and T4 Lot Trace (criteria 31-32)."""

from sim.operations import VALID_MATERIALS, LotNotFound, StationNotFound
from sim.store import GameStore, Row

HISTORY_LIMIT = 10


def station_detail(store: GameStore, game_id: str, station_id: str) -> Row:
    with store.read(game_id) as conn:
        game = conn.execute(
            "SELECT status, level_id FROM app.games WHERE game_id = %s", (game_id,)
        ).fetchone()
        station = conn.execute(
            """SELECT s.station_id, s.line_id, s.kind,
                      s.maintenance_remaining_min, s.tuned_until_shift,
                      l.paused AS line_paused, l.mounted_film_lot_id
               FROM mes.stations s
               JOIN mes.lines l USING (game_id, line_id)
               WHERE s.game_id = %s AND s.station_id = %s""",
            (game_id, station_id),
        ).fetchone()
        if station is None:
            raise StationNotFound(station_id)

        line_id = station["line_id"]
        last = conn.execute(
            "SELECT * FROM mes.shifts WHERE game_id = %s ORDER BY number DESC LIMIT 1",
            (game_id,),
        ).fetchone()
        shift_id = last["shift_id"] if last else None

        sm = None
        lm = None
        downtime_events: list[Row] = []
        if shift_id is not None:
            sm = conn.execute(
                """SELECT status, live_status, downtime_min, symptom
                   FROM mes.station_metrics
                   WHERE game_id = %s AND shift_id = %s AND station_id = %s""",
                (game_id, shift_id, station_id),
            ).fetchone()
            lm = conn.execute(
                """SELECT oee, availability, performance, quality, scrap_rate, good_count
                   FROM mes.shift_metrics
                   WHERE game_id = %s AND shift_id = %s AND line_id = %s""",
                (game_id, shift_id, line_id),
            ).fetchone()
            downtime_events = [
                dict(r)
                for r in conn.execute(
                    """SELECT event_id, shift_id, station_id, class AS downtime_class, symptom,
                              start_minute, minutes, operator_reason, operator_note,
                              classified_at_shift
                       FROM mes.downtime_events
                       WHERE game_id = %s AND shift_id = %s AND station_id = %s
                       ORDER BY start_minute, event_id""",
                    (game_id, shift_id, station_id),
                ).fetchall()
            ]

        active_order = conn.execute(
            """SELECT order_id, sku_id, line_id, quantity, produced, status, position,
                      (origin = 'player' AND status = 'planned') AS cancellable,
                      (origin = 'player' AND status = 'planned') AS reorderable
               FROM mes.production_orders
               WHERE game_id = %s AND line_id = %s AND status IN ('running', 'planned')
               ORDER BY CASE WHEN status = 'running' THEN 0 ELSE 1 END, position
               LIMIT 1""",
            (game_id, line_id),
        ).fetchone()

        # Active lots per material (mounted -> allocated -> consumed in shift -> FIFO).
        allocs = {
            r["material"]: r["lot_id"]
            for r in conn.execute(
                """SELECT material, lot_id FROM mes.line_lot_allocations
                   WHERE game_id = %s AND line_id = %s""",
                (game_id, line_id),
            ).fetchall()
        }
        consumed_by_mat: dict[str, str] = {}
        if shift_id is not None:
            for r in conn.execute(
                """SELECT l.material, c.lot_id
                   FROM mes.material_consumption c
                   JOIN mes.material_lots l USING (game_id, lot_id)
                   WHERE c.game_id = %s AND c.shift_id = %s AND c.line_id = %s
                   ORDER BY c.number DESC""",
                (game_id, shift_id, line_id),
            ).fetchall():
                consumed_by_mat.setdefault(r["material"], r["lot_id"])

        all_lots = conn.execute(
            """SELECT lot_id, material, status, remaining, unit
               FROM mes.material_lots WHERE game_id = %s ORDER BY received_order""",
            (game_id,),
        ).fetchall()
        lot_by_id = {r["lot_id"]: r for r in all_lots}

        active_lots: list[Row] = []
        for mat in VALID_MATERIALS:
            chosen: Row | None = None
            source = "none"
            if mat == "FILM" and station["mounted_film_lot_id"]:
                chosen = lot_by_id.get(station["mounted_film_lot_id"])
                source = "mounted"
            if chosen is None and mat in allocs:
                cand = lot_by_id.get(allocs[mat])
                if cand and cand["status"] in ("released", "in_use") and cand["remaining"] > 0:
                    chosen = cand
                    source = "allocated"
            if chosen is None and mat in consumed_by_mat:
                chosen = lot_by_id.get(consumed_by_mat[mat])
                source = "consumed"
            if chosen is None:
                chosen = next(
                    (
                        r
                        for r in all_lots
                        if r["material"] == mat
                        and r["status"] in ("released", "in_use")
                        and r["remaining"] > 0
                    ),
                    None,
                )
                if chosen is not None:
                    source = "fifo"

            active_lots.append(
                {
                    "material": mat,
                    "lot_id": chosen["lot_id"] if chosen else None,
                    "source": source,
                    "status": chosen["status"] if chosen else None,
                    "remaining": float(chosen["remaining"]) if chosen else None,
                    "unit": chosen["unit"] if chosen else None,
                }
            )

        history = [
            dict(r)
            for r in conn.execute(
                """SELECT s.shift_id, s.day, s.shift, m.status, m.downtime_min,
                          m.scrap_rate, m.symptom
                   FROM mes.station_metrics m
                   JOIN mes.shifts s USING (game_id, shift_id)
                   WHERE m.game_id = %s AND m.station_id = %s
                   ORDER BY s.number DESC
                   LIMIT %s""",
                (game_id, station_id, HISTORY_LIMIT),
            ).fetchall()
        ]

        current_shift_num = last["number"] if last else 0
        raw_tuned = int(station["tuned_until_shift"] or 0)
        active_tuned = (
            raw_tuned if raw_tuned > 0 and raw_tuned >= max(1, current_shift_num) else None
        )

        return {
            "game_id": game_id,
            "game_status": game["status"],
            "station_id": station["station_id"],
            "line_id": line_id,
            "kind": station["kind"],
            "status": sm["status"] if sm else None,
            "live_status": sm["live_status"] if sm else None,
            "downtime_min": sm["downtime_min"] if sm else 0,
            "symptom": sm["symptom"] if sm else None,
            "maintenance_remaining_min": station["maintenance_remaining_min"],
            "tuned_until_shift": active_tuned,
            "line_paused": station["line_paused"],
            "current_shift_id": shift_id,
            "oee": lm["oee"] if lm else None,
            "availability": lm["availability"] if lm else None,
            "performance": lm["performance"] if lm else None,
            "quality": lm["quality"] if lm else None,
            "scrap_rate": lm["scrap_rate"] if lm else None,
            "produced": lm["good_count"] if lm else 0,
            "active_order": dict(active_order) if active_order else None,
            "active_lots": active_lots,
            "downtime_events": downtime_events,
            "history": history,
        }


def lot_trace(store: GameStore, game_id: str, lot_id: str) -> Row:
    with store.read(game_id) as conn:
        game = conn.execute(
            "SELECT status FROM app.games WHERE game_id = %s", (game_id,)
        ).fetchone()
        lot_row = conn.execute(
            """SELECT lot_id, material, status, quantity, remaining, unit,
                      (status IN ('released', 'in_use')) AS segregable,
                      (status IN ('released', 'in_use') AND remaining > 0) AS allocatable
               FROM mes.material_lots WHERE game_id = %s AND lot_id = %s""",
            (game_id, lot_id),
        ).fetchone()
        if lot_row is None:
            raise LotNotFound(lot_id)

        allocs = conn.execute(
            """SELECT line_id FROM mes.line_lot_allocations
               WHERE game_id = %s AND lot_id = %s ORDER BY line_id""",
            (game_id, lot_id),
        ).fetchall()
        lot = dict(lot_row) | {"allocated_lines": [r["line_id"] for r in allocs]}

        consumptions = [
            {
                "shift_id": r["shift_id"],
                "line_id": r["line_id"],
                "order_id": r["order_id"],
                "sku_id": r["sku_id"],
                "quantity": float(r["quantity"]),
                "order_status": r["order_status"],
                "order_produced": r["order_produced"],
            }
            for r in conn.execute(
                """SELECT c.shift_id, c.line_id, c.order_id, o.sku_id,
                          SUM(c.quantity) AS quantity,
                          o.status AS order_status, o.produced AS order_produced,
                          s.number AS shift_number
                   FROM mes.material_consumption c
                   JOIN mes.production_orders o USING (game_id, order_id)
                   JOIN mes.shifts s USING (game_id, shift_id)
                   WHERE c.game_id = %s AND c.lot_id = %s
                   GROUP BY c.shift_id, c.line_id, c.order_id, o.sku_id,
                            o.status, o.produced, s.number
                   ORDER BY s.number, c.line_id, c.order_id""",
                (game_id, lot_id),
            ).fetchall()
        ]

        shift_lines = {(c["shift_id"], c["line_id"]) for c in consumptions}
        related_downtime: list[Row] = []
        related_incidents: list[Row] = []

        if shift_lines:
            shifts_set = sorted({sl[0] for sl in shift_lines})
            ev_rows = conn.execute(
                """SELECT d.event_id, d.shift_id, d.station_id, st.line_id,
                          d.class AS downtime_class, d.symptom, d.start_minute, d.minutes,
                          d.operator_reason, d.operator_note, d.classified_at_shift
                   FROM mes.downtime_events d
                   JOIN mes.stations st USING (game_id, station_id)
                   JOIN mes.shifts s USING (game_id, shift_id)
                   WHERE d.game_id = %s AND d.shift_id = ANY(%s)
                   ORDER BY s.number, d.start_minute, d.event_id""",
                (game_id, shifts_set),
            ).fetchall()
            for r in ev_rows:
                if (r["shift_id"], r["line_id"]) in shift_lines:
                    item = dict(r)
                    item.pop("line_id", None)
                    related_downtime.append(item)

            inc_rows = conn.execute(
                """SELECT i.incident_id, i.shift_id, i.symptom,
                          array_agg(ist.station_id ORDER BY ist.station_id) AS station_ids,
                          array_agg(DISTINCT st.line_id) AS line_ids
                   FROM mes.incidents i
                   JOIN mes.incident_stations ist USING (game_id, incident_id)
                   JOIN mes.stations st USING (game_id, station_id)
                   WHERE i.game_id = %s AND i.shift_id = ANY(%s)
                   GROUP BY i.incident_id, i.shift_id, i.symptom
                   ORDER BY i.incident_id""",
                (game_id, shifts_set),
            ).fetchall()
            for r in inc_rows:
                if any((r["shift_id"], lid) in shift_lines for lid in r["line_ids"]):
                    related_incidents.append(
                        {
                            "incident_id": r["incident_id"],
                            "shift_id": r["shift_id"],
                            "station_ids": r["station_ids"],
                            "symptom": r["symptom"],
                        }
                    )

        return {
            "game_id": game_id,
            "game_status": game["status"],
            "lot": lot,
            "consumptions": consumptions,
            "related_downtime": related_downtime,
            "related_incidents": related_incidents,
        }
