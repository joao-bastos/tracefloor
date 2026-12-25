"""HTTP routes. They translate requests to sim/ and ai/ and back; no game rule lives here."""

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI

from ai.llm import LLMClient
from ai.triage import triage
from api.errors import add_error_handlers
from api.models import (
    DowntimeClassifyIn,
    DowntimeEventOut,
    ErrorOut,
    GameCreate,
    GameOut,
    LevelOut,
    LineLotAllocationIn,
    LineLotAllocationOut,
    LinePauseUpdate,
    LotCreate,
    LotOut,
    LotTraceOut,
    MaintenanceIn,
    OrderCreate,
    OrderOut,
    OrderReorder,
    SettingsUpdate,
    SkuCreate,
    SkuOut,
    SkuUpdate,
    StationDetailOut,
    TickAdvance,
    TriageOut,
)
from sim.engine import run_shift, run_ticks
from sim.levels import LEVEL_ORDER, LEVELS
from sim.operations import (
    allocate_line_lot,
    classify_downtime,
    receive_lot,
    reorder_orders,
    schedule_maintenance,
    segregate_lot,
    set_line_paused,
    update_settings,
)
from sim.pcp import cancel_order, create_order, list_lots, list_orders
from sim.queries import lot_trace, station_detail
from sim.recipes import create_sku, list_skus, update_sku
from sim.store import GameStore

# The default opens the local database of "supabase db start", which has no secrets.
# The cloud sets DATABASE_URL, and the password apart from it in PGPASSWORD.
DATABASE_URL = (
    os.environ.get("DATABASE_URL") or "postgresql://postgres:postgres@127.0.0.1:54422/postgres"
)


WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {status: {"model": ErrorOut} for status in statuses}


