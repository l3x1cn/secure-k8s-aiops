import json
import re
from pathlib import Path

import pandas as pd
import pytest

from aiops.evaluation import (
    Alert,
    Label,
    Run,
    alert_starts,
    alert_state,
    evaluate,
    load_labels,
    load_run,
    matching_label,
)

T0 = pd.Timestamp("2026-12-01T10:00:00Z")
# Przykład linii z docs/architektura.md („Scenariusze awarii”, labels.jsonl).
LINE = {
    "scenario": "S1",
    "name": "cpu",
    "target": "orders",
    "start": "2026-11-24T10:10:00+00:00",
    "end": "2026-11-24T10:14:00+00:00",
}


def at(minutes: float) -> pd.Timestamp:
    return T0 + pd.Timedelta(minutes=minutes)


S1 = Label("S1", "cpu", "orders", at(0), at(4))


def test_alert_fires_when_flag_holds_for_one_minute() -> None:
    index = pd.date_range(T0, periods=9, freq="30s")
    flags = pd.Series([False, True, True, True, True, False, True, True, False], index)
    state = alert_state(flags)
    assert state.tolist() == [
        False,
        False,
        False,
        True,
        True,
        False,
        False,
        False,
        False,
    ]
    assert alert_starts(state) == [index[3]]


def test_each_firing_period_has_its_own_start() -> None:
    index = pd.date_range(T0, periods=10, freq="30s")
    flags = pd.Series([True] * 4 + [False] + [True] * 5, index)
    assert alert_starts(alert_state(flags)) == [index[2], index[7]]


@pytest.mark.parametrize(
    ("service", "minutes", "detected", "false_alarm"),
    [
        ("orders", 1, True, False),  # w oknie, opóźnienie 1 min
        ("orders", 8.5, True, False),  # koniec + 4,5 min
        ("orders", 9, True, False),  # koniec + 5 min: okno domknięte (T30)
        ("orders", 9.5, False, True),  # po końcu + 5 min
        ("orders", -0.5, False, False),  # start − 30 s: ani wykrycie, ani alarm
        ("orders", -1, False, False),  # start − 1 min: okno domknięte (T30)
        ("orders", -1.5, False, True),  # przed start − 1 min
        ("frontend", 1, False, False),  # inna usługa w oknie
    ],
)
def test_detection_and_false_alarm_definitions(
    service: str, minutes: float, detected: bool, false_alarm: bool
) -> None:
    evaluation = evaluate([Alert(service, at(minutes))], [S1], at(-30), at(30))
    assert evaluation.detected == int(detected)
    assert len(evaluation.false_alarms) == int(false_alarm)


def test_first_target_alert_is_the_detection() -> None:
    alerts = [Alert("orders", at(3)), Alert("orders", at(2)), Alert("frontend", at(1))]
    evaluation = evaluate(alerts, [S1], at(-30), at(30))
    [detection] = evaluation.detections
    assert detection.alert == Alert("orders", at(2))
    assert detection.delay == pd.Timedelta(minutes=2)
    assert evaluation.alerts == sorted(alerts, key=lambda alert: alert.start)


def test_only_alerts_in_scored_range_count_and_hours_are_steps() -> None:
    alerts = [Alert("orders", at(-31)), Alert("orders", at(10))]
    evaluation = evaluate(alerts, [], at(-30), at(29.5))
    assert evaluation.alerts == [Alert("orders", at(10))]
    assert evaluation.hours == 1.0
    assert evaluation.false_alarms_per_hour == 1.0


def test_empty_scored_range_is_rejected() -> None:
    with pytest.raises(ValueError, match="empty scored range"):
        evaluate([], [], at(1), at(0))


def test_alert_matches_first_label_window() -> None:
    s2 = Label("S2", "memory", "orders", at(6), at(9))
    assert matching_label(at(5.5), [S1, s2]) == S1
    assert matching_label(at(14), [S1, s2]) == s2
    assert matching_label(at(14.5), [S1, s2]) is None


