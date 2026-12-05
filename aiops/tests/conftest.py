import copy
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
import pytest

from aiops.features import FEATURE_COLUMNS

# Odpowiedzi GET /api/v1/query_range nagrane na klastrze przez fixtures/record.py
# (ruch Locust, 10 min, krok 30 s): zapytanie aiops.features.feature_query
# każdej z 9 reguł service:*.
RECORDING = Path(__file__).parent / "fixtures" / "query_range.json"


class FakePrometheus:
    """Odtwarza nagranie: odpowiada tylko na nagrane zapytanie, okno i krok.

    Inne zapytanie dostaje 400, jak niepoprawne zapytanie w Prometheusie.
    """

    def __init__(self, recording: dict) -> None:
        self.window = (recording["start"], recording["end"], recording["step"])
        self.rules = copy.deepcopy(recording["rules"])

    def __call__(self, request: httpx.Request) -> httpx.Response:
        params = request.url.params
        asked = (float(params["start"]), float(params["end"]), float(params["step"]))
        for entry in self.rules.values():
            if params["query"] == entry["query"] and asked == self.window:
                return httpx.Response(200, json=entry["response"])
        return httpx.Response(
            400,
            json={"status": "error", "errorType": "bad_data", "error": "not recorded"},
        )

    def series(self, rule: str, service: str) -> dict:
        """Nagrana seria reguły dla usługi; test może ją zmienić przed zapytaniem."""
        result = self.rules[rule]["response"]["data"]["result"]
        return next(item for item in result if item["metric"]["service"] == service)

    def drop_series(self, rule: str, service: str) -> None:
        result = self.rules[rule]["response"]["data"]["result"]
        result.remove(self.series(rule, service))


@pytest.fixture(scope="session")
def recording() -> dict:
    return json.loads(RECORDING.read_text())


@pytest.fixture
def prometheus(recording: dict) -> FakePrometheus:
    return FakePrometheus(recording)


@pytest.fixture
def window(recording: dict) -> tuple[datetime, datetime]:
    return (
        datetime.fromtimestamp(recording["start"], UTC),
        datetime.fromtimestamp(recording["end"], UTC),
    )


# Syntetyczny ruch bazowy w skali z klastra (aiops/notebooks/02-eda.ipynb, „Wnioski”):
# sinusoida 30 min (Locust, T18), CPU, sieć i żądania rosną razem z ruchem, pamięć i p95
# są prawie stałe, błędy, restarty i odrzucenia są zerowe.
SYNTHETIC_START = pd.Timestamp("2026-12-01T00:00:00Z")
RPS_MEAN = {"frontend": 5.0, "orders": 1.5}


class Synthetic:
    """Ramki cech dla testów modelu, ewaluacji i CLI (deterministyczne ziarna)."""

    @staticmethod
    def traffic(steps: int, seed: int, rps_mean: float = 5.0) -> pd.DataFrame:
        """Jedna usługa: indeks `timestamp` co 30 s od SYNTHETIC_START, FEATURE_COLUMNS."""

        rng = np.random.default_rng(seed)
        t = np.arange(steps) * 30.0
        users = rps_mean * (1 + 0.8 * np.sin(2 * np.pi * t / 1800))
        noisy = np.clip(
            users + rng.normal(0, 0.06 * rps_mean, steps), 0.1 * rps_mean, None
        )
        # rate1m: średnia z dwóch kroków, jak w regułach nagrywających.
        rps = pd.Series(noisy).rolling(2, min_periods=1).mean().to_numpy()
        frame = pd.DataFrame(
            {
                "cpu_usage_ratio_of_limit": 0.0028
                + 0.0028 * rps
                + rng.normal(0, 0.0005, steps),
                "memory_working_set_ratio_of_limit": 0.17
                + rng.normal(0, 0.0005, steps),
                "network_rx_bytes_rate1m": 550 * rps * (1 + rng.normal(0, 0.03, steps)),
                "network_tx_bytes_rate1m": 760 * rps * (1 + rng.normal(0, 0.03, steps)),
                "http_requests_rate1m": rps,
                "http_errors_ratio_rate1m": 0.0,
                "http_latency_p95_seconds_1m": 0.00475,
                "restarts_increase5m": 0.0,
                "policy_drops_rate1m": 0.0,
            },
            index=pd.date_range(
                SYNTHETIC_START, periods=steps, freq="30s", name="timestamp"
            ),
        )

        return frame[FEATURE_COLUMNS]

    @staticmethod
    def spike(frame: pd.DataFrame, first: int, steps: int = 6) -> pd.DataFrame:
        """Kopia ze skokiem w krokach [first, first + steps): żądania, CPU i sieć ×5,
        pamięć +0,05 limitu, p95 ×3."""

        spiked = frame.copy()
        rows = spiked.index[first : first + steps]
        for column in (
            "http_requests_rate1m",
            "cpu_usage_ratio_of_limit",
            "network_rx_bytes_rate1m",
            "network_tx_bytes_rate1m",
        ):
            spiked.loc[rows, column] *= 5

        spiked.loc[rows, "memory_working_set_ratio_of_limit"] += 0.05
        spiked.loc[rows, "http_latency_p95_seconds_1m"] *= 3

        return spiked

    @staticmethod
    def features(frontend: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
        """Ramka w formacie aiops.export: MultiIndex (service, timestamp)."""
        return pd.concat({"frontend": frontend, "orders": orders}, names=["service"])

    @classmethod
    def run(cls, steps: int, seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Ruch bazowy frontend i orders z RPS_MEAN, osobne ziarna."""
        return (
            cls.traffic(steps, seed, RPS_MEAN["frontend"]),
            cls.traffic(steps, seed + 1, RPS_MEAN["orders"]),
        )


@pytest.fixture
def synthetic() -> Synthetic:
    return Synthetic()
