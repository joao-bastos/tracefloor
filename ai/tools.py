"""The read-only tools the model investigates with. Each one answers a factory question.

The model never writes SQL and never sees the game_id: the server adds it to every query.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ai.llm import ToolCall, ToolSpec
from sim.store import Connection, GameStore, Row

MAX_ROWS = 50


def _id(description: str) -> Any:
    return Field(description=description, max_length=40, pattern="^[A-Z0-9-]+$")


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IncidentArgs(_Args):
    incident_id: Annotated[str, _id("Such as INC-0001")]


class ShiftArgs(_Args):
    shift_id: Annotated[str, _id("Day and shift, such as D001-T1")]


class LineShiftArgs(ShiftArgs):
    line_id: Annotated[str, _id("Such as L1")]


class LineArgs(_Args):
    line_id: Annotated[str, _id("Such as L1")]


class LotArgs(_Args):
    lot_id: Annotated[str, _id("Such as LOT-BOX-0001")]


@dataclass(frozen=True)
class Tool:
    description: str
    args: type[_Args]
    # Each query takes the game_id and the arguments by name.
    query: str


TOOLS = {
    "get_incident": Tool(
        "The incident: its shift, its main symptom and the stations that were not normal.",
        IncidentArgs,
        """SELECT i.incident_id, i.shift_id, i.symptom, i.status,
                  array_agg(s.station_id ORDER BY s.station_id) AS station_ids
           FROM mes.incidents i JOIN mes.incident_stations s USING (game_id, incident_id)
           WHERE i.game_id = %(game_id)s AND i.incident_id = %(incident_id)s
           GROUP BY i.incident_id, i.shift_id, i.symptom, i.status""",
    ),
    "get_shift_metrics": Tool(
        "Availability, performance, quality, OEE and scrap rate of every line in one shift.",
        ShiftArgs,
        """SELECT metric_id, line_id, planned_time, run_time, total_count, good_count,
                  availability, performance, quality, oee, scrap_rate
           FROM mes.shift_metrics
           WHERE game_id = %(game_id)s AND shift_id = %(shift_id)s ORDER BY line_id""",
    ),
    "get_line_downtime": Tool(
        "Every stop of one line in one shift, with its station, symptom, start and minutes.",
        LineShiftArgs,
        """SELECT e.event_id, e.station_id, e.class, e.symptom, e.start_minute, e.minutes
           FROM mes.downtime_events e JOIN mes.stations s USING (game_id, station_id)
           WHERE e.game_id = %(game_id)s AND e.shift_id = %(shift_id)s
             AND s.line_id = %(line_id)s ORDER BY e.start_minute, e.event_id""",
    ),
    "get_production_orders": Tool(
        "The latest production orders of one line, with product, quantity and progress.",
        LineArgs,
        """SELECT order_id, sku_id, quantity, produced, status, position
           FROM mes.production_orders
           WHERE game_id = %(game_id)s AND line_id = %(line_id)s ORDER BY position DESC""",
    ),
    "get_material_consumption": Tool(
        "The material lots each line used in one shift, with the quantity.",
        ShiftArgs,
        """SELECT c.line_id, l.material, c.lot_id, l.unit, SUM(c.quantity) AS quantity
           FROM mes.material_consumption c JOIN mes.material_lots l USING (game_id, lot_id)
           WHERE c.game_id = %(game_id)s AND c.shift_id = %(shift_id)s
           GROUP BY c.line_id, l.material, c.lot_id, l.unit
           ORDER BY c.line_id, l.material, c.lot_id""",
    ),
    "trace_material_lot": Tool(
        "Where one material lot was used: every shift, line and production order.",
        LotArgs,
        """SELECT c.shift_id, c.line_id, c.order_id, SUM(c.quantity) AS quantity
           FROM mes.material_consumption c
           WHERE c.game_id = %(game_id)s AND c.lot_id = %(lot_id)s
           GROUP BY c.shift_id, c.line_id, c.order_id
           ORDER BY c.shift_id, c.line_id, c.order_id""",
    ),
}


def tool_specs() -> list[ToolSpec]:
    return [
        ToolSpec(name, tool.description, tool.args.model_json_schema())
        for name, tool in TOOLS.items()
    ]


@contextmanager
def mes_reader(store: GameStore) -> Iterator[Connection]:
    """A transaction that can read `mes` and nothing else, whatever the query says (AD-012)."""
    with store.connect() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        conn.execute("SET LOCAL ROLE mes_reader")
        yield conn


def run_tool(store: GameStore, game_id: str, call: ToolCall) -> dict[str, Any]:
    """The rows the tool found, or an error the model can read and correct."""
    tool = TOOLS.get(call.name)
    if tool is None:
        return {"error": f"There is no tool {call.name!r}. Use one of: {', '.join(TOOLS)}."}
    try:
        args = tool.args.model_validate(call.arguments)
    except ValidationError as error:
        problems = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()]
        return {"error": f"Invalid arguments. {'; '.join(problems)}"}
    with mes_reader(store) as conn:
        rows = conn.execute(
            f"{tool.query} LIMIT {MAX_ROWS}", {"game_id": game_id, **args.model_dump()}
        ).fetchall()
    if not rows:
        return {"rows": [], "note": "Nothing found. Check that the ID exists."}
    return {"rows": [_plain(row) for row in rows]}


def _plain(row: Row) -> Row:
    """Postgres decimals as numbers JSON can hold."""
    return {key: float(v) if isinstance(v, Decimal) else v for key, v in row.items()}
