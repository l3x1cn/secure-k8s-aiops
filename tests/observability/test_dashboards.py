# Dashboardy Grafany (T22) na działającym klastrze: sidecar Grafany wczytuje ConfigMapy
# z etykietą grafana_dashboard="1" (JSON z deploy/observability/dashboards/), a Grafana
# wykonuje zapytania paneli w źródłach Prometheus i Loki (docs/architektura.md, sekcja
# „Dashboardy”). Grafanę test pyta pod http://localhost:3000 (NodePort 30300) kontem
# z Secretu grafana-admin. Zapytania paneli bierze z dashboardu wczytanego przez Grafanę
# i wykonuje przez POST /api/ds/query, więc błąd PromQL albo LogQL i złe uid źródła
# danych to porażka testu. Dane paneli Platformy daje ruch Locusta (T18), który działa
# od make deploy.
# Uruchomienie: uv run --locked pytest tests/observability/test_dashboards.py
# (kubectl z mise.toml w PATH). Kontekst: zmienna KUBE_CONTEXT, domyślnie
# kind-secure-k8s-aiops, jak w Makefile.
import base64
import dataclasses
import json
import math
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

import pytest

pytestmark = pytest.mark.observability

KUBE_CONTEXT = os.environ.get("KUBE_CONTEXT", "kind-secure-k8s-aiops")
GRAFANA_URL = "http://localhost:3000"
# Nie wysyłaj danych logowania Grafany przez proxy ze zmiennych środowiskowych.
_GRAFANA_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

# Tag, uid i tytuły z kontraktu (docs/architektura.md), nie z plików JSON.
TAG = "secure-k8s-aiops"
DASHBOARDS = {
    "platforma": "Platforma",
    "bezpieczenstwo": "Bezpieczeństwo",
    "aiops": "AIOps",
}
SERVICES = {"frontend", "orders"}
SERVICE_PANELS = {
    "CPU / limit",
    "Pamięć / limit",
    "Restarty kontenerów (5 min)",
    "Żądania/s",
    "Udział odpowiedzi 5xx",
    "p95 czasu odpowiedzi",
}
# UI Grafany podstawia $__range zakresem dashboardu; test pyta o ostatnią godzinę
# i podstawia ten sam zakres, więc wynik nie zależy od obsługi makr przez API.
QUERY_RANGE = "1h"
# Sidecar wczytuje ConfigMapę w kilka sekund, ale po make up Grafana może jeszcze startować.
SEARCH_WAIT_SECONDS = 60
# Reguły http_* mają serie od pierwszego żądania: scrape 15 s, okno 1 min, krok reguł 30 s.
DATA_WAIT_SECONDS = 180

type JsonObject = dict[str, Any]


@dataclasses.dataclass(frozen=True)
class GrafanaAuth:
    # Pytest wyświetla argumenty funkcji w tracebacku przy porażce.
    value: str = dataclasses.field(repr=False)


def kubectl(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["kubectl", "--context", KUBE_CONTEXT, *args],
        capture_output=True,
        text=True,
        timeout=65,  # kubectl wait może czekać do 60 s.
    )

    if check and result.returncode != 0:
        command = " ".join(args)
        pytest.fail(f"kubectl {command}: kod {result.returncode}, {result.stderr}")

    return result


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
        "monitoring",
        "--for=condition=Ready",
        "pod",
        "-l",
        "app.kubernetes.io/name=grafana",
        "--timeout=60s",
    )
    # Źródło ruchu dla paneli RED Platformy.
    kubectl(
        "wait",
        "-n",
        "loadgen",
        "--for=condition=Available",
        "deployment/locust",
        "--timeout=30s",
    )


@pytest.fixture(scope="module")
def auth() -> GrafanaAuth:
    """Nagłówek Authorization (Basic) dla konta z Secretu grafana-admin."""

    data = json.loads(
        kubectl(
            "get", "secret", "grafana-admin", "-n", "monitoring", "-o", "json"
        ).stdout
    )["data"]
    user, password = (
        base64.b64decode(data[key]).decode() for key in ("admin-user", "admin-password")
    )
    token = base64.b64encode(f"{user}:{password}".encode()).decode()

    return GrafanaAuth(f"Basic {token}")


