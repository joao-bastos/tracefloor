"""The API contract. web/ generates its TypeScript types from these models (AD-010)."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StrictFloat, StrictInt

from ai.dossier import Dossier


class LevelOut(BaseModel):
    level_id: str
    available: bool = Field(description="false while the level is locked")
    shifts: int | None = Field(description="null while the level is locked")
    difficulty: int | None = Field(description="null while the level is locked")


class GameCreate(BaseModel):
    level_id: str
    seed: Annotated[StrictInt, Field(ge=0, le=2**31 - 1)] | None = None


class TickAdvance(BaseModel):
    # StrictInt rejects "1", 1.5, True (422 invalid_request); sim/ validates 1..32 (invalid_steps).
    steps: StrictInt = 1


class StationOut(BaseModel):
    station_id: str
    kind: Literal["forming", "flowpack", "inspection"]
    status: Literal["ok", "alert", "stopped", "idle"] | None = Field(
        description="null before the first shift"
    )
    live_status: (
        Literal["running", "stopped", "setup", "paused", "starved", "maintenance", "idle"] | None
    ) = Field(description="Live status during the most recent 15-minute tick; null before tick 1")
    downtime_min: int
    symptom: str | None = Field(description="Main symptom when the status is alert or stopped")


class LineOut(BaseModel):
    line_id: str
    paused: bool = False
    oee: float | None
    availability: float | None
    performance: float | None
    quality: float | None
    scrap_rate: float | None
    produced: int = Field(description="Good packs made in the current or last shift")
    stars: int | None = Field(
        default=None, description="1-3 shift stars from OEE and scrap; null when idle"
    )
    stations: list[StationOut]


class IncidentOut(BaseModel):
    incident_id: str
    shift_id: str
    station_ids: list[str]
    symptom: str


class GameOut(BaseModel):
    game_id: str
    level_id: str
    mode: Literal["level", "sandbox"]
    seed: int
    status: Literal["running", "finished"]
    shift_count: int | None
    shifts_run: int
    day: int
    shift: Literal["T1", "T2", "T3"] | None
    shift_minute: int
    clock_time: str
    shift_in_progress: bool
    auto_replenish: bool
    last_shift_id: str | None
    plant_oee: float | None = Field(
        default=None, description="Plant-wide OEE weighted by planned_time across active lines"
    )
    shift_stars: int | None = Field(
        default=None, description="Half-up mean of active line stars (1-3); null when no line ran"
    )
    lines: list[LineOut]
    skus: list[str] = Field(description="The SKUs an order can make")
    open_incidents: list[IncidentOut]


class BomItem(BaseModel):
    material: Literal["DOUGH", "FILL", "FILM", "BOX"]
    quantity: StrictInt | StrictFloat
    unit: Literal["kg", "roll", "unit"]
    basis: Literal["per_pack", "per_shift_roll"]


class SkuCreate(BaseModel):
    sku_id: str
    name: str
    ideal_rate_ppm: StrictInt
    setup_minutes: StrictInt
    bom: list[BomItem]


class SkuUpdate(BaseModel):
    name: str | None = None
    ideal_rate_ppm: StrictInt | None = None
    setup_minutes: StrictInt | None = None
    bom: list[BomItem] | None = None


class SkuOut(BaseModel):
    sku_id: str
    name: str
    origin: Literal["builtin", "player"]
    ideal_rate_ppm: int
    setup_minutes: int
    bom: list[BomItem]


class OrderCreate(BaseModel):
    sku_id: str
    line_id: str
    # Any number reaches sim/, which answers invalid_quantity for 0, -3 or 1.5 (criterion 27).
    quantity: StrictInt | StrictFloat


class OrderOut(BaseModel):
    order_id: str
    sku_id: str
    line_id: str
    quantity: int
    produced: int
    status: Literal["planned", "running", "completed", "cancelled"]
    position: int = Field(description="Place in the line's queue; the line makes the lowest first")
    cancellable: bool = Field(description="Only an order the player planned, while still planned")
    reorderable: bool = Field(description="Only an order the player planned, while still planned")


class OrderReorder(BaseModel):
    order_ids: list[str]


class LotCreate(BaseModel):
    material: str
    quantity: StrictInt | StrictFloat | None = None


class LotOut(BaseModel):
    lot_id: str
    material: Literal["DOUGH", "FILL", "FILM", "BOX"]
    status: Literal["released", "in_use", "consumed", "segregated"]
    quantity: float
    remaining: float
    unit: Literal["kg", "roll", "unit"]
    segregable: bool
    allocatable: bool
    allocated_lines: list[str]


class LineLotAllocationIn(BaseModel):
    lot_id: str | None


class LineLotAllocationOut(BaseModel):
    line_id: str
    material: Literal["DOUGH", "FILL", "FILM", "BOX"]
    lot_id: str | None


class SettingsUpdate(BaseModel):
    auto_replenish: bool


class LinePauseUpdate(BaseModel):
    paused: bool


class MaintenanceIn(BaseModel):
    duration_minutes: StrictInt


class DowntimeClassifyIn(BaseModel):
    operator_reason: str
    operator_note: str | None = None


class DowntimeEventOut(BaseModel):
    event_id: str
    shift_id: str
    station_id: str
    downtime_class: Literal["unplanned", "planned"]
    symptom: str
    start_minute: int
    minutes: int
    operator_reason: str | None
    operator_note: str | None
    classified_at_shift: str | None


class ActiveLotOut(BaseModel):
    material: Literal["DOUGH", "FILL", "FILM", "BOX"]
    lot_id: str | None
    source: Literal["mounted", "allocated", "consumed", "fifo", "none"]
    status: Literal["released", "in_use", "consumed", "segregated"] | None
    remaining: float | None
    unit: Literal["kg", "roll", "unit"] | None


class StationHistoryRowOut(BaseModel):
    shift_id: str
    day: int
    shift: Literal["T1", "T2", "T3"]
    status: Literal["ok", "alert", "stopped", "idle"]
    downtime_min: int
    scrap_rate: float
    symptom: str | None


class StationDetailOut(BaseModel):
    game_id: str
    game_status: Literal["running", "finished"]
    station_id: str
    line_id: str
    kind: Literal["forming", "flowpack", "inspection"]
    status: Literal["ok", "alert", "stopped", "idle"] | None
    live_status: (
        Literal["running", "stopped", "setup", "paused", "starved", "maintenance", "idle"] | None
    )
    downtime_min: int
    symptom: str | None
    maintenance_remaining_min: int
    tuned_until_shift: int | None
    line_paused: bool
    current_shift_id: str | None
    oee: float | None
    availability: float | None
    performance: float | None
    quality: float | None
    scrap_rate: float | None
    produced: int
    active_order: OrderOut | None
    active_lots: list[ActiveLotOut]
    downtime_events: list[DowntimeEventOut]
    history: list[StationHistoryRowOut]


class LotConsumptionOut(BaseModel):
    shift_id: str
    line_id: str
    order_id: str
    sku_id: str
    quantity: float
    order_status: Literal["planned", "running", "completed", "cancelled"]
    order_produced: int


class LotTraceOut(BaseModel):
    game_id: str
    game_status: Literal["running", "finished"]
    lot: LotOut
    consumptions: list[LotConsumptionOut]
    related_downtime: list[DowntimeEventOut]
    related_incidents: list[IncidentOut]


class ToolCallOut(BaseModel):
    name: str
    arguments: dict[str, Any]
    row_count: int = Field(description="Records the tool returned to the model")


class TriageMeta(BaseModel):
    model: str
    tool_calls: list[ToolCallOut]
    input_tokens: int
    output_tokens: int
    latency_ms: int


class TriageOut(Dossier):
    run_id: str
    incident_id: str
    meta: TriageMeta


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any]


class ErrorOut(BaseModel):
    error: ErrorDetail
