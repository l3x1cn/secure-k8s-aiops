import pandas as pd
import pytest

from aiops.alerts import (
    DetectorAlert,
    Episode,
    detector_alerts,
    episodes,
    pending_only,
    rule_evaluation_gaps,
)
from aiops.prometheus import PrometheusError, RangeSeries

T0 = pd.Timestamp("2026-12-01T10:00:00Z")


def at(seconds: float) -> pd.Timestamp:
    return T0 + pd.Timedelta(milliseconds=round(seconds * 1000))


def series(
    alertname: str,
    state: str,
    detector: str,
    service: str,
    *seconds: float,
    **extra: str,
) -> RangeSeries:
    labels = {
        "__name__": "ALERTS",
        "alertname": alertname,
        "alertstate": state,
        "detector": detector,
        "service": service,
        **extra,
    }
    index = pd.DatetimeIndex([at(moment) for moment in seconds])
    return RangeSeries(labels, pd.Series(1.0, index=index))


def firing(
    alertname: str, detector: str, service: str, first: float, last: float
) -> Episode:
    return Episode(alertname, service, detector, "firing", at(first), at(last))


def pending(
    alertname: str, detector: str, service: str, first: float, last: float
) -> Episode:
    return Episode(alertname, service, detector, "pending", at(first), at(last))


def test_samples_at_most_45_s_apart_form_one_episode() -> None:
    found = episodes([series("HighCPU", "firing", "rules", "orders", 0, 30, 75)])
    assert found == [firing("HighCPU", "rules", "orders", 0, 75)]


def test_longer_gap_starts_new_episode() -> None:
    found = episodes([series("HighCPU", "firing", "rules", "orders", 0, 30, 90, 120)])
    assert found == [
        firing("HighCPU", "rules", "orders", 0, 30),
        firing("HighCPU", "rules", "orders", 90, 120),
    ]


def test_series_of_one_alert_and_state_are_joined() -> None:
    found = episodes(
        [
            series("HighCPU", "firing", "rules", "orders", 0, 30),
            series("HighCPU", "firing", "rules", "orders", 60, 90, severity="warning"),
            series("HighCPU", "pending", "rules", "orders", -60, -30),
        ]
    )
    assert found == [
        pending("HighCPU", "rules", "orders", -60, -30),
        firing("HighCPU", "rules", "orders", 0, 90),
    ]


def test_series_without_samples_gives_no_episode() -> None:
    assert episodes([series("HighCPU", "firing", "rules", "orders")]) == []


def test_series_without_required_label_is_an_invalid_response() -> None:
    broken = RangeSeries(
        {"alertname": "HighCPU", "detector": "rules", "service": "orders"},
        pd.Series(1.0, index=pd.DatetimeIndex([at(0)])),
    )
    with pytest.raises(PrometheusError, match="ALERTS series without alertstate"):
        episodes([broken])


def test_sample_times_are_rounded_to_milliseconds() -> None:
    # API zwraca czas w sekundach jako float; po konwersji zostają nanosekundy.
    index = pd.to_datetime([T0.timestamp() + 15.013], unit="s", utc=True)
    labels = {
        "alertname": "AnomalyDetected",
        "alertstate": "firing",
        "detector": "ml",
        "service": "orders",
    }
    [found] = episodes([RangeSeries(labels, pd.Series(1.0, index=index))])
    assert found.first == T0 + pd.Timedelta(milliseconds=15013)


def test_rules_of_one_service_form_one_alert_while_they_overlap() -> None:
    found = [
        firing("HighErrorRate", "rules", "orders", 0, 60),
        firing("HighLatency", "rules", "orders", 30, 120),
        firing("HighErrorRate", "rules", "frontend", 0, 60),
    ]
    assert detector_alerts(found, "rules") == [
        DetectorAlert(
            "frontend", at(0), at(60), ("HighErrorRate",), ("HighErrorRate",)
        ),
        DetectorAlert(
            "orders",
            at(0),
            at(120),
            ("HighErrorRate", "HighLatency"),
            ("HighErrorRate",),
        ),
    ]


