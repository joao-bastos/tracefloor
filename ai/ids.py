"""The ID guardrail: every record ID a dossier cites must exist in the game's own MES.

An ID says its table by its shape (AD-009, AD-022), so each one is looked up in a single place.
"""

import re
from dataclasses import dataclass

from ai.dossier import Dossier
from sim.store import Connection


@dataclass(frozen=True)
class RecordKind:
    shape: str
    table: str
    column: str


KINDS = (
    RecordKind(r"SM-D\d+-T\d+-L\d+", "mes.shift_metrics", "metric_id"),
    RecordKind(r"LOT-[A-Z]+-\d+", "mes.material_lots", "lot_id"),
    RecordKind(r"SKU-[A-Z0-9]+", "mes.skus", "sku_id"),
    RecordKind(r"INC-\d+", "mes.incidents", "incident_id"),
    RecordKind(r"PO-\d+", "mes.production_orders", "order_id"),
    RecordKind(r"DT-\d+", "mes.downtime_events", "event_id"),
    RecordKind(r"D\d+-T\d+", "mes.shifts", "shift_id"),
    RecordKind(r"L\d+-[A-Z]+", "mes.stations", "station_id"),
    RecordKind(r"L\d+", "mes.lines", "line_id"),
)


def _in_text(shape: str) -> str:
    """A shape that ends in a number is an ID in any case; "SKU-level" and "L1-side" are prose."""
    return f"(?i:{shape})" if shape.endswith(r"\d+") else shape


# Finds IDs inside a sentence. The longer shapes come first, so L1-FLOW is not read as L1. Prose
# has no fixed form: "film lot 0099" passes, which is why conclusions also live in ID fields.
IN_TEXT = re.compile(
    r"(?<![A-Za-z0-9-])(?:"
    + "|".join(_in_text(kind.shape) for kind in KINDS)
    + r")(?![A-Za-z0-9])",
    re.ASCII,
)


def invented_ids(conn: Connection, game_id: str, dossier: Dossier) -> list[str]:
    """The cited IDs that no record of this game has, sorted."""
    cited = set(dossier.ids())
    for text in dossier.texts():
        cited |= {id.upper() for id in IN_TEXT.findall(text)}
    return sorted(id for id in cited if not record_exists(conn, game_id, id))


def record_exists(conn: Connection, game_id: str, record_id: str) -> bool:
    for kind in KINDS:
        if re.fullmatch(kind.shape, record_id, re.ASCII):
            query = f"SELECT 1 FROM {kind.table} WHERE game_id = %s AND {kind.column} = %s"
            return conn.execute(query, (game_id, record_id)).fetchone() is not None
    return False
