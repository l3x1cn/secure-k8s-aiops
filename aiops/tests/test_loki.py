from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
import pandas as pd
import pytest
from aiops.loki import LogEntry, LokiClient, LokiError

START = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
END = START + timedelta(minutes=10)
QUERY = '{job="x"}'


def client(handler: Callable[[httpx.Request], httpx.Response]) -> LokiClient:
    return LokiClient("http://loki", transport=httpx.MockTransport(handler))


def success(data: object) -> httpx.Response:
    return httpx.Response(200, json={"status": "success", "data": data})


def test_query_asks_for_newest_entries_in_window() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/loki/api/v1/query_range"
        assert dict(request.url.params) == {
            "query": QUERY,
            "start": str(pd.Timestamp(START).value),
            "end": str(pd.Timestamp(END).value),
            "limit": "5",
            "direction": "backward",
        }
        return success({"resultType": "streams", "result": []})

    with client(respond) as loki:
        assert loki.query_range(QUERY, START, END, 5) == []


@pytest.mark.parametrize("limit", [5, 2])
def test_entries_from_all_streams_are_sorted_newest_first(limit: int) -> None:
    first, second, third = (
        pd.Timestamp(START + timedelta(minutes=minute)) for minute in (1, 2, 3)
    )
    data = {
        "resultType": "streams",
        "result": [
            {
                "stream": {"a": "1"},
                "values": [[str(first.value), "first"], [str(third.value), "third"]],
            },
            {"stream": {"a": "2"}, "values": [[str(second.value), "second"]]},
        ],
    }

    expected = [
        LogEntry(third, {"a": "1"}, "third"),
        LogEntry(second, {"a": "2"}, "second"),
        LogEntry(first, {"a": "1"}, "first"),
    ]

    with client(lambda request: success(data)) as loki:
        assert loki.query_range(QUERY, START, END, limit) == expected[:limit]


def test_error_response_raises_loki_error() -> None:
    with client(
        lambda request: httpx.Response(400, text="parse error at line 1")
    ) as loki:
        with pytest.raises(
            LokiError, match="loki responded 400: parse error at line 1"
        ):
            loki.query_range(QUERY, START, END, 5)


@pytest.mark.parametrize(
    "data",
    [
        pytest.param({}, id="missing-result"),
        pytest.param({"result": {}}, id="non-list-result"),
        pytest.param({"result": [[]]}, id="non-object-stream"),
        pytest.param({"result": [{"stream": [], "values": []}]}, id="bad-labels"),
        pytest.param({"result": [{"stream": {}, "values": {}}]}, id="non-list-values"),
        pytest.param({"result": [{"stream": {}, "values": [["1"]]}]}, id="short-entry"),
        pytest.param(
            {"result": [{"stream": {}, "values": [["x", "line"]]}]}, id="bad-timestamp"
        ),
        pytest.param(
            {"result": [{"stream": {}, "values": [["-9223372036854775808", "line"]]}]},
            id="nat-timestamp",
        ),
        pytest.param({"result": [{"stream": {}, "values": [["1", 5]]}]}, id="bad-line"),
    ],
)
def test_invalid_success_response_raises_loki_error(data: object) -> None:
    with client(lambda request: success(data)) as loki:
        with pytest.raises(
            LokiError, match=r"loki returned an invalid response \(200\)"
        ):
            loki.query_range(QUERY, START, END, 5)


def test_unreachable_loki_raises_loki_error() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with client(refuse) as loki, pytest.raises(LokiError, match="loki unreachable"):
        loki.query_range(QUERY, START, END, 5)


@pytest.mark.parametrize(
    "times", [(START.replace(tzinfo=None), END), (START, END.replace(tzinfo=None))]
)
def test_naive_times_are_rejected(times: tuple[datetime, datetime]) -> None:
    def unexpected(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"unexpected request {request.url}")

    with client(unexpected) as loki, pytest.raises(ValueError, match="timezone-aware"):
        loki.query_range(QUERY, *times, 5)