def test_hybrid_or_merges_rules_and_ml_with_other_phase() -> None:
    # Grupy reguł liczą się co 30 s z różną fazą (np. :19,013 i :53,475).
    found = [
        firing("AnomalyDetected", "ml", "orders", 19.013, 109.013),
        firing("HighErrorRate", "rules", "orders", 53.475, 113.475),
    ]
    assert detector_alerts(found, "hybrid-or") == [
        DetectorAlert(
            "orders",
            at(19.013),
            at(113.475),
            ("AnomalyDetected", "HighErrorRate"),
            ("AnomalyDetected",),
        )
    ]
    assert detector_alerts(found, "ml") == [
        DetectorAlert(
            "orders",
            at(19.013),
            at(109.013),
            ("AnomalyDetected",),
            ("AnomalyDetected",),
        )
    ]


def test_hybrid_or_attributes_start_only_to_simultaneous_sources() -> None:
    found = [
        firing("HighCPU", "rules", "orders", 19.013, 49.013),
        firing("AnomalyDetected", "ml", "orders", 19.013, 109.013),
        firing("HighErrorRate", "rules", "orders", 53.475, 113.475),
        firing("HighCPU", "rules", "orders", 109.013, 139.013),
    ]
    [alert] = detector_alerts(found, "hybrid-or")
    assert alert.start_alertnames == ("AnomalyDetected", "HighCPU")
    assert alert.alertnames == ("AnomalyDetected", "HighCPU", "HighErrorRate")


def test_touching_episodes_merge_and_separate_ones_do_not() -> None:
    found = [
        firing("HighCPU", "rules", "orders", 0, 60),
        firing("HighMemory", "rules", "orders", 90, 120),  # 60 s + 30 s: styka się
        firing("HighLatency", "rules", "orders", 151, 151),  # 1 s przerwy
    ]
    assert detector_alerts(found, "rules") == [
        DetectorAlert(
            "orders", at(0), at(120), ("HighCPU", "HighMemory"), ("HighCPU",)
        ),
        DetectorAlert("orders", at(151), at(151), ("HighLatency",), ("HighLatency",)),
    ]


def test_pending_alerts_and_other_detectors_are_not_alerts() -> None:
    found = [
        pending("HighCPU", "rules", "orders", 0, 60),
        firing("IncidentConfirmed", "hybrid", "orders", 0, 30),
    ]
    assert detector_alerts(found, "rules") == []
    assert detector_alerts(found, "hybrid-or") == []
    assert detector_alerts(found, "hybrid-and") == [
        DetectorAlert(
            "orders", at(0), at(30), ("IncidentConfirmed",), ("IncidentConfirmed",)
        )
    ]


def test_pending_only_lists_alerts_that_never_fired() -> None:
    found = [
        pending("HighCPU", "rules", "orders", 60, 150),
        pending("AnomalyDetected", "ml", "orders", 75, 105),
        firing("AnomalyDetected", "ml", "orders", 135, 255),  # 105 s + 30 s
        pending("HighLatency", "rules", "frontend", -60, 30),  # zaczął się przed oknem
        pending("HighMemory", "rules", "orders", 1000, 1030),  # poza oknem
        pending("PodRestarts", "rules", "orders", 500, 570),  # wynik po końcu danych
    ]
    window = (at(0), at(540), at(600))
    assert pending_only(found, "rules", "orders", *window) == ["HighCPU"]
    assert pending_only(found, "ml", "orders", *window) == []
    assert pending_only(found, "hybrid-or", "orders", *window) == ["HighCPU"]
    assert pending_only(found, "rules", "frontend", *window) == ["HighLatency"]


def test_rule_evaluation_gaps_include_range_ends() -> None:
    watchdog = series("Watchdog", "firing", "none", "", 30, 60, 180, 300, 330)
    # 60 s → 180 s: 2 min, czyli jeszcze bez przerwy; 180 s → 300 s też 2 min.
    assert rule_evaluation_gaps([watchdog], at(0), at(450)) == []
    assert rule_evaluation_gaps([watchdog], at(0), at(451)) == [(at(330), at(451))]
    assert rule_evaluation_gaps([], at(0), at(450)) == [(at(0), at(450))]
