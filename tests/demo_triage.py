"""Shows one triage step by step, with the fake model and a throwaway database:

    uv run python -m tests.demo_triage

The tools and the database are real. The model is a script: it does not think.
"""

import json

from ai.llm import ToolResults
from ai.triage import TriageFailed, triage
from sim.engine import run_shift
from sim.store import GameStore
from tests.database import temporary_database
from tests.fake_llm import CAUSE, FakeLLM, investigation, submit


def show(title: str, value: object) -> None:
    print(f"\n{title}\n{json.dumps(value, indent=2, default=str)}")


def main() -> None:
    with temporary_database() as url:
        store = GameStore(url)
        game_id = store.create("film_lot_defect")
        for _ in range(4):
            run_shift(store, game_id)

        llm = FakeLLM(*investigation())
        result = triage(store, llm, game_id, "INC-0001")
        _, conversation, _, _ = llm.calls[-1]
        for message in conversation:
            if isinstance(message, ToolResults):
                for tool in message.results:
                    show(f"<- {tool.name} answered", tool.content)
            else:
                for call in getattr(message, "tool_calls", []):
                    print(f"\n-> model asks {call.name}({call.arguments})")
        show("== DOSSIER", result)

        invented = submit(causes=[CAUSE | {"evidence_ids": ["LOT-FILM-0099"]}])
        try:
            triage(store, FakeLLM(invented), game_id, "INC-0001")
        except TriageFailed as failure:
            show(f"== BLOCKED: {failure.code}", failure.details["invented_ids"])


if __name__ == "__main__":
    main()
