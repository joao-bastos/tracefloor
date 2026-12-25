"""Domain rules: pure functions, no database and no randomness.

Every threshold and formula the game shows comes from this file.
"""

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

StationStatus = Literal["ok", "alert", "stopped", "idle"]
LiveStatus = Literal["running", "stopped", "setup", "paused", "starved", "maintenance", "idle"]
DowntimeClass = Literal["unplanned", "planned"]

TICK_MINUTES = 15
SHIFT_MINUTES = 480
TICKS_PER_SHIFT = SHIFT_MINUTES // TICK_MINUTES
SHIFT_NAMES = ("T1", "T2", "T3")
SHIFT_START_HOUR = {"T1": 6, "T2": 14, "T3": 22}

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


def clock_time(shift: str | None, shift_minute: int) -> str:
    """Simulated wall clock HH:MM for a shift and elapsed minute (0..480)."""
    if shift is None:
        return "06:00"
    total_minutes = (SHIFT_START_HOUR[shift] * 60 + shift_minute) % (24 * 60)
    return f"{total_minutes // 60:02d}:{total_minutes % 60:02d}"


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


def station_live_status(
    *,
    has_order: bool,
    paused: bool = False,
    in_maintenance: bool = False,
    in_setup: bool = False,
    starved: bool = False,
    unplanned_stop_in_tick: bool = False,
) -> LiveStatus:
    """Live state of a station during the most recent 15-minute tick (AD-026)."""
    if not has_order:
        return "idle"
    if paused:
        return "paused"
    if in_maintenance:
        return "maintenance"
    if unplanned_stop_in_tick:
        return "stopped"
    if in_setup:
        return "setup"
    if starved:
        return "starved"
    return "running"


def calculate_oee(
    planned_time: float,
    run_time: float,
    total_count: int,
    good_count: int,
    ideal_cycle_time: float,
) -> Oee:
    """OEE = availability x performance x quality. A factor with no basis is None, not zero."""
    return calculate_oee_from_ideal(
        planned_time, run_time, total_count, good_count, ideal_cycle_time * total_count
    )


def calculate_oee_from_ideal(
    planned_time: float,
    run_time: float,
    total_count: int,
    good_count: int,
    ideal_run_time: float,
) -> Oee:
    """OEE using accumulated ideal_run_time so SKU rate edits never alter past performance."""
    availability = run_time / planned_time if planned_time else None
    performance = min(1.0, ideal_run_time / run_time) if run_time else None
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


def shift_stars(oee: float | None, scrap_rate: float | None) -> int | None:
    """1 to 3 stars for one line's shift metrics (AD-031); None when the line has no OEE."""
    if oee is None:
        return None
    if oee >= 0.85 and (scrap_rate is None or scrap_rate < 0.02):
        return 3
    if oee >= 0.70 and (scrap_rate is None or scrap_rate < 0.04):
        return 2
    return 1


def plant_shift_stars(stars_list: Sequence[int | None]) -> int | None:
    """Deterministic half-up average of active line stars (AD-031, no banker's rounding)."""
    active = [s for s in stars_list if s is not None]
    if not active:
        return None
    return math.floor(sum(active) / len(active) + 0.5)


def plant_oee(lines_metrics: Sequence[tuple[float | None, float | None]]) -> float | None:
    """Plant-wide OEE weighted by planned_time across active lines (AD-031)."""
    weighted_sum = 0.0
    total_weight = 0.0
    for oee, planned_time in lines_metrics:
        if oee is None or planned_time is None or planned_time <= 0:
            continue
        weighted_sum += oee * planned_time
        total_weight += planned_time
    if total_weight <= 0:
        return None
    return round(weighted_sum / total_weight, 4)


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 4)
