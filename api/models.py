"""The API contract. web/ generates its TypeScript types from these models (AD-010)."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StrictInt


class LevelOut(BaseModel):
    level_id: str
    available: bool = Field(description="false while the level is locked")
    shifts: int | None = Field(description="null while the level is locked")
    difficulty: int | None = Field(description="null while the level is locked")


class GameCreate(BaseModel):
    level_id: str
    seed: Annotated[StrictInt, Field(ge=0, le=2**31 - 1)] | None = None


class StationOut(BaseModel):
    station_id: str
    kind: Literal["forming", "flowpack", "inspection"]
    status: Literal["ok", "alert", "stopped", "idle"] | None = Field(
        description="null before the first shift"
    )
    downtime_min: int
    symptom: str | None = Field(description="Main symptom when the status is alert or stopped")


class LineOut(BaseModel):
    line_id: str
    oee: float | None
    availability: float | None
    performance: float | None
    quality: float | None
    scrap_rate: float | None
    produced: int = Field(description="Good packs made in the last shift")
    stations: list[StationOut]


class IncidentOut(BaseModel):
    incident_id: str
    shift_id: str
    station_ids: list[str]
    symptom: str


class GameOut(BaseModel):
    game_id: str
    level_id: str
    seed: int
    status: Literal["running", "finished"]
    shift_count: int
    shifts_run: int
    day: int
    shift: Literal["T1", "T2", "T3"] | None
    last_shift_id: str | None
    lines: list[LineOut]
    open_incidents: list[IncidentOut]


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any]


class ErrorOut(BaseModel):
    error: ErrorDetail
