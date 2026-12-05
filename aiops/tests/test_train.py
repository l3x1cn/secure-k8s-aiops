from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
import pytest

from aiops.train import main

if TYPE_CHECKING:
    from conftest import Synthetic


def write(tmp_path: Path, frame: pd.DataFrame) -> Path:
    path = tmp_path / "run.parquet"
    frame.to_parquet(path)
    return path


def train(
    capsys: pytest.CaptureFixture[str],
    *args: str,
    environ: dict[str, str] | None = None,
) -> dict:
    assert main(list(args), environ={} if environ is None else environ) == 0
    return json.loads(capsys.readouterr().out)


def test_summary_has_warmup_and_threshold_of_each_service(
    tmp_path: Path, synthetic: Synthetic, capsys: pytest.CaptureFixture[str]
) -> None:
    data = write(tmp_path, synthetic.features(*synthetic.run(240)))
    summary = train(capsys, "--data", str(data))
    assert summary["data"] == str(data)
    assert summary["detector"] == "isolation-forest"
    assert summary["percentile"] == 99.5
    assert summary["train_window_seconds"] == 1800
    assert list(summary["services"]) == ["frontend", "orders"]
    for service in summary["services"].values():
        assert service["from"] == "2026-12-01T00:00:00+00:00"
        assert service["to"] == "2026-12-01T00:29:30+00:00"
        assert service["rows"] == 60
        assert service["threshold"] > 0


@pytest.mark.parametrize("detector, rows", [("isolation-forest", 20), ("zscore", 10)])
def test_train_window_comes_from_environment(
    tmp_path: Path,
    synthetic: Synthetic,
    capsys: pytest.CaptureFixture[str],
    detector: str,
    rows: int,
) -> None:
    data = write(tmp_path, synthetic.features(*synthetic.run(240)))
    summary = train(
        capsys,
        "--data",
        str(data),
        "--detector",
        detector,
        environ={"TRAIN_WINDOW": "10m"},
    )
    assert summary["train_window_seconds"] == 600
    assert summary["services"]["orders"]["to"] == "2026-12-01T00:09:30+00:00"
    assert summary["services"]["orders"]["rows"] == rows


def test_lower_percentile_gives_lower_threshold(
    tmp_path: Path, synthetic: Synthetic, capsys: pytest.CaptureFixture[str]
) -> None:
    data = write(tmp_path, synthetic.features(*synthetic.run(240)))
    default = train(capsys, "--data", str(data))
    p95 = train(capsys, "--data", str(data), "--percentile", "95")
    for service in ("frontend", "orders"):
        assert (
            p95["services"][service]["threshold"]
            < default["services"][service]["threshold"]
        )


def test_invalid_train_window_is_usage_error(
    tmp_path: Path, synthetic: Synthetic, capsys: pytest.CaptureFixture[str]
) -> None:
    data = write(tmp_path, synthetic.features(*synthetic.run(240)))
    with pytest.raises(SystemExit) as exit_info:
        main(["--data", str(data)], environ={"TRAIN_WINDOW": "1h"})
    assert exit_info.value.code == 2
    assert "TRAIN_WINDOW: expected <N>s or <N>m" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["0", "100.5", "abc"])
def test_invalid_percentile_is_usage_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], value: str
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--data", str(tmp_path / "x.parquet"), "--percentile", value], environ={})
    assert exit_info.value.code == 2
    assert "expected a percentile in (0, 100]" in capsys.readouterr().err


def test_missing_file_exits_with_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--data", str(tmp_path / "missing.parquet")], environ={}) == 1
    assert "missing.parquet: no such file" in capsys.readouterr().err


def test_frame_other_than_export_is_rejected(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = write(tmp_path, pd.DataFrame({"x": [1.0]}))
    assert main(["--data", str(data)], environ={}) == 1
    assert "expected an aiops.export frame" in capsys.readouterr().err


@pytest.mark.parametrize("change", ["missing", "duplicate"])
def test_timestamps_off_the_shared_grid_are_rejected(
    tmp_path: Path,
    synthetic: Synthetic,
    capsys: pytest.CaptureFixture[str],
    change: str,
) -> None:
    # Kolejne wiersze to kolejne kroki: luka albo powtórzony krok zmieniłby czas alertu.
    frontend, orders = synthetic.run(240)
    if change == "missing":
        orders = orders.drop(orders.index[100])
    else:
        orders = pd.concat([orders.iloc[:101], orders.iloc[100:]])
    data = write(tmp_path, synthetic.features(frontend, orders))
    assert main(["--data", str(data)], environ={}) == 1
    assert "expected one UTC grid with a 30 s step" in capsys.readouterr().err


def test_extra_service_is_rejected(
    tmp_path: Path, synthetic: Synthetic, capsys: pytest.CaptureFixture[str]
) -> None:
    frontend, orders = synthetic.run(240)
    frame = pd.concat(
        {"db": orders, "frontend": frontend, "orders": orders}, names=["service"]
    )
    data = write(tmp_path, frame)
    assert main(["--data", str(data)], environ={}) == 1
    err = capsys.readouterr().err
    assert "expected services frontend, orders, got db, frontend, orders" in err


def test_non_datetime_timestamps_are_rejected(
    tmp_path: Path, synthetic: Synthetic, capsys: pytest.CaptureFixture[str]
) -> None:
    frame = synthetic.features(*synthetic.run(240))
    frame.index = frame.index.set_levels(range(240), level="timestamp")
    data = write(tmp_path, frame)
    assert main(["--data", str(data)], environ={}) == 1
    assert "expected one UTC grid with a 30 s step" in capsys.readouterr().err


def test_service_without_enough_training_rows_exits_with_error(
    tmp_path: Path, synthetic: Synthetic, capsys: pytest.CaptureFixture[str]
) -> None:
    frontend, orders = synthetic.run(240)
    orders.iloc[:55, 0] = np.nan
    data = write(tmp_path, synthetic.features(frontend, orders))
    assert main(["--data", str(data)], environ={}) == 1
    assert capsys.readouterr().err.startswith("orders: 5 complete rows")
