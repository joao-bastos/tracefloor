import pytest

from sim.rules import (
    Downtime,
    Oee,
    calculate_oee,
    dominant_symptom,
    plant_oee,
    plant_shift_stars,
    shift_stars,
    station_status,
)


def stop(minutes, downtime_class="unplanned", symptom="jam_seal"):
    return Downtime("L1-FLOW", symptom, minutes, downtime_class)


@pytest.mark.parametrize(
    ("events", "scrap_rate", "expected"),
    [
        ([stop(60)], 0, "stopped"),
        ([stop(30), stop(30)], 0, "stopped"),
        ([stop(59)], 0, "alert"),
        ([stop(15)], 0, "alert"),
        ([stop(14)], 0, "ok"),
        ([], 0.03, "alert"),
        ([], 0.029, "ok"),
        ([stop(120, "planned")], 0, "ok"),
    ],
)
def test_station_status(events, scrap_rate, expected):  # criterion 5
    assert station_status(events, scrap_rate, has_order=True) == expected


def test_a_station_without_an_order_is_idle():  # criterion 32
    assert station_status([], 0, has_order=False) == "idle"


def test_oee_example():  # criterion 6
    assert calculate_oee(480, 432, 38_880, 36_936, 0.01) == Oee(0.9, 0.9, 0.95, 0.7695)


def test_oee_has_no_value_without_a_basis():  # criterion 6
    assert calculate_oee(0, 0, 0, 0, 0.01) == Oee(None, None, None, None)
    assert calculate_oee(480, 480, 0, 0, 0.01) == Oee(1.0, 0.0, None, None)


def test_performance_never_passes_one():  # criterion 6
    assert calculate_oee(100, 100, 12_000, 12_000, 0.01).oee == 1


def test_dominant_symptom():  # criterion 7
    assert dominant_symptom([stop(10, symptom="b"), stop(9, symptom="a")]) == "b"
    assert dominant_symptom([stop(5, symptom="b"), stop(5, symptom="a")]) == "a"
    assert dominant_symptom([stop(90, "planned", "a"), stop(5, symptom="b")]) == "b"
    assert dominant_symptom([]) == "high_scrap"


@pytest.mark.parametrize(
    ("oee", "scrap_rate", "expected"),
    [
        (None, None, None),
        (0.85, 0.019, 3),
        (0.85, None, 3),
        (0.85, 0.02, 2),
        (0.70, 0.039, 2),
        (0.69, 0.01, 1),
        (0.80, 0.04, 1),
        (0.50, 0.05, 1),
    ],
)
def test_shift_stars_thresholds(oee, scrap_rate, expected):  # diorama-ui criterion 6
    assert shift_stars(oee, scrap_rate) == expected


@pytest.mark.parametrize(
    ("stars_list", "expected"),
    [
        ([], None),
        ([None, None], None),
        ([3, None], 3),
        ([3, 2], 3),
        ([2, 1], 2),
        ([3, 1], 2),
    ],
)
def test_plant_shift_stars_half_up(stars_list, expected):  # diorama-ui criterion 6
    assert plant_shift_stars(stars_list) == expected


def test_plant_oee_weighted_by_planned_time():  # diorama-ui criterion 6
    assert plant_oee([]) is None
    assert plant_oee([(None, 0.0), (None, None)]) is None
    assert plant_oee([(0.90, 300.0), (0.60, 100.0)]) == 0.825
    assert plant_oee([(0.80, 480.0), (None, 0.0)]) == 0.8
