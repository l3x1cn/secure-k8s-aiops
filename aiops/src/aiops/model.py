"""Model detekcji anomalii (T23): osobny detektor dla każdej usługi, uczony na rozgrzewce.

Detektory (docs/detekcja.md):
- `isolation-forest`: StandardScaler + IsolationForest(n_estimators=200, random_state=42),
  wynik = −score_samples (większy = bardziej anomalny);
- `zscore`: kroczący z-score, max |z| po cechach względem poprzednich 30 min danych.

Próg = THRESHOLD_PERCENTILE wyników z rozgrzewki. Rozgrzewka to pierwsze TRAIN_WINDOW
danych usługi: zmienna środowiska, domyślnie 30m (e2e w CI: 10m, T28). Wejście: ramka
aiops.features (indeks service, timestamp, pełna siatka co STEP_SECONDS).
"""

import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol, Self

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from aiops.features import FEATURE_COLUMNS, SERVICES, STEP_SECONDS

TRAIN_WINDOW_ENV = "TRAIN_WINDOW"
DEFAULT_TRAIN_WINDOW = "30m"
STEP = pd.Timedelta(seconds=STEP_SECONDS)
# Próg: percentyl wyników z rozgrzewki (docs/detekcja.md, „Decyzja”).
THRESHOLD_PERCENTILE = 99.5
# Najmniej wyników z rozgrzewki, z których liczy się próg (5 min danych).
MIN_TRAIN_ROWS = 10
N_ESTIMATORS = 200
RANDOM_STATE = 42
# Dolna granica odchylenia cechy dla |z| (aiops/notebooks/01-prototyp.ipynb, komórka 6):
# błędy, restarty i odrzucenia są w ruchu bazowym stale zerowe, więc ich odchylenie to 0.
STD_FLOOR = pd.Series(
    {
        "cpu_usage_ratio_of_limit": 0.02,
        "memory_working_set_ratio_of_limit": 0.02,
        "network_rx_bytes_rate1m": 200.0,
        "network_tx_bytes_rate1m": 500.0,
        "http_requests_rate1m": 0.5,
        "http_errors_ratio_rate1m": 0.01,
        "http_latency_p95_seconds_1m": 0.01,
        "restarts_increase5m": 0.5,
        "policy_drops_rate1m": 0.5,
    }
)[FEATURE_COLUMNS]
# Kroczący z-score: historia punktu to poprzednie 30 min (okres ruchu Locusta, T18),
# niezależnie od TRAIN_WINDOW: 10 min (e2e w CI) nie obejmuje okresu ruchu. Wynik ma
# punkt z co najmniej Z_MIN_HISTORY wcześniejszymi krokami (5 min).
ZSCORE_HISTORY = pd.Timedelta(minutes=30)
Z_MIN_HISTORY = 10
DETECTORS = ("isolation-forest", "zscore")
# Cechy o największym |z| w logu analizy detektora (T24) i w raporcie aiops.score.
TOP_FEATURES = 3


def largest_zscores(z: pd.Series, n: int = TOP_FEATURES) -> pd.Series:
    """`n` cech o największym |z| z wiersza zscores(): wartości ze znakiem, od największego |z|."""

    return z[z.abs().nlargest(n).index]


class Detector(Protocol):
    threshold: float
    # Liczba wyników z rozgrzewki, z których policzono próg.
    train_rows: int

    def fit(self, train: pd.DataFrame) -> Self: ...

    def score(self, frame: pd.DataFrame) -> pd.Series: ...

    def zscores(self, frame: pd.DataFrame) -> pd.DataFrame: ...


def parse_window(value: str) -> pd.Timedelta:
    """`<N>s` albo `<N>m` (N ≥ 1), jak `--gap` w chaos/run.py."""

    match = re.fullmatch(r"(\d+)([sm])", value)
    if match is None or int(match[1]) == 0:
        raise ValueError(f"expected <N>s or <N>m with N >= 1, got {value!r}")

    return pd.Timedelta(int(match[1]), unit="min" if match[2] == "m" else "s")


def train_window(environ: Mapping[str, str] | None = None) -> pd.Timedelta:
    """Okno rozgrzewki ze zmiennej TRAIN_WINDOW, domyślnie DEFAULT_TRAIN_WINDOW."""
    env = os.environ if environ is None else environ
    return parse_window(env.get(TRAIN_WINDOW_ENV, DEFAULT_TRAIN_WINDOW))


def load_features(path: Path) -> pd.DataFrame:
    """Ramka cech z pliku Parquet zapisanego przez aiops.export."""

    if not path.is_file():
        raise ValueError(f"{path}: no such file")

    frame = pd.read_parquet(path)
    if (
        list(frame.index.names) != ["service", "timestamp"]
        or list(frame.columns) != FEATURE_COLUMNS
    ):
        raise ValueError(
            f"{path}: expected an aiops.export frame "
            f"(index service, timestamp; columns {', '.join(FEATURE_COLUMNS)})"
        )

    present = set(frame.index.get_level_values("service"))
    if present != set(SERVICES):
        raise ValueError(
            f"{path}: expected services {', '.join(SERVICES)}, "
            f"got {', '.join(sorted(map(str, present)))}"
        )

    # Kolejne wiersze muszą być kolejnymi krokami: alert `for` i godziny oceny liczą kroki.
    grids = [frame.xs(service, level="service").index for service in SERVICES]
    first = grids[0]
    if (
        not isinstance(first, pd.DatetimeIndex)
        or str(first.tz) != "UTC"
        or first.hasnans
        or not first.is_unique
        or not (first[1:] - first[:-1] == STEP).all()
        or not all(grid.equals(first) for grid in grids[1:])
    ):
        raise ValueError(
            f"{path}: expected one UTC grid with a {STEP_SECONDS} s step "
            f"shared by {', '.join(SERVICES)}"
        )

    return frame


