"""A model that follows a script: real tools and a real database, no network and no cost."""

from collections.abc import Callable
from typing import Any

from ai.llm import Message, ModelTurn, ToolCall, ToolSpec

type Step = ModelTurn | Exception | Callable[[list[Message]], ModelTurn]


class FakeLLM:
    model = "fake"

    def __init__(self, *steps: Step) -> None:
        self.steps = list(steps)
        # What each call received, to check what the model could see.
        self.calls: list[tuple[str, list[Message], list[ToolSpec], float]] = []

    def complete(
        self, system: str, messages: list[Message], tools: list[ToolSpec], timeout: float
    ) -> ModelTurn:
        self.calls.append((system, list(messages), tools, timeout))
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step(messages) if callable(step) else step


def use(name: str, **arguments: Any) -> ToolCall:
    return ToolCall(f"call-{name}", name, arguments)


def turn(*calls: ToolCall, text: str = "") -> ModelTurn:
    return ModelTurn(text=text, tool_calls=list(calls), input_tokens=100, output_tokens=20)


def dossier(**changes: Any) -> dict[str, Any]:
    return {
        "status": "diagnosed",
        "causes": [
            {
                "category": "material_lot",
                "cause_id": "LOT-FILM-0042",
                "summary": "Both lines jammed at the seal while running LOT-FILM-0042.",
                "confidence": 0.9,
                "evidence_ids": ["LOT-FILM-0042", "L1-FLOW", "L2-FLOW", "D002-T1"],
            }
        ],
        "recommended_actions": [
            {
                "action": "segregate_lot",
                "target_id": "LOT-FILM-0042",
                "rationale": "Stop the film from reaching another shift.",
            }
        ],
        "missing_evidence": [],
    } | changes


def submit(**changes: Any) -> ModelTurn:
    return turn(use("submit_dossier", **dossier(**changes)))


def investigation() -> list[ModelTurn]:
    """How a good inspector would work on the incident of the film_lot_defect level."""
    return [
        turn(use("get_incident", incident_id="INC-0001")),
        turn(
            use("get_line_downtime", line_id="L1", shift_id="D002-T1"),
            use("get_line_downtime", line_id="L2", shift_id="D002-T1"),
        ),
        turn(use("get_material_consumption", shift_id="D002-T1")),
        turn(use("trace_material_lot", lot_id="LOT-FILM-0042")),
        submit(),
    ]


CAUSE = dossier()["causes"][0]
