from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd
import pytest

from aiops.score import main

if TYPE_CHECKING:
    from conftest import Synthetic

WARMUP = 60
SPIKE = WARMUP + 120  # skok orders 1 h po rozgrzewce, 6 kroków (3 min)
STEPS = WARMUP + 240  # 2 h po rozgrzewce


def label(frame: pd.DataFrame, scenario: str, first: int, steps: int = 6) -> str:
    timestamps = frame.index
    return json.dumps(
        {
            "scenario": scenario,
            "name": "spike",
            "target": "orders",
            "start": timestamps[first].isoformat(),
            "end": timestamps[first + steps].isoformat(),
        }
    )


def write_run(
    tmp_path: Path,
    synthetic: Synthetic,
    *lines: str,
    orders: pd.DataFrame | None = None,
) -> tuple[Path, Path]:
    frontend, normal = synthetic.run(STEPS if orders is None else len(orders))
    orders = synthetic.spike(normal, SPIKE) if orders is None else orders
    data = tmp_path / "run.parquet"
    synthetic.features(frontend, orders).to_parquet(data)
    labels = tmp_path / "labels.jsonl"
    labels.write_text("".join(line + "\n" for line in lines))
    return data, labels


def score(
    capsys: pytest.CaptureFixture[str],
    data: Path,
    labels: Path,
    *args: str,
    environ: dict[str, str] | None = None,
) -> dict:
    argv = ["--data", str(data), "--labels", str(labels), *args]
    assert main(argv, environ={} if environ is None else environ) == 0
    return json.loads(capsys.readouterr().out)


def test_labelled_spike_is_detected_without_false_alarms(
    tmp_path: Path,
    synthetic: Synthetic,
    capsys: pytest.CaptureFixture[str],
) -> None:
    orders = synthetic.spike(synthetic.run(STEPS)[1], SPIKE)
    data, labels = write_run(
        tmp_path, synthetic, label(orders, "S9", SPIKE), orders=orders
    )
    report = score(capsys, data, labels, "--detector", "zscore")
    assert report["detector"] == "zscore"
    assert report["train_window_seconds"] == 1800
    assert report["scored"] == {
        "from": "2026-12-01T00:30:00+00:00",
        "to": "2026-12-01T02:29:30+00:00",
        "hours": 2.0,
    }
    assert (report["detected"], report["scenarios"]) == (1, 1)
    assert (report["false_alarms"], report["false_alarms_per_hour"]) == (0, 0.0)
    assert (report["recall"], report["precision"], report["f1"]) == (1.0, 1.0, 1.0)
    assert report["mean_delay_seconds"] == 60.0
    # Każdy oceniany krok ma wynik; flaga w każdym z 6 kroków skoku orders.
    assert report["scored_share"] == {"frontend": 1.0, "orders": 1.0}
    assert report["flagged_share"]["frontend"] == 0.0
    assert report["flagged_share"]["orders"] >= 6 / 240
    [detection] = report["detections"]
    # Flaga w 3 kolejnych krokach: alert minutę po początku skoku (`for: 1m`).
    assert detection["delay_seconds"] == 60
    assert detection["scored_share"] == 1.0
    [alert] = [alert for alert in report["alerts"] if alert["service"] == "orders"]
    assert alert["start"] == detection["alert"]
    assert alert["scenario"] == "S9"
    assert len(alert["top_features"]) == 3


def test_isolation_forest_report_is_consistent(
    tmp_path: Path, synthetic: Synthetic, capsys: pytest.CaptureFixture[str]
) -> None:
    data, labels = write_run(tmp_path, synthetic)
    report = score(capsys, data, labels)
    assert report["detector"] == "isolation-forest"
    assert report["scored_share"] == {"frontend": 1.0, "orders": 1.0}
    flagged_share = report["flagged_share"]
    assert flagged_share.keys() == report["scored_share"].keys()
    assert all(0.0 <= share <= 1.0 for share in flagged_share.values())


def test_isolation_forest_trained_on_4h_detects_labelled_spike(
    tmp_path: Path, synthetic: Synthetic, capsys: pytest.CaptureFixture[str]
) -> None:
    first = 480 + 120  # 4 h rozgrzewki, skok godzinę później.
    orders = synthetic.spike(synthetic.run(first + 20)[1], first)
    data, labels = write_run(
        tmp_path, synthetic, label(orders, "S9", first), orders=orders
    )
    report = score(capsys, data, labels, environ={"TRAIN_WINDOW": "240m"})
    assert report["detected"] == 1


def test_unlabelled_spike_is_false_alarm(
    tmp_path: Path, synthetic: Synthetic, capsys: pytest.CaptureFixture[str]
) -> None:
    orders = synthetic.run(STEPS)[1]
    data, labels = write_run(tmp_path, synthetic, label(orders, "S9", WARMUP + 20))
    report = score(capsys, data, labels, "--detector", "zscore")
    assert report["detected"] == 0
    assert report["false_alarms"] == 1
    assert report["false_alarms_per_hour"] == 0.5
    assert (report["recall"], report["precision"], report["f1"]) == (0.0, 0.0, 0.0)
    assert report["mean_delay_seconds"] is None
    assert report["detections"][0]["alert"] is None
    assert report["detections"][0]["delay_seconds"] is None
    assert [alert["scenario"] for alert in report["alerts"]] == [None]


