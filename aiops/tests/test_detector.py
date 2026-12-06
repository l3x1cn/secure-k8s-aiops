import io
import json
import logging
import math
from collections.abc import Callable, Iterator, Sequence
from contextlib import ExitStack
from typing import Protocol

import httpx
import pandas as pd
import pytest
from observability import setup_logging

from aiops.detector import (
    MIN_WINDOW,
    SCORING_HISTORY,
    SERVICE_NAME,
    DetectorService,
    Metrics,
    check_window,
    main,
    serve,
)
from aiops.features import FEATURES, SERVICES, feature_query
from aiops.loki import LokiClient
from aiops.model import DETECTORS, make_detector, parse_window
from aiops.prometheus import PrometheusClient

STARTED = pd.Timestamp("2026-12-01T00:00:00Z")
STEP = pd.Timedelta(seconds=30)
WINDOW = pd.Timedelta(minutes=30)
STEPS = 240
CPU = "cpu_usage_ratio_of_limit"
ANOMALY = "aiops_anomaly"
SCORE = "aiops_anomaly_score"
THRESHOLD = "aiops_anomaly_threshold"
READY = "aiops_model_ready"
ERRORS = "aiops_scoring_errors_total"
EVALUATED = "aiops_last_evaluation_timestamp_seconds"
Event = tuple[pd.Timestamp, dict[str, object] | str]


def at(step: int) -> pd.Timestamp:
    return STARTED + step * STEP


def sample(metrics: Metrics, name: str, service: str | None = None) -> float:
    value = metrics.registry.get_sample_value(
        name, {"service": service} if service else {}
    )
    assert value is not None, (name, service)
    return value


class LivePrometheus:
    def __init__(self, frame: pd.DataFrame) -> None:
        self.frame = frame
        self.windows: list[tuple[pd.Timestamp, pd.Timestamp]] = []
        self.status = 200
        self.error: type[httpx.RequestError] | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        params = request.url.params
        start, end = (
            pd.Timestamp(float(params[key]), unit="s", tz="UTC")
            for key in ("start", "end")
        )
        self.windows.append((start, end))
        if self.error is not None:
            raise self.error("timed out", request=request)
        if self.status != 200:
            return httpx.Response(self.status, text="unavailable")

        column = next(
            name
            for rule, name in FEATURES.items()
            if feature_query(rule) == params["query"]
        )
        result = []
        for service in SERVICES:
            points = self.frame.loc[service, column].loc[start:end].dropna()
            result.append(
                {
                    "metric": {"namespace": "shop", "service": service},
                    "values": [
                        [ts.timestamp(), str(value)] for ts, value in points.items()
                    ],
                }
            )

        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {"resultType": "matrix", "result": result},
            },
        )


class FakeLoki:
    def __init__(self, metrics: Metrics, events: Sequence[Event]) -> None:
        self.metrics = metrics
        self.events = events
        self.requests: list[httpx.QueryParams] = []
        self.snapshots: list[tuple[float, float, float]] = []
        self.status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request.url.params)
        self.snapshots.append(
            (
                sample(self.metrics, ANOMALY, "frontend"),
                sample(self.metrics, ANOMALY, "orders"),
                sample(self.metrics, EVALUATED),
            )
        )
        if self.status != 200:
            return httpx.Response(self.status, text="loki down")

        result = [
            {
                "stream": {"job": "loki.source.kubernetes_events", "namespace": "shop"},
                "values": [
                    [
                        str(ts.value),
                        event if isinstance(event, str) else json.dumps(event),
                    ]
                ],
            }
            for ts, event in self.events
        ]
        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {"resultType": "streams", "result": result},
            },
        )


class ServiceFactory(Protocol):
    def __call__(
        self,
        frame: pd.DataFrame,
        events: Sequence[Event] = (),
        detector: str = "zscore",
        window: pd.Timedelta = WINDOW,
    ) -> tuple[DetectorService, Metrics, LivePrometheus, FakeLoki]: ...


