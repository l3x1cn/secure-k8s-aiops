from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from aiops.evaluation import alert_state
from aiops.features import FEATURE_COLUMNS
from aiops.model import (
    DETECTORS,
    STD_FLOOR,
    IsolationForestDetector,
    RollingZScoreDetector,
    make_detector,
    parse_window,
    train_services,
    train_window,
    warmup,
)

if TYPE_CHECKING:
    from conftest import Synthetic

WINDOW = pd.Timedelta(minutes=30)
WARMUP = 60  # kroki 30 s w domyślnym TRAIN_WINDOW
SPIKE = WARMUP + 120  # skok 1 h po rozgrzewce, 6 kroków (3 min)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("30m", pd.Timedelta(minutes=30)),
        ("10m", pd.Timedelta(minutes=10)),
        ("90s", pd.Timedelta(seconds=90)),
    ],
)
def test_window_is_seconds_or_minutes(value: str, expected: pd.Timedelta) -> None:
    assert parse_window(value) == expected


@pytest.mark.parametrize("value", ["", "30", "0m", "1h", "-5m", "5 m", "1.5m"])
def test_invalid_window_is_rejected(value: str) -> None:
    with pytest.raises(ValueError, match="expected <N>s or <N>m"):
        parse_window(value)


def test_train_window_defaults_to_30m_and_reads_environment() -> None:
    assert train_window({}) == WINDOW
    assert train_window({"TRAIN_WINDOW": "10m"}) == pd.Timedelta(minutes=10)


def test_warmup_is_first_window_of_service_frame(synthetic: Synthetic) -> None:
    frame = synthetic.traffic(120, seed=0)
    rows = warmup(frame, WINDOW)
    assert len(rows) == WARMUP
    assert rows.index[-1] == frame.index[0] + pd.Timedelta(minutes=29, seconds=30)


def test_isolation_forest_is_pipeline_from_issue(synthetic: Synthetic) -> None:
    # Issue #23: StandardScaler + IsolationForest(n_estimators=200, random_state=42),
    # wynik = −score_samples, próg = 99,5. percentyl wyników z rozgrzewki.
    frame = synthetic.traffic(WARMUP + 120, seed=0)
    train = frame.iloc[:WARMUP]
    detector = IsolationForestDetector().fit(train)
    reference = make_pipeline(
        StandardScaler(), IsolationForest(n_estimators=200, random_state=42)
    ).fit(train)
    np.testing.assert_array_equal(
        detector.score(frame).to_numpy(), -reference.score_samples(frame)
    )
    assert detector.threshold == np.percentile(-reference.score_samples(train), 99.5)
    assert detector.train_rows == WARMUP


def test_isolation_forest_skips_rows_with_missing_features(
    synthetic: Synthetic,
) -> None:
    frame = synthetic.traffic(120, seed=0)
    frame.iloc[[5, 6], 0] = np.nan  # brak ewaluacji reguły w dwóch krokach rozgrzewki
    frame.iloc[100, 4] = np.nan
    detector = IsolationForestDetector().fit(frame.iloc[:WARMUP])
    assert detector.train_rows == WARMUP - 2
    missing = detector.score(frame).isna()
    assert list(np.flatnonzero(missing)) == [5, 6, 100]


def test_isolation_forest_zscores_are_relative_to_warmup_with_floor(
    synthetic: Synthetic,
) -> None:
    frame = synthetic.traffic(120, seed=0)
    train = frame.iloc[:WARMUP]
    detector = IsolationForestDetector().fit(train)
    expected = (frame - train.mean()) / np.maximum(train.std(ddof=0), STD_FLOOR)
    pd.testing.assert_frame_equal(detector.zscores(frame), expected, rtol=1e-9)


# Issue #23 dla IsolationForest: 4 h danych treningowych (480 kroków), bo z 60 wyników
# 30-min rozgrzewki próg p99,5 to praktycznie najwyższy wynik. Punkt poza zakresem treningu
# ma wynik skrajnego punktu treningowego (nasycenie), więc jeden odstający punkt rozgrzewki
# podnosi próg ponad wynik skoku (docs/detekcja.md, „Wyniki na klastrze (T23)”).
IF_TRAIN = 480


def test_isolation_forest_trained_on_4h_detects_traffic_spike(
    synthetic: Synthetic,
) -> None:
    frame = synthetic.traffic(IF_TRAIN + 960, seed=0)
    detector = IsolationForestDetector().fit(frame.iloc[:IF_TRAIN])
    spiked = synthetic.spike(frame, first=IF_TRAIN + 120)
    state = alert_state(detector.score(spiked) > detector.threshold)
    # Alert `for: 1m` w [początek, koniec + 5 min), przed skokiem bez alertu.
    assert state.iloc[IF_TRAIN + 120 : IF_TRAIN + 136].any()
    assert not state.iloc[IF_TRAIN : IF_TRAIN + 120].any()