def create_app(
    database_url: str = DATABASE_URL, web_dist: Path = WEB_DIST, llm: LLMClient | None = None
) -> FastAPI:
    """Without an `llm` the game works and a triage answers llm_not_configured."""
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
        "/api/games/{game_id}/ticks",
        response_model=GameOut,
        responses=_errors(404, 409, 422, 503),
    )
    def advance_ticks(game_id: str, body: TickAdvance | None = None) -> Any:
        return run_ticks(store, game_id, body.steps if body is not None else 1)

    @app.post(
        "/api/games/{game_id}/shifts", response_model=GameOut, responses=_errors(404, 409, 503)
    )
    def advance_shift(game_id: str) -> Any:
        return run_shift(store, game_id)

    @app.get(
        "/api/games/{game_id}/orders", response_model=list[OrderOut], responses=_errors(404, 503)
    )
    def get_orders(game_id: str) -> Any:
        return list_orders(store, game_id)

    @app.post(
        "/api/games/{game_id}/orders",
        status_code=201,
        response_model=OrderOut,
        responses=_errors(404, 409, 422, 503),
    )
    def plan_order(game_id: str, body: OrderCreate) -> Any:
        return create_order(store, game_id, body.sku_id, body.line_id, body.quantity)

    @app.post(
        "/api/games/{game_id}/orders/{order_id}/cancel",
        response_model=OrderOut,
        responses=_errors(404, 409, 503),
    )
    def cancel(game_id: str, order_id: str) -> Any:
        return cancel_order(store, game_id, order_id)

    @app.get("/api/games/{game_id}/lots", response_model=list[LotOut], responses=_errors(404, 503))
    def get_lots(game_id: str) -> Any:
        return list_lots(store, game_id)

    @app.post(
        "/api/games/{game_id}/lots",
        status_code=201,
        response_model=LotOut,
        responses=_errors(404, 409, 422, 503),
    )
    def post_lot(game_id: str, body: LotCreate) -> Any:
        return receive_lot(store, game_id, body.material, body.quantity)

    @app.post(
        "/api/games/{game_id}/lots/{lot_id}/segregate",
        response_model=LotOut,
        responses=_errors(404, 409, 503),
    )
    def post_segregate_lot(game_id: str, lot_id: str) -> Any:
        return segregate_lot(store, game_id, lot_id)

    @app.put(
        "/api/games/{game_id}/lines/{line_id}/lots/{material}",
        response_model=LineLotAllocationOut,
        responses=_errors(404, 409, 422, 503),
    )
    def put_line_lot(game_id: str, line_id: str, material: str, body: LineLotAllocationIn) -> Any:
        return allocate_line_lot(store, game_id, line_id, material, body.lot_id)

    @app.patch(
        "/api/games/{game_id}/settings",
        response_model=GameOut,
        responses=_errors(404, 409, 422, 503),
    )
    def patch_settings(game_id: str, body: SettingsUpdate) -> Any:
        return update_settings(store, game_id, body.auto_replenish)

    @app.patch(
        "/api/games/{game_id}/lines/{line_id}",
        response_model=GameOut,
        responses=_errors(404, 409, 422, 503),
    )
    def patch_line(game_id: str, line_id: str, body: LinePauseUpdate) -> Any:
        return set_line_paused(store, game_id, line_id, body.paused)

    @app.put(
        "/api/games/{game_id}/lines/{line_id}/orders/reorder",
        response_model=list[OrderOut],
        responses=_errors(404, 409, 422, 503),
    )
    def put_reorder_orders(game_id: str, line_id: str, body: OrderReorder) -> Any:
        return reorder_orders(store, game_id, line_id, body.order_ids)

    @app.post(
        "/api/games/{game_id}/stations/{station_id}/maintenance",
        response_model=GameOut,
        responses=_errors(404, 409, 422, 503),
    )
    def post_maintenance(game_id: str, station_id: str, body: MaintenanceIn) -> Any:
        return schedule_maintenance(store, game_id, station_id, body.duration_minutes)

    @app.patch(
        "/api/games/{game_id}/downtime/{event_id}",
        response_model=DowntimeEventOut,
        responses=_errors(404, 422, 503),
    )
    def patch_downtime(game_id: str, event_id: str, body: DowntimeClassifyIn) -> Any:
        return classify_downtime(store, game_id, event_id, body.operator_reason, body.operator_note)

    @app.get(
        "/api/games/{game_id}/stations/{station_id}",
        response_model=StationDetailOut,
        responses=_errors(404, 503),
    )
    def get_station_detail(game_id: str, station_id: str) -> Any:
        return station_detail(store, game_id, station_id)

    @app.get(
        "/api/games/{game_id}/lots/{lot_id}/trace",
        response_model=LotTraceOut,
        responses=_errors(404, 503),
    )
    def get_lot_trace(game_id: str, lot_id: str) -> Any:
        return lot_trace(store, game_id, lot_id)

    @app.get("/api/games/{game_id}/skus", response_model=list[SkuOut], responses=_errors(404, 503))
    def get_skus(game_id: str) -> Any:
        return list_skus(store, game_id)

    @app.post(
        "/api/games/{game_id}/skus",
        status_code=201,
        response_model=SkuOut,
        responses=_errors(404, 409, 422, 503),
    )
    def post_sku(game_id: str, body: SkuCreate) -> Any:
        return create_sku(
            store,
            game_id,
            body.sku_id,
            body.name,
            body.ideal_rate_ppm,
            body.setup_minutes,
            [item.model_dump() for item in body.bom],
        )

    @app.patch(
        "/api/games/{game_id}/skus/{sku_id}",
        response_model=SkuOut,
        responses=_errors(404, 409, 422, 503),
    )
    def patch_sku(game_id: str, sku_id: str, body: SkuUpdate) -> Any:
        return update_sku(
            store,
            game_id,
            sku_id,
            name=body.name,
            ideal_rate_ppm=body.ideal_rate_ppm,
            setup_minutes=body.setup_minutes,
            bom=[item.model_dump() for item in body.bom] if body.bom is not None else None,
        )

    @app.post(
        "/api/games/{game_id}/incidents/{incident_id}/triage",
        status_code=201,
        response_model=TriageOut,
        responses=_errors(404, 502, 503, 504),
    )
    def triage_incident(game_id: str, incident_id: str) -> Any:
        return triage(store, llm, game_id, incident_id)

    # The built web app, for every path the API does not own. In development Vite serves it.
    app.frontend("/", directory=web_dist, fallback="index.html", check_dir=False)
    return app


app = create_app()