@pytest.fixture
def make_service() -> Iterator[ServiceFactory]:
    with ExitStack() as stack:

        def create(
            frame: pd.DataFrame,
            events: Sequence[Event] = (),
            detector: str = "zscore",
            window: pd.Timedelta = WINDOW,
        ) -> tuple[DetectorService, Metrics, LivePrometheus, FakeLoki]:
            metrics = Metrics()
            prometheus, loki = LivePrometheus(frame), FakeLoki(metrics, events)
            prom_client = stack.enter_context(
                PrometheusClient(
                    "http://prometheus", transport=httpx.MockTransport(prometheus)
                )
            )
            loki_client = stack.enter_context(
                LokiClient("http://loki", transport=httpx.MockTransport(loki))
            )
            service = DetectorService(
                prom_client,
                loki_client,
                metrics,
                detector=detector,
                window=window,
                started=STARTED,
            )
            return service, metrics, prometheus, loki

        yield create


class SyntheticTraffic(Protocol):
    def run(self, steps: int) -> tuple[pd.DataFrame, pd.DataFrame]: ...

    def features(
        self, frontend: pd.DataFrame, orders: pd.DataFrame
    ) -> pd.DataFrame: ...


@pytest.fixture
def traffic(synthetic: SyntheticTraffic) -> pd.DataFrame:
    return synthetic.features(*synthetic.run(STEPS))


@pytest.fixture
def saturation(traffic: pd.DataFrame) -> pd.DataFrame:
    traffic.loc[pd.IndexSlice["orders", at(130) : at(137)], CPU] = 0.9
    traffic.loc[pd.IndexSlice["orders", at(210) : at(217)], CPU] = 0.9
    return traffic


@pytest.fixture
def logs() -> Iterator[Callable[[], list[dict]]]:
    loggers = [
        logging.getLogger(name)
        for name in (None, "httpx", "uvicorn", "uvicorn.error", "uvicorn.access")
    ]
    saved = [(logger.handlers[:], logger.level, logger.propagate) for logger in loggers]
    stream = io.StringIO()
    setup_logging(SERVICE_NAME, stream=stream)

    try:
        yield lambda: [json.loads(line) for line in stream.getvalue().splitlines()]
    finally:
        for logger, (handlers, level, propagate) in zip(loggers, saved, strict=True):
            logger.handlers[:] = handlers
            logger.setLevel(level)
            logger.propagate = propagate


def analyses(logs: Callable[[], list[dict]], target: str = "orders") -> list[dict]:
    return [entry for entry in logs() if entry.get("target") == target]


@pytest.mark.parametrize(
    ("name", "window", "error"),
    [
        ("isolation-forest", "5m", None),
        ("zscore", "10m", None),
        (
            "isolation-forest",
            "270s",
            "270s is shorter than 300s needed by isolation-forest",
        ),
        ("zscore", "570s", "570s is shorter than 600s needed by zscore"),
        ("zscore", "615s", "615s is not a multiple of 30s"),
    ],
)
def test_window_must_cover_detector_minimum(
    name: str, window: str, error: str | None
) -> None:
    if error is None:
        check_window(name, parse_window(window))
    else:
        with pytest.raises(ValueError, match=error):
            check_window(name, parse_window(window))


def test_nothing_is_fetched_before_warmup_ends(
    make_service: ServiceFactory, traffic: pd.DataFrame
) -> None:
    service, metrics, prometheus, loki = make_service(traffic)
    service.step(at(59))

    assert prometheus.windows == loki.requests == []
    for target in SERVICES:
        assert sample(metrics, READY, target) == sample(metrics, ANOMALY, target) == 0
        assert math.isnan(sample(metrics, SCORE, target))
        assert math.isnan(sample(metrics, THRESHOLD, target))
    assert sample(metrics, ERRORS) == sample(metrics, EVALUATED) == 0


