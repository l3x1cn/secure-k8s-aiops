# Potok obserwowalności (T27) na działającym klastrze: wszystkie cele Prometheusa mają stan up, każda usługa
# projektu ma logi w Lokim, zdarzenia Kubernetes z namespace'ów aplikacji trafiają do Lokiego, a Alertmanager
# wysyła e-maile do Mailpit (docs/architektura.md, „Kontrakt metryk i logów” i „Alerty”). Dashboardy (/api/search)
# sprawdza test_dashboards.py, a przepływ alertu do skrzynki tests/e2e/test_alert_flow.py.
# Zapytania idą przez proxy API serwera (kubectl get --raw), bez port-forwardu.
# Uruchomienie: uv run --locked pytest tests/observability/test_pipeline.py
# (kubectl z mise.toml w PATH). Kontekst: zmienna KUBE_CONTEXT, domyślnie
# kind-secure-k8s-aiops, jak w Makefile.
import json
import os
import shutil
import subprocess
import time
import urllib.parse

import pytest
import yaml

pytestmark = pytest.mark.observability

KUBE_CONTEXT = os.environ.get("KUBE_CONTEXT", "kind-secure-k8s-aiops")
PROMETHEUS_PROXY = (
    "/api/v1/namespaces/monitoring/services/prometheus-operated:9090/proxy"
)
ALERTMANAGER_PROXY = (
    "/api/v1/namespaces/monitoring/services/alertmanager-operated:9093/proxy"
)
LOKI_PROXY = "/api/v1/namespaces/monitoring/services/loki:3100/proxy"
# Usługi projektu z własnym kodem (namespace, kontener). frontend i orders logują każde żądanie (ruch z Locusta),
# detektor co najmniej start i gotowość modelu, więc okno LOGS_LOOKBACK obejmuje świeży klaster po rozgrzewce.
SERVICES = [
    ("shop", "frontend"),
    ("shop", "orders"),
    ("aiops", "anomaly-detector"),
]
# Alloy zbiera zdarzenia z tych namespace'ów (deploy/observability/values/alloy.yaml).
EVENT_NAMESPACES = ["shop", "loadgen", "aiops", "intruder"]
LOGS_LOOKBACK_SECONDS = 24 * 3600
# Po make up albo zmianie ServiceMonitorów Prometheus potrzebuje chwili na przeładowanie i pierwszy scrape.
TARGETS_WAIT_SECONDS = 180
MAILPIT_SMARTHOST = "mailpit.monitoring.svc:1025"


def kubectl(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["kubectl", "--context", KUBE_CONTEXT, *args],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if check and result.returncode != 0:
        command = " ".join(args)
        pytest.fail(f"kubectl {command}: kod {result.returncode}, {result.stderr}")
    return result


def get_json(path: str) -> dict | list:
    return json.loads(kubectl("get", "--raw", path).stdout)


def loki_entries(query: str) -> list[str]:
    """Najnowsza linia (limit 1) z okna LOGS_LOOKBACK_SECONDS; pusta lista, gdy brak wpisów."""
    end_ns = time.time_ns()
    params = urllib.parse.urlencode(
        {
            "query": query,
            "start": end_ns - LOGS_LOOKBACK_SECONDS * 1_000_000_000,
            "end": end_ns,
            "limit": 1,
            "direction": "backward",
        }
    )
    body = get_json(f"{LOKI_PROXY}/loki/api/v1/query_range?{params}")
    assert body["status"] == "success", body
    return [line for stream in body["data"]["result"] for _, line in stream["values"]]


@pytest.fixture(scope="module", autouse=True)
def cluster() -> None:
    if shutil.which("kubectl") is None:
        pytest.fail("Brak kubectl w PATH: aktywuj mise albo użyj `mise exec --`.")
    result = kubectl("get", "--raw", "/readyz", check=False)
    if result.returncode != 0:
        pytest.fail(f"Klaster {KUBE_CONTEXT} niedostępny (make up): {result.stderr}")
    for selector in (
        "app.kubernetes.io/name=prometheus",
        "app.kubernetes.io/name=alertmanager",
        "app.kubernetes.io/name=loki",
    ):
        kubectl(
            "wait",
            "-n",
            "monitoring",
            "--for=condition=Ready",
            "pod",
            "-l",
            selector,
            "--timeout=60s",
        )


def test_all_prometheus_targets_are_up():
    deadline = time.monotonic() + TARGETS_WAIT_SECONDS
    down: list[str] = []
    while True:
        body = get_json(f"{PROMETHEUS_PROXY}/api/v1/targets?state=active")
        targets = body["data"]["activeTargets"]
        assert targets, "Prometheus nie ma aktywnych celów"
        down = [
            f"{target['labels'].get('job')} {target['scrapeUrl']}: "
            f"{target['health']} {target['lastError']}"
            for target in targets
            if target["health"] != "up"
        ]
        if not down or time.monotonic() > deadline:
            break
        time.sleep(10)
    assert not down, f"cele bez stanu up po {TARGETS_WAIT_SECONDS} s: {down}"


@pytest.mark.parametrize(
    ("namespace", "container"), SERVICES, ids=[c for _, c in SERVICES]
)
def test_service_logs_reach_loki(namespace: str, container: str):
    selector = f'{{namespace="{namespace}", container="{container}"}}'
    lines = loki_entries(selector)
    assert lines, f"{selector}: brak logów w ostatnich {LOGS_LOOKBACK_SECONDS} s"
    # Kontrakt logów: jedna linia JSON z polami level i service (libs/observability).
    entry = json.loads(lines[0])
    assert {"level", "service"} <= entry.keys(), entry


@pytest.mark.parametrize("namespace", EVENT_NAMESPACES)
def test_kubernetes_events_reach_loki(namespace: str):
    selector = f'{{job="loki.source.kubernetes_events", namespace="{namespace}"}}'
    lines = loki_entries(selector)
    assert lines, f"{selector}: brak zdarzeń w ostatnich {LOGS_LOOKBACK_SECONDS} s"
    event = json.loads(lines[0])
    assert {"kind", "name", "reason", "type"} <= event.keys(), event


def test_alertmanager_sends_to_mailpit():
    status = get_json(f"{ALERTMANAGER_PROXY}/api/v2/status")
    config = yaml.safe_load(status["config"]["original"])
    receivers = {receiver["name"]: receiver for receiver in config["receivers"]}
    assert config["route"]["receiver"] == "mailpit", config["route"]
    assert set(config["route"]["group_by"]) == {"alertname", "service"}, config["route"]
    emails = receivers["mailpit"].get("email_configs", [])
    assert [
        (email["to"], email["smarthost"], email.get("require_tls")) for email in emails
    ] == [("zespol@platforma.local", MAILPIT_SMARTHOST, False)], emails
    # Mailpit przyjmuje pocztę: API odpowiada (lista wiadomości może być pusta).
    messages = get_json(
        "/api/v1/namespaces/monitoring/services/mailpit:http/proxy/api/v1/messages?limit=1"
    )
    assert "messages" in messages, messages