def test_labels_are_read_from_orchestrator_jsonl(tmp_path: Path) -> None:
    path = tmp_path / "labels.jsonl"
    path.write_text(json.dumps(LINE) + "\n\n", encoding="utf-8")
    assert load_labels(path) == [
        Label(
            "S1",
            "cpu",
            "orders",
            pd.Timestamp("2026-11-24T10:10:00Z"),
            pd.Timestamp("2026-11-24T10:14:00Z"),
        )
    ]


def test_empty_labels_file_has_no_labels(tmp_path: Path) -> None:
    path = tmp_path / "labels.jsonl"
    path.write_text("", encoding="utf-8")
    assert load_labels(path) == []


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("{", "Expecting property name"),
        ('["S1"]', "expected a JSON object"),
        ('{"scenario": "S1"}', "missing name, target, start, end"),
        (json.dumps(LINE | {"target": "db"}), "unknown target 'db'"),
        (
            json.dumps(LINE | {"start": "2026-11-24T10:10:00"}),
            "expected time with timezone",
        ),
        (
            json.dumps(LINE | {"end": "2026-11-24T10:09:00+00:00"}),
            "end is before start",
        ),
        (json.dumps(LINE | {"start": 1}), "expected ISO 8601 time"),
    ],
)
def test_invalid_label_is_reported_with_line_number(
    tmp_path: Path, line: str, message: str
) -> None:
    path = tmp_path / "labels.jsonl"
    path.write_text(json.dumps(LINE) + "\n" + line + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=f"labels.jsonl:2: {message}"):
        load_labels(path)


def test_measures_follow_notebook_definitions() -> None:
    s2 = Label("S2", "memory", "orders", at(20), at(23))
    alerts = [Alert("orders", at(1)), Alert("frontend", at(2)), Alert("orders", at(40))]
    evaluation = evaluate(alerts, [S1, s2], at(-30), at(60))
    assert evaluation.recall == 0.5
    # frontend w oknie S1 nie jest wykryciem, ale nie jest też fałszywym alarmem.
    assert evaluation.precision == 2 / 3
    assert evaluation.f1 == pytest.approx(4 / 7)
    assert evaluation.mean_delay == pd.Timedelta(minutes=1)


def test_measures_without_alerts_or_labels() -> None:
    quiet = evaluate([], [S1], at(-30), at(30))
    assert (quiet.recall, quiet.precision, quiet.f1) == (0.0, None, 0.0)
    assert quiet.mean_delay is None
    unlabelled = evaluate([Alert("orders", at(1))], [], at(-30), at(30))
    assert (unlabelled.recall, unlabelled.precision, unlabelled.f1) == (
        None,
        0.0,
        None,
    )


def test_zero_step_counts_hours_between_range_ends() -> None:
    evaluation = evaluate(
        [Alert("orders", at(60))], [], at(0), at(60), step=pd.Timedelta(0)
    )
    assert evaluation.hours == 1.0
    assert evaluation.alerts == [Alert("orders", at(60))]
    with pytest.raises(ValueError, match="empty scored range"):
        evaluate([], [], at(0), at(0), step=pd.Timedelta(0))


RUN = {
    "commit": "abc1234",
    "start": "2026-12-01T10:00:00+00:00",
    "end": "2026-12-01T11:00:00+00:00",
}


def test_run_is_read_from_run_json(tmp_path: Path) -> None:
    path = tmp_path / "run.json"
    path.write_text(json.dumps(RUN), encoding="utf-8")
    assert load_run(path) == Run(
        "abc1234",
        pd.Timestamp("2026-12-01T10:00:00Z"),
        pd.Timestamp("2026-12-01T11:00:00Z"),
    )


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("{", "Expecting property name"),
        ('["abc1234"]', "expected a JSON object"),
        ('{"commit": "abc1234"}', "missing start, end"),
        (json.dumps(RUN | {"end": None}), "run has not finished (end is null)"),
        (
            json.dumps(RUN | {"start": "2026-12-01T10:00:00"}),
            "expected time with timezone",
        ),
        (json.dumps(RUN | {"end": RUN["start"]}), "end is not after start"),
    ],
)
def test_invalid_run_json_is_reported(
    tmp_path: Path, content: str, message: str
) -> None:
    path = tmp_path / "run.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=re.escape(f"run.json: {message}")):
        load_run(path)
