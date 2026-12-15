import pytest

from sim.rules import Downtime, Oee, calculate_oee, dominant_symptom, station_status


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