def warmup(frame: pd.DataFrame, window: pd.Timedelta) -> pd.DataFrame:
    """Wiersze ramki jednej usługi z [pierwszy krok, pierwszy krok + window)."""
    return frame[frame.index < frame.index[0] + window]


class IsolationForestDetector:
    """StandardScaler + IsolationForest; wynik = −score_samples."""

    def __init__(self, percentile: float = THRESHOLD_PERCENTILE) -> None:
        self.percentile = percentile
        self.pipeline = make_pipeline(
            StandardScaler(),
            IsolationForest(n_estimators=N_ESTIMATORS, random_state=RANDOM_STATE),
        )
        self.threshold = float("nan")
        self.train_rows = 0

    def fit(self, train: pd.DataFrame) -> Self:
        """Uczy na pełnych wierszach (NaN = brak ewaluacji reguły, aiops.features)."""

        rows = train[FEATURE_COLUMNS].dropna()
        if len(rows) < MIN_TRAIN_ROWS:
            raise ValueError(
                f"{len(rows)} complete rows in the training window, "
                f"need at least {MIN_TRAIN_ROWS}"
            )

        self.pipeline.fit(rows)
        scores = -self.pipeline.score_samples(rows)
        self.threshold = float(np.percentile(scores, self.percentile))
        self.train_rows = len(rows)

        return self

    def score(self, frame: pd.DataFrame) -> pd.Series:
        """Wynik każdego wiersza; wiersz z NaN nie ma wyniku (NaN)."""

        features = frame[FEATURE_COLUMNS]
        complete = features.notna().all(axis=1)
        scores = pd.Series(np.nan, index=frame.index, name="score")
        if complete.any():
            scores[complete] = -self.pipeline.score_samples(features[complete])

        return scores

    def zscores(self, frame: pd.DataFrame) -> pd.DataFrame:
        """z każdej cechy względem rozgrzewki; odchylenie nie mniejsze niż STD_FLOOR."""

        scaler = self.pipeline[0]
        std = np.maximum(np.sqrt(scaler.var_), STD_FLOOR.to_numpy())

        return (frame[FEATURE_COLUMNS] - scaler.mean_) / std


class RollingZScoreDetector:
    """Kroczący z-score (docs/detekcja.md, „Alternatywa: kroczący z-score”).

    z = (x − średnia) / odchylenie z poprzednich ZSCORE_HISTORY danych (bez bieżącego
    kroku), odchylenie nie mniejsze niż STD_FLOOR; wynik = max |z| po cechach. Wiersz bez
    Z_MIN_HISTORY wcześniejszych wartości którejś cechy albo z NaN nie ma wyniku. Rozgrzewka
    wyznacza tylko próg.
    """

    def __init__(self, percentile: float = THRESHOLD_PERCENTILE) -> None:
        self.percentile = percentile
        self.threshold = float("nan")
        self.train_rows = 0

    def fit(self, train: pd.DataFrame) -> Self:
        scores = self.score(train).dropna()
        if len(scores) < MIN_TRAIN_ROWS:
            raise ValueError(
                f"{len(scores)} scored rows in the training window, "
                f"need at least {MIN_TRAIN_ROWS}"
            )

        self.threshold = float(np.percentile(scores, self.percentile))
        self.train_rows = len(scores)

        return self

    def score(self, frame: pd.DataFrame) -> pd.Series:
        return self.zscores(frame).abs().max(axis=1, skipna=False).rename("score")

    def zscores(self, frame: pd.DataFrame) -> pd.DataFrame:
        features = frame[FEATURE_COLUMNS]
        history = features.shift(1).rolling(
            int(ZSCORE_HISTORY / STEP), min_periods=Z_MIN_HISTORY
        )
        std = history.std().clip(lower=STD_FLOOR, axis=1)

        return (features - history.mean()) / std


def make_detector(name: str, percentile: float = THRESHOLD_PERCENTILE) -> Detector:
    if name == "isolation-forest":
        return IsolationForestDetector(percentile)
    if name == "zscore":
        return RollingZScoreDetector(percentile)

    raise ValueError(
        f"unknown detector {name!r}, expected one of {', '.join(DETECTORS)}"
    )


def train_services(
    frame: pd.DataFrame,
    name: str,
    window: pd.Timedelta,
    percentile: float = THRESHOLD_PERCENTILE,
) -> dict[str, Detector]:
    """Detektor każdej usługi z SERVICES uczony na rozgrzewce jej ramki."""

    detectors = {}
    for service in SERVICES:
        try:
            detectors[service] = make_detector(name, percentile).fit(
                warmup(frame.xs(service, level="service"), window)
            )
        except ValueError as exc:
            raise ValueError(f"{service}: {exc}") from exc

    return detectors