@pytest.mark.parametrize("name", DETECTORS)
def test_each_service_trains_on_minimum_window_after_start(
    name: str,
    make_service: ServiceFactory,
    traffic: pd.DataFrame,
    logs: Callable[[], list[dict]],
) -> None:
    window = MIN_WINDOW[name]
    steps = window // STEP
    service, metrics, prometheus, _ = make_service(
        traffic, detector=name, window=window
    )
    service.step(at(steps - 1))
    assert prometheus.windows == []

    service.step(at(steps))
    end = at(steps)
    assert prometheus.windows == [
        (end - max(window, SCORING_HISTORY[name]), end)
    ] * len(FEATURES)
    for target in SERVICES:
        expected = make_detector(name).fit(traffic.loc[target].iloc[:steps]).threshold
        assert sample(metrics, READY, target) == 1
        assert sample(metrics, THRESHOLD, target) == pytest.approx(expected)
        assert math.isfinite(sample(metrics, SCORE, target))
    assert sample(metrics, EVALUATED) == end.timestamp()
    assert {
        entry["msg"].split(",", 1)[0] for entry in logs() if entry["level"] == "INFO"
    } == {"model ready: frontend", "model ready: orders"}

    prometheus.windows.clear()
    service.step(at(steps + 1))
    end = at(steps + 1)
    assert prometheus.windows == [(end - SCORING_HISTORY[name], end)] * len(FEATURES)


def test_failed_fetch_retries_training_on_next_step(
    make_service: ServiceFactory, traffic: pd.DataFrame, logs: Callable[[], list[dict]]
) -> None:
    service, metrics, prometheus, _ = make_service(traffic, detector="isolation-forest")
    prometheus.status = 503
    service.step(at(60))

    assert all(sample(metrics, READY, target) == 0 for target in SERVICES)
    assert sample(metrics, ERRORS) == 1
    assert sample(metrics, EVALUATED) == 0
    assert any(
        entry["level"] == "ERROR"
        and entry["msg"].startswith("prometheus query failed: prometheus responded 503")
        for entry in logs()
    )

    prometheus.status = 200
    service.step(at(61))
    assert all(sample(metrics, READY, target) == 1 for target in SERVICES)
    expected = make_detector("isolation-forest").fit(traffic.loc["orders"].iloc[1:61])
    assert sample(metrics, THRESHOLD, "orders") == pytest.approx(expected.threshold)


def test_service_without_enough_warmup_rows_waits(
    make_service: ServiceFactory, traffic: pd.DataFrame, logs: Callable[[], list[dict]]
) -> None:
    traffic.loc[pd.IndexSlice["orders", : at(59)], CPU] = math.nan
    service, metrics, _, _ = make_service(traffic, detector="isolation-forest")
    service.step(at(60))

    assert sample(metrics, READY, "frontend") == 1
    assert sample(metrics, READY, "orders") == 0
    assert sample(metrics, ERRORS) == 1
    assert any(
        entry["level"] == "WARNING"
        and entry["msg"].startswith(
            "training orders failed, retrying in 30 s: 0 complete rows"
        )
        for entry in logs()
    )


@pytest.mark.parametrize("name", DETECTORS)
def test_infinite_values_count_as_missing(
    name: str, make_service: ServiceFactory, traffic: pd.DataFrame
) -> None:
    traffic.loc[pd.IndexSlice["orders", at(10) : at(14)], CPU] = math.inf
    traffic.loc[("orders", at(100)), CPU] = -math.inf
    service, metrics, _, _ = make_service(traffic, detector=name)
    service.step(at(60))

    assert sample(metrics, READY, "orders") == 1
    threshold = sample(metrics, THRESHOLD, "orders")
    assert math.isfinite(threshold)
    rows = traffic.loc["orders"].iloc[:60].replace(math.inf, math.nan)
    assert threshold == pytest.approx(make_detector(name).fit(rows).threshold)

    service.step(at(100))
    assert math.isnan(sample(metrics, SCORE, "orders"))
    assert sample(metrics, ANOMALY, "orders") == sample(metrics, ERRORS) == 0

    service.step(at(101))
    assert math.isfinite(sample(metrics, SCORE, "orders"))


