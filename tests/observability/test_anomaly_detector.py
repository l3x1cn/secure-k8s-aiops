# Detektor anomalii (T24) na działającym klastrze: cel Prometheusa, etykieta service
# metryk aiops_* (honorLabels w ServiceMonitorze), gotowość modelu po rozgrzewce
# (docs/architektura.md, „Detektor (T24)”) i zapytanie o zdarzenia Warning w Lokim.
# Rozgrzewka trwa TRAIN_WINDOW od startu kontenera; przy młodszym kontenerze test
# gotowości jest pomijany, jak w test_traffic.py przy młodszym Locuście.
# Zapytania idą przez proxy API serwera (kubectl get --raw), bez port-forwardu.
# Uruchomienie: uv run --locked pytest tests/observability/test_anomaly_detector.py
# (kubectl z mise.toml w PATH). Kontekst: zmienna KUBE_CONTEXT, domyślnie
# kind-secure-k8s-aiops, jak w Makefile.
import json
import math
import os
import shutil
import subprocess
import time
import urllib.parse
from datetime import UTC, datetime

import pytest

from aiops.detector import _event, events_query
from aiops.loki import _log_entries
from aiops.model import DEFAULT_TRAIN_WINDOW, TRAIN_WINDOW_ENV, parse_window

pytestmark = pytest.mark.observability

KUBE_CONTEXT = os.environ.get("KUBE_CONTEXT", "kind-secure-k8s-aiops")
PROMETHEUS_PROXY = (
    "/api/v1/namespaces/monitoring/services/prometheus-operated:9090/proxy"
)
LOKI_PROXY = "/api/v1/namespaces/monitoring/services/loki:3100/proxy"
DETECTOR_UP = 'up{namespace="aiops", job="anomaly-detector"}'
SERVICES = {"frontend", "orders"}
LABELLED_METRICS = [
    "aiops_anomaly_score",
    "aiops_anomaly_threshold",
    "aiops_anomaly",
    "aiops_model_ready",
]
READY_MARGIN_SECONDS = 120  # Krok pętli 30 s, scrape 15 s i zapas.
SCRAPE_WAIT_SECONDS = 90


def kubectl(
    *args: str, check: bool = True, timeout: float = 60
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["kubectl", "--context", KUBE_CONTEXT, *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if check and result.returncode != 0:
        command = " ".join(args)
        pytest.fail(f"kubectl {command}: kod {result.returncode}, {result.stderr}")

    return result


def query(expr: str, *, timeout: float = 60) -> list[tuple[dict[str, str], float]]:
    """Wynik zapytania natychmiastowego: etykiety i wartość każdej serii."""

    params = urllib.parse.urlencode({"query": expr})
    path = f"{PROMETHEUS_PROXY}/api/v1/query?{params}"
    body = json.loads(kubectl("get", "--raw", path, timeout=timeout).stdout)
    assert body["status"] == "success", body
    samples = body["data"]["result"]
    return [(series["metric"], float(series["value"][1])) for series in samples]


def detector_container() -> tuple[float, float]:
    """Start działającego kontenera (czas unix) i rozgrzewka w sekundach."""

    pods = json.loads(
        kubectl(
            "get",
            "pods",
            "-n",
            "aiops",
            "-l",
            "app.kubernetes.io/name=anomaly-detector",
            "--field-selector=status.phase=Running",
            "-o",
            "json",
        ).stdout
    )["items"]
    active = [pod for pod in pods if not pod["metadata"].get("deletionTimestamp")]
    assert len(active) == 1, (
        f"oczekiwany jeden działający pod anomaly-detector, są {len(active)}"
    )
    (pod,) = active
    status = next(
        item
        for item in pod["status"]["containerStatuses"]
        if item["name"] == "anomaly-detector"
    )
    started = datetime.fromisoformat(status["state"]["running"]["startedAt"])
    container = next(
        item for item in pod["spec"]["containers"] if item["name"] == "anomaly-detector"
    )
    window = next(
        (
            env["value"]
            for env in container.get("env", [])
            if env["name"] == TRAIN_WINDOW_ENV
        ),
        DEFAULT_TRAIN_WINDOW,
    )

    return started.timestamp(), parse_window(window).total_seconds()


@pytest.fixture(scope="module", autouse=True)
def cluster() -> None:
    if shutil.which("kubectl") is None:
        pytest.fail("Brak kubectl w PATH: aktywuj mise albo użyj `mise exec --`.")
    result = kubectl("get", "--raw", "/readyz", check=False)
    if result.returncode != 0:
        pytest.fail(f"Klaster {KUBE_CONTEXT} niedostępny (make up): {result.stderr}")
    kubectl(
        "wait",
        "-n",
        "aiops",
        "--for=condition=Available",
        "deployment/anomaly-detector",
        "--timeout=60s",
        timeout=65,
    )

    deadline = time.monotonic() + SCRAPE_WAIT_SECONDS
    last_sample: list[tuple[dict[str, str], float]] = []
    while (remaining := deadline - time.monotonic()) > 0:
        try:
            last_sample = query(DETECTOR_UP, timeout=remaining)
        except subprocess.TimeoutExpired:
            break
        if any(value == 1 for _, value in last_sample):
            return
        time.sleep(max(0.0, min(5.0, deadline - time.monotonic())))

    pytest.fail(f"{DETECTOR_UP}: oczekiwano 1, ostatni wynik: {last_sample}")


def test_metrics_keep_service_label() -> None:
    for metric in LABELLED_METRICS:
        series = query(metric)
        services = {labels.get("service") for labels, _ in series}
        assert services == SERVICES, (metric, series)
        assert all("exported_service" not in labels for labels, _ in series), (
            metric,
            series,
        )


def test_model_is_ready_after_warmup() -> None:
    started, window_seconds = detector_container()
    ready_at = started + window_seconds + READY_MARGIN_SECONDS
    if time.time() < ready_at:
        pytest.skip(
            f"rozgrzewka detektora trwa do {datetime.fromtimestamp(ready_at, UTC):%H:%M:%S} UTC"
        )

    ready = {
        labels["service"]: value
        for labels, value in query("max by (service) (aiops_model_ready)")
    }
    assert ready == {"frontend": 1.0, "orders": 1.0}

    thresholds = {
        labels["service"]: value
        for labels, value in query("max by (service) (aiops_anomaly_threshold)")
    }
    assert thresholds.keys() == SERVICES, thresholds
    assert all(map(math.isfinite, thresholds.values())), thresholds


def test_events_query_is_accepted_by_loki() -> None:
    end = time.time_ns()
    params = urllib.parse.urlencode(
        {
            "query": events_query("orders"),
            "start": end - 24 * 60 * 60 * 10**9,
            "end": end,
            "limit": 5,
            "direction": "backward",
        }
    )
    path = f"{LOKI_PROXY}/loki/api/v1/query_range?{params}"
    body = json.loads(kubectl("get", "--raw", path).stdout)
    assert body["status"] == "success", body
    assert body["data"]["resultType"] == "streams"

    # Brak zdarzeń Warning jest prawidłowym wynikiem i nie unieważnia próby wykonania LogQL.
    for entry in _log_entries(body["data"]):
        event = _event(entry)
        assert event.keys() == {"ts", "kind", "name", "reason", "count", "msg"}
        name = event["name"]
        assert isinstance(name, str) and name.startswith("orders-"), event
        if event["kind"] is not None:
            assert isinstance(event["kind"], str), event
            assert isinstance(event["reason"], str), event
            assert isinstance(event["count"], int), event