def grafana(
    auth: GrafanaAuth, path: str, body: JsonObject | None = None
) -> tuple[int, JsonObject | list[JsonObject]]:
    """Kod HTTP i odpowiedź JSON API Grafany; z body wysyła POST."""

    request = urllib.request.Request(
        f"{GRAFANA_URL}{path}",
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    request.add_unredirected_header("Authorization", auth.value)

    try:
        with _GRAFANA_OPENER.open(request, timeout=30) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        # /api/ds/query zwraca błąd zapytania w treści odpowiedzi z kodem 400.
        with error:
            return error.code, json.load(error)


def search(auth: GrafanaAuth) -> dict[str, str]:
    """uid → tytuł dashboardów z tagiem projektu."""

    query = urllib.parse.urlencode({"tag": TAG, "type": "dash-db"})
    status, body = grafana(auth, f"/api/search?{query}")
    assert status == 200, body
    assert isinstance(body, list), body

    return {item["uid"]: item["title"] for item in body}


def panel_targets(auth: GrafanaAuth, uid: str) -> list[tuple[str, JsonObject]]:
    """Pary (tytuł panelu, zapytanie ze źródłem danych panelu) z całego dashboardu."""

    status, body = grafana(auth, f"/api/dashboards/uid/{uid}")
    assert status == 200, body
    assert isinstance(body, dict), body
    panels = body["dashboard"]["panels"]
    empty = [panel["title"] for panel in panels if not panel.get("targets")]
    assert panels and not empty, f"{uid}: brak paneli albo panele bez zapytań {empty}"

    return [
        (panel["title"], {"datasource": panel["datasource"], **target})
        for panel in panels
        for target in panel["targets"]
    ]


def run_query(auth: GrafanaAuth, target: JsonObject) -> tuple[int, JsonObject]:
    """Kod HTTP i wynik zapytania panelu z POST /api/ds/query dla QUERY_RANGE."""

    query = {
        **target,
        "expr": target["expr"].replace("$__range", QUERY_RANGE),
        "intervalMs": 15000,
        "maxDataPoints": 240,
    }
    body = {"queries": [query], "from": f"now-{QUERY_RANGE}", "to": "now"}
    status, response = grafana(auth, "/api/ds/query", body)
    assert isinstance(response, dict), (status, response)
    result = response.get("results", {}).get(target["refId"])
    if result is None:
        return status, {"error": f"brak wyniku {target['refId']}: {response}"}

    return status, result


def finite_series(result: JsonObject) -> set[str]:
    """Etykiety service (albo "") serii z co najmniej jedną skończoną wartością."""

    found: set[str] = set()
    for frame in result.get("frames", []):
        fields = frame.get("schema", {}).get("fields", [])
        columns = frame.get("data", {}).get("values", [])
        for field, column in zip(fields, columns):
            if field.get("type") == "number" and any(
                isinstance(value, (int, float)) and math.isfinite(value)
                for value in column
            ):
                found.add((field.get("labels") or {}).get("service", ""))

    return found


def has_data(title: str, result: JsonObject) -> bool:
    """Panele usług wymagają obu etykiet service z reguł service:*."""

    found = finite_series(result)
    if title in SERVICE_PANELS:
        return SERVICES <= found

    return bool(found)


@pytest.fixture(scope="module")
def provisioned(auth: GrafanaAuth) -> dict[str, str]:
    deadline = time.monotonic() + SEARCH_WAIT_SECONDS
    found = search(auth)
    while found.keys() != DASHBOARDS.keys() and time.monotonic() < deadline:
        time.sleep(5)
        found = search(auth)

    return found


def test_three_dashboards_are_provisioned(provisioned: dict[str, str]) -> None:
    assert provisioned == DASHBOARDS


@pytest.mark.usefixtures("provisioned")
@pytest.mark.parametrize("uid", DASHBOARDS)
def test_every_panel_query_runs_without_error(auth: GrafanaAuth, uid: str) -> None:
    errors = []
    for title, target in panel_targets(auth, uid):
        status, result = run_query(auth, target)
        if status != 200 or "error" in result:
            errors.append(f"{title} ({target['refId']}): {status} {result}")

    assert not errors, "\n".join(errors)


@pytest.mark.usefixtures("provisioned")
def test_platform_panels_have_data(auth: GrafanaAuth) -> None:
    pending = panel_targets(auth, "platforma")
    missing = SERVICE_PANELS.difference(title for title, _ in pending)
    assert not missing, f"Brak paneli usług: {sorted(missing)}"

    deadline = time.monotonic() + DATA_WAIT_SECONDS
    while True:
        pending = [
            (title, target)
            for title, target in pending
            if not has_data(title, run_query(auth, target)[1])
        ]
        if not pending or time.monotonic() >= deadline:
            break
        time.sleep(10)

    assert not pending, [f"{title} ({target['refId']})" for title, target in pending]