def test_cpu_saturation_raises_anomaly_and_logs_analysis_once(
    make_service: ServiceFactory,
    saturation: pd.DataFrame,
    logs: Callable[[], list[dict]],
) -> None:
    pod = {"kind": "Pod", "name": "orders-1"}
    backoff = {**pod, "reason": "BackOff", "count": 1, "msg": "Back-off"}
    unhealthy = {
        **pod,
        "reason": "Unhealthy",
        "count": 3,
        "msg": "Readiness probe failed",
    }
    service, metrics, _, loki = make_service(
        saturation,
        [
            (at(125), {**backoff, "type": "Warning"}),
            (at(129), {**unhealthy, "type": "Warning"}),
        ],
    )
    service.step(at(60))
    service.step(at(130))

    assert sample(metrics, ANOMALY, "orders") == 1
    assert sample(metrics, ANOMALY, "frontend") == 0
    score, threshold = (sample(metrics, name, "orders") for name in (SCORE, THRESHOLD))
    assert score > threshold
    [entry] = analyses(logs)
    assert entry["level"] == "WARNING"
    assert entry["msg"] == "anomaly detected: orders"
    assert entry["detector"] == "zscore"
    assert entry["score"] == pytest.approx(score)
    assert entry["threshold"] == pytest.approx(threshold)
    top = entry["top_features"]
    assert len(top) == 3
    assert all(item.keys() == {"feature", "value", "z"} for item in top)
    assert top[0]["feature"] == CPU
    assert top[0]["value"] == pytest.approx(0.9)
    assert top[0]["z"] > 0
    assert entry["events"] == [
        {"ts": at(129).isoformat(), **unhealthy},
        {"ts": at(125).isoformat(), **backoff},
    ]
    [query] = loki.requests
    assert dict(query) == {
        "query": '{job="loki.source.kubernetes_events", namespace="shop"} | json | type="Warning" | name=~"orders-.*"',
        "limit": "5",
        "direction": "backward",
        "start": str((at(130) - pd.Timedelta(minutes=10)).value),
        "end": str(at(130).value),
    }
    assert loki.snapshots == [(0, 1, at(130).timestamp())]

    service.step(at(131))
    assert sample(metrics, ANOMALY, "orders") == 1
    assert analyses(logs) == [entry]
    service.step(at(140))
    assert sample(metrics, ANOMALY, "orders") == 0
    service.step(at(210))
    assert sample(metrics, ANOMALY, "orders") == 1
    assert len(analyses(logs)) == 2


def test_evaluates_both_services_before_first_loki_query(
    make_service: ServiceFactory, saturation: pd.DataFrame
) -> None:
    saturation.loc[("frontend", at(130)), CPU] = 0.9
    service, _, _, loki = make_service(saturation)
    service.step(at(60))
    service.step(at(130))

    assert loki.snapshots == [(1, 1, at(130).timestamp())] * 2


@pytest.mark.parametrize(
    ("line", "message_limit"),
    [
        pytest.param("not json", None, id="invalid-json"),
        pytest.param("[" * 4_000 + "0" + "]" * 4_000, None, id="deep-under-limit"),
        pytest.param("[" * 10_000 + "0" + "]" * 10_000, 16_384, id="deep-over-limit"),
        pytest.param('{"kind":"Pod"}' + " " * 16_384, 16_384, id="oversized-object"),
    ],
)
def test_malformed_event_line_keeps_analysis(
    make_service: ServiceFactory,
    saturation: pd.DataFrame,
    logs: Callable[[], list[dict]],
    line: str,
    message_limit: int | None,
) -> None:
    service, _, _, _ = make_service(saturation, [(at(129), line)])
    service.step(at(60))
    service.step(at(130))

    [entry] = analyses(logs)
    assert entry["events"] == [
        {
            "ts": at(129).isoformat(),
            "kind": None,
            "name": None,
            "reason": None,
            "count": None,
            "msg": line[:message_limit],
        }
    ]