def test_isolation_forest_trained_on_4h_flags_at_most_1_percent_of_normal_points(
    synthetic: Synthetic,
) -> None:
    frame = synthetic.traffic(IF_TRAIN + 960, seed=0)
    detector = IsolationForestDetector().fit(frame.iloc[:IF_TRAIN])
    scores = detector.score(frame.iloc[IF_TRAIN:])
    assert (scores > detector.threshold).mean() <= 0.01


def test_zscore_detects_traffic_spike(synthetic: Synthetic) -> None:
    frame = synthetic.spike(synthetic.traffic(SPIKE + 120, seed=0), first=SPIKE)
    detector = RollingZScoreDetector().fit(frame.iloc[:WARMUP])
    state = alert_state(detector.score(frame) > detector.threshold)
    assert state.iloc[SPIKE : SPIKE + 16].any()
    assert not state.iloc[WARMUP:SPIKE].any()


def test_zscore_flags_at_most_1_percent_of_normal_points(synthetic: Synthetic) -> None:
    frame = synthetic.traffic(WARMUP + 960, seed=0)
    detector = RollingZScoreDetector().fit(frame.iloc[:WARMUP])
    scores = detector.score(frame).iloc[WARMUP:]
    assert (scores > detector.threshold).mean() <= 0.01


def test_zscore_sees_feature_constant_in_warmup(synthetic: Synthetic) -> None:
    # S3: udział 5xx jest w rozgrzewce stale 0, więc IsolationForest nie ma po nim podziałów.
    frame = synthetic.traffic(SPIKE + 120, seed=0)
    errors = FEATURE_COLUMNS.index("http_errors_ratio_rate1m")
    frame.iloc[SPIKE : SPIKE + 6, errors] = 0.5
    detector = RollingZScoreDetector().fit(frame.iloc[:WARMUP])
    state = alert_state(detector.score(frame) > detector.threshold)
    assert state.iloc[SPIKE : SPIKE + 6 + 10].any()
    top = detector.zscores(frame).iloc[SPIKE].abs().idxmax()
    assert top == "http_errors_ratio_rate1m"


def test_zscore_scores_only_rows_with_history(synthetic: Synthetic) -> None:
    frame = synthetic.traffic(WARMUP, seed=0)
    detector = RollingZScoreDetector().fit(frame)
    assert detector.score(frame).isna().tolist() == [True] * 10 + [False] * 50
    assert detector.train_rows == 50


@pytest.mark.parametrize(
    ("name", "rows", "message"),
    [
        (
            "isolation-forest",
            9,
            "9 complete rows in the training window, need at least 10",
        ),
        ("zscore", 19, "9 scored rows in the training window, need at least 10"),
    ],
)
def test_training_needs_ten_scores(
    synthetic: Synthetic, name: str, rows: int, message: str
) -> None:
    frame = synthetic.traffic(rows, seed=0)
    with pytest.raises(ValueError, match=message):
        make_detector(name).fit(frame)


def test_zscore_history_is_previous_30_minutes(synthetic: Synthetic) -> None:
    frame = synthetic.traffic(120, seed=0)
    history = frame.iloc[40:100]  # 60 kroków przed krokiem 100, bez niego
    expected = (frame.iloc[100] - history.mean()) / np.maximum(history.std(), STD_FLOOR)
    actual = RollingZScoreDetector().zscores(frame).iloc[100]
    pd.testing.assert_series_equal(actual, expected, check_names=False, rtol=1e-9)


@pytest.mark.parametrize("name", DETECTORS)
def test_each_service_is_trained_on_its_warmup(synthetic: Synthetic, name: str) -> None:
    frame = synthetic.features(*synthetic.run(120))
    detectors = train_services(frame, name, WINDOW)
    assert list(detectors) == ["frontend", "orders"]
    for service, detector in detectors.items():
        own = make_detector(name).fit(frame.xs(service, level="service").iloc[:WARMUP])
        assert detector.threshold == own.threshold


def test_service_without_enough_rows_is_named(synthetic: Synthetic) -> None:
    frontend, orders = synthetic.run(120)
    orders.iloc[:55, 0] = np.nan
    with pytest.raises(ValueError, match="^orders: 5 complete rows"):
        train_services(synthetic.features(frontend, orders), "isolation-forest", WINDOW)
