"""One triage: the model investigates an incident with tools and hands in a dossier.

The loop, its limits and every check live here. The model only chooses which tool comes next.
"""

import time
from dataclasses import dataclass, field
from typing import Any

from psycopg.types.json import Jsonb
from pydantic import ValidationError

from ai.dossier import Dossier
from ai.ids import invented_ids
from ai.llm import (
    LLMClient,
    LLMError,
    LLMRateLimited,
    LLMTimeout,
    Message,
    ToolCall,
    ToolResult,
    ToolResults,
    ToolSpec,
    UserMessage,
)
from ai.tools import mes_reader, run_tool, tool_specs
from sim.store import GameStore, insert

MAX_TOOL_CALLS = 10
MAX_SECONDS = 60.0

SUBMIT = "submit_dossier"
SUBMIT_TOOL = ToolSpec(
    SUBMIT,
    "Hand in the finished dossier. Call it once, alone, when the investigation is over.",
    Dossier.model_json_schema(),
)

# It explains the job and the factory, and must never hint at the cause of any level.
SYSTEM = f"""You investigate incidents in a cookie factory and explain their root cause.

The factory has production lines. Each line has a forming station (FORM), a flowpack wrapper (FLOW)
and an inspection station (INSP). A day has three shifts: T1, T2 and T3.

How to work:
- Use the tools to read the factory's records. You may make at most {MAX_TOOL_CALLS} tool calls.
- Compare the incident with other lines and with earlier shifts before you conclude.
- The station that stopped is where the problem showed up. It may not be the cause.
- Cite only IDs that a tool returned to you. Never guess an ID.
- If the records do not support a cause, use the status insufficient_evidence and say what is
  missing. That is a good answer; a guess is not.
- Write in English. Finish by calling {SUBMIT}."""


class IncidentNotFound(Exception):
    pass


class LLMNotConfigured(Exception):
    pass


class TriageFailed(Exception):
    """A triage that ran and gave no dossier. The run is saved with the same code."""

    def __init__(self, code: str, **details: Any) -> None:
        super().__init__(code)
        self.code = code
        self.details = details


@dataclass
class _Run:
    """What a triage did and spent so far."""

    model: str
    started: float = field(default_factory=time.monotonic)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0

    def seconds(self) -> float:
        return time.monotonic() - self.started

    def meta(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "tool_calls": self.tool_calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "latency_ms": round(self.seconds() * 1000),
        }


def triage(
    store: GameStore,
    llm: LLMClient | None,
    game_id: str,
    incident_id: str,
    max_seconds: float = MAX_SECONDS,
) -> dict[str, Any]:
    """Investigate one incident. Returns the dossier, or raises TriageFailed; saves both."""
    with store.read(game_id) as conn:
        found = conn.execute(
            "SELECT 1 FROM mes.incidents WHERE game_id = %s AND incident_id = %s",
            (game_id, incident_id),
        ).fetchone()
    if found is None:
        raise IncidentNotFound(incident_id)
    if llm is None:
        raise LLMNotConfigured

    run = _Run(llm.model)
    try:
        dossier = _investigate(store, llm, game_id, incident_id, run, max_seconds)
    except TriageFailed as failure:
        run_id = _save(store, game_id, incident_id, run, error_code=failure.code)
        failure.details |= {"run_id": run_id, **run.meta()}
        raise
    run_id = _save(store, game_id, incident_id, run, dossier=dossier)
    return {
        "run_id": run_id,
        "incident_id": incident_id,
        **dossier.model_dump(),
        "meta": run.meta(),
    }


def _investigate(
    store: GameStore,
    llm: LLMClient,
    game_id: str,
    incident_id: str,
    run: _Run,
    max_seconds: float,
) -> Dossier:
    messages: list[Message] = [UserMessage(f"Investigate incident {incident_id}.")]
    tools = [*tool_specs(), SUBMIT_TOOL]
    while True:
        remaining = max_seconds - run.seconds()
        if remaining <= 0:
            raise TriageFailed("triage_timeout")
        try:
            turn = llm.complete(SYSTEM, messages, tools, remaining)
        except LLMTimeout as error:
            raise TriageFailed("triage_timeout") from error
        except LLMRateLimited as error:
            raise TriageFailed("llm_rate_limited") from error
        except LLMError as error:
            raise TriageFailed("llm_unavailable") from error
        run.input_tokens += turn.input_tokens
        run.output_tokens += turn.output_tokens

        if not turn.tool_calls:
            raise TriageFailed("dossier_missing")
        for call in turn.tool_calls:
            if call.name == SUBMIT:
                return _checked_dossier(store, game_id, call.arguments)

        results = [_answer(store, game_id, call, run) for call in turn.tool_calls]
        messages += [turn, ToolResults(results)]


def _answer(store: GameStore, game_id: str, call: ToolCall, run: _Run) -> ToolResult:
    if len(run.tool_calls) == MAX_TOOL_CALLS:
        raise TriageFailed("tool_call_limit")
    content = run_tool(store, game_id, call)
    run.tool_calls.append(
        {
            "name": call.name,
            "arguments": call.arguments,
            "row_count": len(content.get("rows", [])),
        }
    )
    return ToolResult(call.id, call.name, content)


def _checked_dossier(store: GameStore, game_id: str, arguments: dict[str, Any]) -> Dossier:
    """The guardrails: the contract first, then every ID. A dossier that fails goes nowhere."""
    try:
        dossier = Dossier.model_validate(arguments)
    except ValidationError as error:
        problems = [
            {"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in error.errors()
        ]
        raise TriageFailed("dossier_invalid", problems=problems) from error
    with mes_reader(store) as conn:
        invented = invented_ids(conn, game_id, dossier)
    if invented:
        raise TriageFailed("invented_id", invented_ids=invented)
    return dossier


def _save(
    store: GameStore,
    game_id: str,
    incident_id: str,
    run: _Run,
    dossier: Dossier | None = None,
    error_code: str | None = None,
) -> str:
    """Record the run. The game is locked only now: a model can take a minute to answer."""
    with store.write(game_id) as (conn, _):
        number = conn.execute(
            "SELECT COUNT(*) + 1 AS next FROM ai.triage_runs WHERE game_id = %s", (game_id,)
        ).fetchone()["next"]
        run_id = f"TR-{number:04d}"
        insert(
            conn,
            "ai.triage_runs",
            [
                run.meta()
                | {
                    "game_id": game_id,
                    "run_id": run_id,
                    "incident_id": incident_id,
                    "status": "completed" if dossier else "failed",
                    "error_code": error_code,
                    "dossier": Jsonb(dossier.model_dump()) if dossier else None,
                    "tool_calls": Jsonb(_storable(run.tool_calls)),
                }
            ],
        )
    return run_id


def _storable(value: Any) -> Any:
    """The same value without NUL and broken Unicode: a model may write them, Postgres refuses."""
    if isinstance(value, str):
        return value.encode(errors="ignore").decode().replace("\x00", "")
    if isinstance(value, dict):
        return {_storable(key): _storable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_storable(item) for item in value]
    return value