def test_event_fields_keep_only_json_scalars(
    make_service: ServiceFactory,
    saturation: pd.DataFrame,
    logs: Callable[[], list[dict]],
) -> None:
    line = '{"kind":"Pod","name":["orders-1"],"reason":{},"count":1e999,"msg":"probe failed"}'
    service, _, _, _ = make_service(saturation, [(at(129), line)])
    service.step(at(60))
    service.step(at(130))

    [entry] = analyses(logs)
    assert entry["events"] == [
        {
            "ts": at(129).isoformat(),
            "kind": "Pod",
            "name": None,
            "reason": None,
            "count": None,
            "msg": "probe failed",
        }
    ]


def test_step_without_last_point_has_no_score(
    make_service: ServiceFactory, traffic: pd.DataFrame
) -> None:
    traffic.loc[("orders", at(100)), CPU] = math.nan
    service, metrics, _, _ = make_service(traffic)
    service.step(at(60))
    service.step(at(100))

    assert math.isnan(sample(metrics, SCORE, "orders"))
    assert sample(metrics, ANOMALY, "orders") == sample(metrics, ERRORS) == 0
    assert math.isfinite(sample(metrics, SCORE, "frontend"))


def test_stalled_fetch_after_anomaly_clears_flag(
    make_service: ServiceFactory,
    saturation: pd.DataFrame,
    logs: Callable[[], list[dict]],
) -> None:
    service, metrics, prometheus, _ = make_service(saturation)
    service.step(at(60))
    service.step(at(130))
    assert sample(metrics, ANOMALY, "orders") == 1

    prometheus.error = httpx.ReadTimeout
    service.step(at(131))
    assert sample(metrics, ERRORS) == 1
    assert sample(metrics, EVALUATED) == at(130).timestamp()
    for target in SERVICES:
        assert math.isnan(sample(metrics, SCORE, target))
        assert sample(metrics, ANOMALY, target) == 0
        assert sample(metrics, READY, target) == 1
    assert any(
        entry["level"] == "ERROR"
        and entry["msg"].startswith("prometheus query failed: prometheus unreachable")
        for entry in logs()
    )


def test_loki_error_keeps_analysis_without_events(
    make_service: ServiceFactory,
    saturation: pd.DataFrame,
    logs: Callable[[], list[dict]],
) -> None:
    service, metrics, _, loki = make_service(saturation)
    loki.status = 500
    service.step(at(60))
    service.step(at(130))
    service.step(at(131))

    [entry] = analyses(logs)
    assert entry["events"] is None
    assert loki.snapshots == [(0, 1, at(130).timestamp())]
    assert any(
        entry["level"] == "ERROR"
        and entry["msg"].startswith("loki query failed: loki responded 500")
        for entry in logs()
    )
    assert sample(metrics, ERRORS) == 1


def test_http_server_serves_metrics_and_healthz() -> None:
    server = serve(Metrics().registry, port=0)
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{server.server_port}", trust_env=False
        ) as client:
            health = client.get("/healthz")
            assert health.status_code == 200
            assert health.json() == {"status": "ok"}
            response = client.get("/metrics")
            assert response.status_code == 200
            assert 'aiops_model_ready{service="orders"} 0.0' in response.text
            assert "aiops_scoring_errors_total 0.0" in response.text
            assert "aiops_last_evaluation_timestamp_seconds 0.0" in response.text
            assert client.get("/nope").status_code == 404
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.usefixtures("logs")
@pytest.mark.parametrize(
    ("environ", "message"),
    [
        ({"TRAIN_WINDOW": "0m"}, "TRAIN_WINDOW: expected <N>s or <N>m"),
        ({"DETECTOR": "lstm"}, "DETECTOR: expected one of isolation-forest, zscore"),
        (
            {"TRAIN_WINDOW": "9m"},
            "TRAIN_WINDOW: 540s is shorter than 600s needed by zscore",
        ),
    ],
)
def test_invalid_configuration_exits_with_code_2(
    environ: dict[str, str], message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(environ=environ) == 2
    entry = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert entry["level"] == "ERROR"
    assert entry["msg"].startswith(message)
