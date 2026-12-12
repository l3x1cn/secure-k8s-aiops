# Konfiguracja Alertmanagera (T19, T25) na działającym klastrze: używani odbiorcy
# wysyłają e-mail do Mailpit albo są odbiorcą null bez integracji (docs/architektura.md,
# sekcja „Alerty”; alertmanager.config w deploy/observability/values/kube-prometheus-stack.yaml).
# Test odtwarza wybór trasy dla IncidentConfirmed orders, by wykryć wcześniejszą trasę,
# która przejmie alert lub doda innego odbiorcę, mimo obecności trasy dla severity=critical.
# Test czyta konfigurację wczytaną przez Alertmanagera (config.original z GET
# /api/v2/status), a nie plik wartości, więc łapie też zmianę niezastosowaną
# w klastrze. Dostarczenie e-maili sprawdza tests/e2e/test_alert_flow.py.
# Zapytania idą przez proxy API serwera (kubectl get --raw), bez port-forwardu.
# Uruchomienie: uv run --locked pytest tests/observability/test_alertmanager.py
# (kubectl z mise.toml w PATH). Kontekst: zmienna KUBE_CONTEXT, domyślnie
# kind-secure-k8s-aiops, jak w Makefile.
import json
import os
import re
import shutil
import subprocess
from collections.abc import Iterator
from typing import Any

import pytest
import yaml

pytestmark = pytest.mark.observability

KUBE_CONTEXT = os.environ.get("KUBE_CONTEXT", "kind-secure-k8s-aiops")
# alertmanager-operated tworzy prometheus-operator niezależnie od nazwy release'u
# (jak make alertmanager).
ALERTMANAGER_PROXY = (
    "/api/v1/namespaces/monitoring/services/alertmanager-operated:9093/proxy"
)
# Odbiorca e-maili z kontraktu (docs/architektura.md, „Alerty”), nie z pliku wartości.
MAILPIT_EMAIL = {
    "to": "zespol@platforma.local",
    "from": "alertmanager@platforma.local",
    "smarthost": "mailpit.monitoring.svc:1025",
    "require_tls": False,
}
CRITICAL_PREFIX = "[KRYTYCZNY] "
INCIDENT_LABELS = {
    "alertname": "IncidentConfirmed",
    "service": "orders",
    "severity": "critical",
    "detector": "hybrid",
}
MATCHER = re.compile(r'("(?:[^"\\]|\\.)*"|[^\s!=~]+)\s*(!=|=~|!~|=)\s*(.*)')

type JsonObject = dict[str, Any]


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


def routes(route: JsonObject) -> Iterator[JsonObject]:
    """Trasa i wszystkie jej podtrasy w głąb."""
    yield route
    for child in route.get("routes", []):
        yield from routes(child)


def unquote(value: str) -> str:
    # Wczytana konfiguracja cytuje wartości, zachowując znaki ucieczki OpenMetrics.
    return json.loads(value) if value.startswith('"') else value


def route_matchers(route: JsonObject) -> Iterator[tuple[str, str, str]]:
    for name, value in route.get("match", {}).items():
        yield name, "=", value
    for name, value in route.get("match_re", {}).items():
        yield name, "=~", value
    for expression in route.get("matchers", []):
        parsed = MATCHER.fullmatch(expression.strip())
        assert parsed is not None, f"nieznany matcher: {expression!r}"
        name, operator, value = parsed.groups()
        yield unquote(name), operator, unquote(value)


def label_matches(actual: str, operator: str, expected: str) -> bool:
    if operator == "=":
        return actual == expected
    if operator == "!=":
        return actual != expected
    matched = re.fullmatch(expected, actual, flags=re.ASCII) is not None
    return matched if operator == "=~" else not matched


def matching_routes(
    route: JsonObject,
    labels: dict[str, str],
    receiver: str = "",
    group_wait: str = "30s",
) -> Iterator[tuple[str, str]]:
    """Odbiorcy i czasy group_wait dopasowanych tras, od bezwarunkowego korzenia."""
    receiver = route.get("receiver") or receiver
    group_wait = route.get("group_wait", group_wait)
    matched_child = False

    for child in route.get("routes", []):
        if not all(
            label_matches(labels.get(name, ""), operator, value)
            for name, operator, value in route_matchers(child)
        ):
            continue
        matched_child = True
        yield from matching_routes(child, labels, receiver, group_wait)
        if not child.get("continue"):
            return

    if not matched_child:
        yield receiver, group_wait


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
        "app.kubernetes.io/name=alertmanager",
        "--timeout=60s",
    )


@pytest.fixture(scope="module")
def config() -> JsonObject:
    """Konfiguracja wczytana przez Alertmanagera."""
    path = f"{ALERTMANAGER_PROXY}/api/v2/status"
    status = json.loads(kubectl("get", "--raw", path).stdout)
    return yaml.safe_load(status["config"]["original"])


@pytest.fixture(scope="module")
def receivers(config: JsonObject) -> dict[str, JsonObject]:
    return {receiver["name"]: receiver for receiver in config["receivers"]}


def test_default_route_sends_to_mailpit(config: JsonObject) -> None:
    route = config["route"]
    assert route["receiver"] == "mailpit", route
    assert route["group_by"] == ["alertname", "service"], route


def test_every_route_receiver_is_mailpit_or_null(
    config: JsonObject, receivers: dict[str, JsonObject]
) -> None:
    used = {"null"}
    used.update(
        route["receiver"] for route in routes(config["route"]) if route.get("receiver")
    )
    for name in sorted(used):
        receiver = receivers[name]
        # Klucze *_configs to integracje, pozostałe klucze to metadane Alertmanagera.
        integrations = {key for key in receiver if key.endswith("_configs")}
        if name == "null":
            assert not integrations, (name, integrations)
            continue
        assert integrations == {"email_configs"}, (name, integrations)
        assert receiver["email_configs"], name
        for email in receiver["email_configs"]:
            actual = {key: email.get(key) for key in MAILPIT_EMAIL}
            assert actual == MAILPIT_EMAIL, (name, actual)


def test_critical_alerts_go_to_mailpit_with_prefix(
    config: JsonObject, receivers: dict[str, JsonObject]
) -> None:
    root = config["route"]
    critical = [
        route
        for route in routes(root)
        if list(route_matchers(route)) == [("severity", "=", "critical")]
    ]
    assert len(critical) == 1, critical

    destinations = list(matching_routes(root, INCIDENT_LABELS))
    assert len(destinations) == 1, destinations
    ((receiver, group_wait),) = destinations
    assert group_wait == "0s", destinations
    emails = receivers[receiver].get("email_configs")
    assert emails, receiver
    for email in emails:
        subject = email.get("headers", {}).get("Subject", "")
        assert subject.startswith(CRITICAL_PREFIX), (receiver, subject)
