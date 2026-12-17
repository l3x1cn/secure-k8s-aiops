from datetime import UTC, datetime

import httpx
import pytest

from aiops.prometheus import PrometheusClient, PrometheusError

URL = "http://prometheus:9090"
START = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
END = datetime(2026, 12, 1, 11, 0, 0, 500000, tzinfo=UTC)


def unexpected(request: httpx.Request) -> httpx.Response:
    pytest.fail(f"unexpected request {request.url}")


def test_query_samples_reads_range_selector_at_end() -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        values = [[END.timestamp() - 30, "1"], [END.timestamp(), "1"]]
        result = [{"metric": {"alertname": "HighCPU"}, "values": values}]
        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {"resultType": "matrix", "result": result},
            },
        )

    with PrometheusClient(URL, transport=httpx.MockTransport(answer)) as client:
        [series] = client.query_samples('ALERTS{detector="rules"}', START, END)

    [request] = requests
    assert request.url.path == "/api/v1/query"
    # 3600,5 s od START do END: zakres zaokrąglony w górę obejmuje START.
    assert request.url.params["query"] == 'ALERTS{detector="rules"}[3601s]'
    assert float(request.url.params["time"]) == END.timestamp()
    assert series.labels == {"alertname": "HighCPU"}
    assert series.values.tolist() == [1.0, 1.0]


def test_query_samples_needs_end_after_start() -> None:
    with PrometheusClient(URL, transport=httpx.MockTransport(unexpected)) as client:
        with pytest.raises(ValueError, match="end must be later than start"):
            client.query_samples("ALERTS", START, START)


def test_query_samples_reports_prometheus_error() -> None:
    def reject(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"status": "error", "errorType": "bad_data", "error": "parse error"},
        )

    with PrometheusClient(URL, transport=httpx.MockTransport(reject)) as client:
        with pytest.raises(PrometheusError, match="400: bad_data: parse error"):
            client.query_samples("ALERTS{", START, END)
