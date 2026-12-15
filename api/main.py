"""HTTP routes. They translate requests to sim/ and back; no game rule lives here."""

import os
from typing import Any

from fastapi import FastAPI

from api.errors import add_error_handlers
from api.models import ErrorOut, GameCreate, GameOut, LevelOut
from sim.engine import run_shift
from sim.levels import LEVEL_ORDER, LEVELS
from sim.store import GameStore

# The default opens the local database of "supabase db start", which has no secrets.
# The cloud sets DATABASE_URL.
DATABASE_URL = (
    os.environ.get("DATABASE_URL") or "postgresql://postgres:postgres@127.0.0.1:54422/postgres"
)


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {status: {"model": ErrorOut} for status in statuses}


def create_app(database_url: str = DATABASE_URL) -> FastAPI:
    app = FastAPI(title="TraceFloor API")
    store = GameStore(database_url)
    add_error_handlers(app)

    @app.get("/api/levels", response_model=list[LevelOut])
    def list_levels() -> Any:
        return [
            {
                "level_id": level_id,
                "available": level is not None,
                "shifts": level.shifts if level else None,
                "difficulty": level.difficulty if level else None,
            }
            for level_id, level in ((level_id, LEVELS.get(level_id)) for level_id in LEVEL_ORDER)
        ]

    @app.post("/api/games", status_code=201, response_model=GameOut, responses=_errors(422, 503))
    def create_game(body: GameCreate) -> Any:
        return store.state(store.create(body.level_id, body.seed))

    @app.get("/api/games/{game_id}", response_model=GameOut, responses=_errors(404, 503))
    def get_game(game_id: str) -> Any:
        return store.state(game_id)

    @app.post(
        "/api/games/{game_id}/shifts", response_model=GameOut, responses=_errors(404, 409, 503)
    )
    def advance_shift(game_id: str) -> Any:
        return run_shift(store, game_id)

    return app


app = create_app()
