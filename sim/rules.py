"""Domain rules: pure functions, no database and no randomness.

Every threshold and formula the game shows comes from this file.
"""

from collections import Counter
from dataclasses import dataclass
from typing import Literal

StationStatus = Literal["ok", "alert", "stopped", "idle"]
DowntimeClass = Literal["unplanned", "planned"]

STOPPED_MINUTES = 60
ALERT_MINUTES = 15
ALERT_SCRAP_RATE = 0.03
HIGH_SCRAP = "high_scrap"


@dataclass(frozen=True)
class Downtime:
    station_id: str
    symptom: str
    minutes: int
    downtime_class: DowntimeClass = "unplanned"


@dataclass(frozen=True)
class Oee:
    availability: float | None
    performance: float | None
    quality: float | None
    oee: float | None


def unplanned_minutes(events: list[Downtime]) -> int:
    return sum(e.minutes for e in events if e.downtime_class == "unplanned")


def station_status(events: list[Downtime], scrap_rate: float, has_order: bool) -> StationStatus:
    """Status of one station, judged only by what happened in the shift that just ended."""
    if not has_order:
        return "idle"
    minutes = unplanned_minutes(events)
    if minutes >= STOPPED_MINUTES:
        return "stopped"
    if minutes >= ALERT_MINUTES or scrap_rate >= ALERT_SCRAP_RATE:
        return "alert"
    return "ok"


def calculate_oee(
    planned_time: float,
    run_time: float,
    total_count: int,
    good_count: int,
    ideal_cycle_time: float,
) -> Oee:
    """OEE = availability x performance x quality. A factor with no basis is None, not zero."""
    availability = run_time / planned_time if planned_time else None
    performance = min(1.0, ideal_cycle_time * total_count / run_time) if run_time else None
    quality = good_count / total_count if total_count else None
    if availability is None or performance is None or quality is None:
        oee = None
    else:
        oee = round(availability * performance * quality, 4)
    return Oee(_round(availability), _round(performance), _round(quality), oee)


def dominant_symptom(events: list[Downtime]) -> str:
    """The symptom with most unplanned minutes; alphabetical order settles a tie."""
    minutes: Counter[str] = Counter()
    for event in events:
        if event.downtime_class == "unplanned":
            minutes[event.symptom] += event.minutes
    if not minutes:
        return HIGH_SCRAP
    return min(minutes, key=lambda symptom: (-minutes[symptom], symptom))


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 4)