def test_alert_names_features_with_largest_z(
    tmp_path: Path, synthetic: Synthetic, capsys: pytest.CaptureFixture[str]
) -> None:
    orders = synthetic.run(STEPS)[1]
    orders.iloc[SPIKE : SPIKE + 6, 0] = 0.97  # S1: CPU orders na limicie
    data, labels = write_run(
        tmp_path, synthetic, label(orders, "S1", SPIKE), orders=orders
    )
    report = score(capsys, data, labels, "--detector", "zscore")
    [alert] = report["alerts"]
    assert alert["top_features"][0] == "cpu_usage_ratio_of_limit"


def test_window_coverage_counts_steps_without_score(
    tmp_path: Path, synthetic: Synthetic, capsys: pytest.CaptureFixture[str]
) -> None:
    # Dwa kroki bez cechy w oknie wykrycia: 6 kroków okna, 10 po nim i end + 5 min.
    orders = synthetic.spike(synthetic.run(STEPS)[1], SPIKE)
    orders.iloc[SPIKE + 8 : SPIKE + 10, 0] = float("nan")
    data, labels = write_run(
        tmp_path, synthetic, label(orders, "S9", SPIKE), orders=orders
    )
    report = score(capsys, data, labels, "--detector", "zscore")
    assert report["scored_share"]["orders"] == pytest.approx(238 / 240)
    [detection] = report["detections"]
    assert detection["scored_share"] == 15 / 17
    assert detection["delay_seconds"] == 60


def test_window_ending_between_last_and_next_grid_steps_is_accepted(
    tmp_path: Path, synthetic: Synthetic, capsys: pytest.CaptureFixture[str]
) -> None:
    orders = synthetic.spike(synthetic.run(STEPS)[1], SPIKE)
    # Koniec okna wykrycia wypada 10 s po ostatnim kroku danych.
    end = orders.index[-11] + pd.Timedelta(seconds=10)
    scenario = {
        "scenario": "S9",
        "name": "spike",
        "target": "orders",
        "start": orders.index[SPIKE].isoformat(),
        "end": end.isoformat(),
    }
    data, labels = write_run(tmp_path, synthetic, json.dumps(scenario), orders=orders)
    report = score(capsys, data, labels, "--detector", "zscore")
    [detection] = report["detections"]
    assert detection["delay_seconds"] == 60
    assert detection["scored_share"] == 1.0


@pytest.mark.parametrize(
    ("first", "message"),
    [
        (
            WARMUP - 2,
            "starts at 2026-12-01T00:29:00+00:00, before the end of the training window 2026-12-01T00:30:00+00:00",
        ),
        # Okno poza danymi i okno, którego 5 min po końcu wychodzi poza dane.
        (STEPS - 4, "after the last data point 2026-12-01T02:29:30+00:00"),
        (STEPS - 12, "detection window ends at 2026-12-01T02:32:00+00:00"),
        # koniec + 5 min krok za ostatnim punktem danych: okno domknięte (T30)
        (STEPS - 16, "detection window ends at 2026-12-01T02:30:00+00:00"),
    ],
)
def test_label_outside_scored_range_is_rejected(
    tmp_path: Path,
    synthetic: Synthetic,
    capsys: pytest.CaptureFixture[str],
    first: int,
    message: str,
) -> None:
    orders = synthetic.run(STEPS + 10)[1]  # znaczniki czasu także za końcem danych
    data, labels = write_run(tmp_path, synthetic, label(orders, "S1", first))
    assert main(["--data", str(data), "--labels", str(labels)], environ={}) == 1
    assert message in capsys.readouterr().err


def test_invalid_labels_are_reported(
    tmp_path: Path, synthetic: Synthetic, capsys: pytest.CaptureFixture[str]
) -> None:
    data, labels = write_run(tmp_path, synthetic, "{")
    assert main(["--data", str(data), "--labels", str(labels)], environ={}) == 1
    assert "labels.jsonl:1:" in capsys.readouterr().err


def test_export_with_only_warmup_is_rejected(
    tmp_path: Path, synthetic: Synthetic, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "warmup.parquet"
    synthetic.features(*synthetic.run(WARMUP)).to_parquet(data)
    labels = tmp_path / "labels.jsonl"
    labels.write_text("")
    assert main(["--data", str(data), "--labels", str(labels)], environ={}) == 1
    assert "no data after the training window (1800s)" in capsys.readouterr().err


def test_scored_range_starts_at_first_step_after_warmup(
    tmp_path: Path, synthetic: Synthetic, capsys: pytest.CaptureFixture[str]
) -> None:
    # Okno spoza siatki 30 s: oceniany zakres zaczyna się w pierwszym kroku po nim.
    data, labels = write_run(tmp_path, synthetic)
    argv = ["--data", str(data), "--labels", str(labels)]
    assert main(argv, environ={"TRAIN_WINDOW": "1801s"}) == 0
    assert json.loads(capsys.readouterr().out)["scored"] == {
        "from": "2026-12-01T00:30:30+00:00",
        "to": "2026-12-01T02:29:30+00:00",
        "hours": 239 * 30 / 3600,
    }
