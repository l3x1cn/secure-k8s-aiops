"""Klient HTTP API Prometheusa: zapytania zakresowe (`GET /api/v1/query_range`) i surowe
próbki z selektora zakresu (`GET /api/v1/query`, T30).

Z hosta: http://localhost:9090 (`make prometheus`); w klastrze (T24):
http://prometheus-operated.monitoring.svc:9090.
"""

from dataclasses import dataclass
from datetime import datetime
from math import ceil, isfinite
from typing import Self

import httpx
import pandas as pd

REQUEST_TIMEOUT_SECONDS = 30.0


class PrometheusError(Exception):
    """Prometheus nieosiągalny, zwrócił błąd albo niepoprawną odpowiedź."""


@dataclass(frozen=True)
class RangeSeries:
    """Seria wyniku zapytania: etykiety i próbki.

    `values`: float64 z indeksem czasu UTC; wartość "NaN" z API (np. 0/0) to NaN.
    """

    labels: dict[str, str]
    values: pd.Series


class PrometheusClient:
    def __init__(
        self,
        url: str,
        transport: httpx.BaseTransport | None = None,
        timeout: float = REQUEST_TIMEOUT_SECONDS,
    ) -> None:
        """`transport` podmienia połączenia HTTP w testach."""

        self._client = httpx.Client(base_url=url, timeout=timeout, transport=transport)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def query_range(
        self, query: str, start: datetime, end: datetime, step_seconds: int
    ) -> list[RangeSeries]:
        params: dict[str, str | float] = {
            "query": query,
            "start": start.timestamp(),
            "end": end.timestamp(),
            "step": step_seconds,
        }
        return self._matrix("/api/v1/query_range", params)

    def query_samples(
        self, selector: str, start: datetime, end: datetime
    ) -> list[RangeSeries]:
        """Surowe próbki serii pasujących do `selector` z przedziału (end − N s, end].

        N to sekundy od `start` do `end` zaokrąglone w górę; zapytanie to selektor
        zakresu `selector[Ns]` w chwili `end`, więc próbki mają czasy z Prometheusa.
        """
        seconds = ceil((end - start).total_seconds())
        if seconds < 1:
            raise ValueError("end must be later than start")
        params: dict[str, str | float] = {
            "query": f"{selector}[{seconds}s]",
            "time": end.timestamp(),
        }
        return self._matrix("/api/v1/query", params)

    def _matrix(self, path: str, params: dict[str, str | float]) -> list[RangeSeries]:
        """Wynik typu matrix: lista serii z etykietami i próbkami."""
        try:
            response = self._client.get(path, params=params)
        except httpx.HTTPError as exc:
            raise PrometheusError(f"prometheus unreachable: {exc!r}") from exc
        try:
            body = response.json()
        except ValueError:
            body = {}
        if not isinstance(body, dict):
            body = {}
        if response.is_error or body.get("status") != "success":
            detail = (
                f"{body.get('errorType', 'error')}: {body['error']}"
                if "error" in body
                else response.text
            )
            raise PrometheusError(
                f"prometheus responded {response.status_code}: {detail}"
            )

        try:
            data = body["data"]
            if not isinstance(data, dict):
                raise TypeError("data is not an object")
            result = data["result"]
            if not isinstance(result, list):
                raise TypeError("result is not a list")
            return [_range_series(item) for item in result]
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise PrometheusError(
                f"prometheus returned an invalid response ({response.status_code}): {exc!r}"
            ) from exc


def _range_series(item: object) -> RangeSeries:
    if not isinstance(item, dict):
        raise TypeError("series is not an object")
    labels = item["metric"]
    if not isinstance(labels, dict) or not all(
        isinstance(key, str) and isinstance(value, str) for key, value in labels.items()
    ):
        raise TypeError(f"metric is not a label map: {labels!r}")
    pairs = item["values"]
    if not isinstance(pairs, list):
        raise TypeError("values is not a list")

    timestamps: list[int | float] = []
    samples: list[float] = []
    for pair in pairs:
        if not isinstance(pair, list) or len(pair) != 2:
            raise TypeError("sample is not a timestamp/value pair")
        timestamp, value = pair
        if (
            not isinstance(timestamp, (int, float))
            or isinstance(timestamp, bool)
            or (isinstance(timestamp, float) and not isfinite(timestamp))
        ):
            raise ValueError(f"invalid sample timestamp: {timestamp!r}")
        if not isinstance(value, str):
            raise TypeError(f"sample value is not a string: {value!r}")
        timestamps.append(timestamp)
        samples.append(float(value))

    index = pd.to_datetime(timestamps, unit="s", utc=True)
    if index.hasnans:
        raise ValueError("invalid sample timestamp")
    if not index.is_unique:
        raise ValueError("duplicate sample timestamps")

    return RangeSeries(
        labels=labels, values=pd.Series(samples, index=index, dtype="float64")
    )
