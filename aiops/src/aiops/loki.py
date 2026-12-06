"""Klient zapytań zakresowych HTTP API Lokiego (`GET /loki/api/v1/query_range`).

W klastrze (T24): http://loki.monitoring.svc:3100, bez uwierzytelnienia i nagłówka
X-Scope-OrgID (auth_enabled: false, T17). Zapytanie o logi zwraca strumienie; z `| json`
każdy wpis bywa osobnym strumieniem, więc klient sortuje wpisy sam.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Self

import httpx
import pandas as pd

REQUEST_TIMEOUT_SECONDS = 10.0


class LokiError(Exception):
    """Loki nieosiągalny, zwrócił błąd albo niepoprawną odpowiedź."""


@dataclass(frozen=True)
class LogEntry:
    """Wpis wyniku: czas (UTC), etykiety strumienia i treść linii."""

    timestamp: pd.Timestamp
    labels: dict[str, str]
    line: str


class LokiClient:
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
        self, query: str, start: datetime, end: datetime, limit: int
    ) -> list[LogEntry]:
        """Najwyżej `limit` najnowszych wpisów z [start, end], od najnowszego."""

        if start.utcoffset() is None or end.utcoffset() is None:
            raise ValueError("start and end must be timezone-aware")
        params = {
            "query": query,
            "start": pd.Timestamp(start).value,
            "end": pd.Timestamp(end).value,
            "limit": limit,
            "direction": "backward",
        }
        try:
            response = self._client.get("/loki/api/v1/query_range", params=params)
        except httpx.HTTPError as exc:
            raise LokiError(f"loki unreachable: {exc!r}") from exc
        try:
            body = response.json()
        except ValueError:
            body = {}
        if not isinstance(body, dict):
            body = {}
        if response.is_error or body.get("status") != "success":
            raise LokiError(f"loki responded {response.status_code}: {response.text}")

        try:
            entries = _log_entries(body["data"])
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise LokiError(
                f"loki returned an invalid response ({response.status_code}): {exc!r}"
            ) from exc

        entries.sort(key=lambda entry: entry.timestamp, reverse=True)
        del entries[limit:]
        return entries


def _log_entries(data: object) -> list[LogEntry]:
    if not isinstance(data, dict):
        raise TypeError("data is not an object")
    result = data["result"]
    if not isinstance(result, list):
        raise TypeError("result is not a list")

    entries: list[LogEntry] = []
    for stream in result:
        if not isinstance(stream, dict):
            raise TypeError("stream result is not an object")
        labels = stream["stream"]
        if not isinstance(labels, dict) or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in labels.items()
        ):
            raise TypeError(f"stream is not a label map: {labels!r}")
        values = stream["values"]
        if not isinstance(values, list):
            raise TypeError("values is not a list")

        for pair in values:
            if not isinstance(pair, list) or len(pair) != 2:
                raise TypeError("entry is not a timestamp/line pair")
            ns, line = pair
            if not isinstance(ns, str) or not isinstance(line, str):
                raise TypeError("entry timestamp and line must be strings")
            timestamp = pd.Timestamp(int(ns), unit="ns", tz="UTC")
            if pd.isna(timestamp):
                raise ValueError(f"invalid entry timestamp: {ns!r}")
            entries.append(LogEntry(timestamp, labels, line))

    return entries
