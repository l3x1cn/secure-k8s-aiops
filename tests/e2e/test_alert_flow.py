# Przepływ alertu end-to-end (T27): awaria → Prometheus → Alertmanager → e-mail w Mailpit, limit 5 min na e-mail.
# - S1 (pętla CPU w orders, jak chaos/run.py) → e-mail AnomalyDetected dla orders (detektor ML, T24);
# - skan intrudera na IP poda orders (S7) → e-mail PolicyDeniedConnections dla orders (reguła z Hubble, T19).
# Kolejność ma znaczenie: S1 najpierw, bo skan też podnosi wynik anomalii orders, a otwarty alert AnomalyDetected
# nie wysłałby nowego e-maila (Alertmanager powiadamia o grupie alertname + service raz na repeat_interval 4h).
# Dlatego przed każdą awarią test czeka, aż alert tej grupy nie jest aktywny w Alertmanagerze.
# Wymaga detektora po rozgrzewce (aiops_model_ready = 1 dla orders) i bez anomalii orders; kolejny S1 dopiero
# po ok. 30 min (historia z-score, docs/detekcja.md). E-maile sprawdza API Mailpit (/api/v1/messages)
# przez proxy API serwera (kubectl get --raw), bez port-forwardu.
# Uruchomienie: uv run --locked pytest -m e2e tests/e2e (kubectl z mise.toml w PATH; do 10 min na e-maile).
# Kontekst: zmienna KUBE_CONTEXT, domyślnie kind-secure-k8s-aiops, jak w Makefile.
import json
import os
import shutil
import subprocess
import time
import urllib.parse
from datetime import UTC, datetime, timedelta

import pytest

pytestmark = pytest.mark.e2e

KUBE_CONTEXT = os.environ.get("KUBE_CONTEXT", "kind-secure-k8s-aiops")
PROMETHEUS_PROXY = (
    "/api/v1/namespaces/monitoring/services/prometheus-operated:9090/proxy"
)
ALERTMANAGER_PROXY = (
    "/api/v1/namespaces/monitoring/services/alertmanager-operated:9093/proxy"
)
MAILPIT_PROXY = "/api/v1/namespaces/monitoring/services/mailpit:http/proxy"
FAULT_RUNNER = ("exec", "-n", "loadgen", "deploy/fault-runner", "--")
INTRUDER = ("exec", "-n", "intruder", "deploy/intruder", "--")
EMAIL_TIMEOUT_SECONDS = 300
# Alert z poprzedniego przebiegu musi się rozwiązać: for + okna rate i krok reguł to kilka minut.
QUIET_TIMEOUT_SECONDS = 600
# S1 jak w chaos/run.py (docs/architektura.md, „Scenariusze awarii”).
S1_SECONDS = 240
# Skan dłuższy niż czekanie na e-mail; kończy go kill po teście.
SCAN_SECONDS = EMAIL_TIMEOUT_SECONDS + 60
SCAN_PID = "/tmp/e2e-scan.pid"
# Ten sam skan co S7 w chaos/run.py: co sekundę 6 prób na IP poda orders, każda najwyżej 1 s.
SCAN = f"""echo $$ > {SCAN_PID}
end=$(($(date +%s) + {SCAN_SECONDS}))
while [ "$(date +%s)" -lt "$end" ]; do
  for port in 8080 22 80 443 5432 6379; do
    curl -s -o /dev/null -m 1 "http://$1:$port/" &
  done
  sleep 1
  wait
done"""


def kubectl(
    *args: str, check: bool = True, timeout: int = 60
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


def get_json(path: str) -> dict | list:
    return json.loads(kubectl("get", "--raw", path).stdout)


def query(expr: str) -> dict[str, float]:
    path = f"{PROMETHEUS_PROXY}/api/v1/query?" + urllib.parse.urlencode({"query": expr})
    body = get_json(path)
    assert body["status"] == "success", body
    return {
        series["metric"].get("service", ""): float(series["value"][1])
        for series in body["data"]["result"]
    }


def active_alerts(alertname: str, service: str) -> list[dict]:
    """Alerty grupy (alertname, service) w Alertmanagerze, także wyciszone i wstrzymane."""
    params = urllib.parse.urlencode(
        [("filter", f'alertname="{alertname}"'), ("filter", f'service="{service}"')]
    )
    return get_json(f"{ALERTMANAGER_PROXY}/api/v2/alerts?{params}")


def wait_until_quiet(alertname: str, service: str) -> None:
    deadline = time.monotonic() + QUIET_TIMEOUT_SECONDS
    while active_alerts(alertname, service):
        if time.monotonic() > deadline:
            pytest.fail(
                f"{alertname} {service} nadal aktywny po {QUIET_TIMEOUT_SECONDS} s: "
                "nowy e-mail by nie przyszedł (repeat_interval 4h); odczekaj i powtórz"
            )
        time.sleep(15)


def emails(alertname: str, service: str, since: datetime) -> list[dict]:
    """Wiadomości Mailpit od since z tematem `[FIRING:n] <alertname> <service> …`."""
    body = get_json(f"{MAILPIT_PROXY}/api/v1/messages?limit=200")
    found = []
    for message in body["messages"]:
        created = datetime.fromisoformat(message["Created"])
        words = message["Subject"].split()
        if (
            created >= since
            and words[0].startswith("[FIRING:")
            and words[1:3] == [alertname, service]
        ):
            found.append(message)
    return found


def common_labels(message: dict) -> list[str]:
    """Wartości wspólnych etykiet z tematu: `… (ml monitoring/… warning)` → [ml, monitoring/…, warning]."""
    subject = message["Subject"]
    return subject[subject.find("(") + 1 :].rstrip(")").split()


def wait_for_email(alertname: str, service: str, since: datetime) -> dict:
    deadline = since + timedelta(seconds=EMAIL_TIMEOUT_SECONDS)
    while datetime.now(UTC) < deadline:
        found = emails(alertname, service, since)
        if found:
            return found[0]
        time.sleep(10)
    pytest.fail(
        f"brak e-maila {alertname} {service} w Mailpit w ciągu "
        f"{EMAIL_TIMEOUT_SECONDS} s od {since.isoformat()}"
    )


def orders_pod_ip() -> str:
    pods = json.loads(
        kubectl(
            "get",
            "pods",
            "-n",
            "shop",
            "-l",
            "app.kubernetes.io/name=orders",
            "--field-selector=status.phase=Running",
            "-o",
            "json",
        ).stdout
    )["items"]
    assert pods, "brak działającego poda orders"
    return pods[0]["status"]["podIP"]


@pytest.fixture(scope="module", autouse=True)
def cluster() -> None:
    if shutil.which("kubectl") is None:
        pytest.fail("Brak kubectl w PATH: aktywuj mise albo użyj `mise exec --`.")
    result = kubectl("get", "--raw", "/readyz", check=False)
    if result.returncode != 0:
        pytest.fail(f"Klaster {KUBE_CONTEXT} niedostępny (make up): {result.stderr}")
    for namespace, deployment in (
        ("loadgen", "fault-runner"),
        ("intruder", "intruder"),
        ("shop", "orders"),
        ("aiops", "anomaly-detector"),
        ("monitoring", "mailpit"),
    ):
        kubectl(
            "wait",
            "-n",
            namespace,
            "--for=condition=Available",
            f"deployment/{deployment}",
            "--timeout=60s",
        )


def test_s1_sends_anomaly_detected_email():
    ready = query('max by (service) (aiops_model_ready{namespace="aiops"})')
    if ready.get("orders") != 1.0:
        pytest.fail(
            f"detektor bez gotowego modelu orders ({ready}): uruchom po rozgrzewce "
            "(TRAIN_WINDOW od startu kontenera anomaly-detector)"
        )
    wait_until_quiet("AnomalyDetected", "orders")
    since = datetime.now(UTC) - timedelta(seconds=1)
    kubectl(
        *FAULT_RUNNER,
        "fault-runner",
        "fault",
        "cpu",
        "--seconds",
        str(S1_SECONDS),
    )
    try:
        message = wait_for_email("AnomalyDetected", "orders", since)
    finally:
        kubectl(*FAULT_RUNNER, "fault-runner", "stop", check=False)
    assert "ml" in common_labels(message), message["Subject"]


def test_intruder_scan_sends_policy_denied_email():
    wait_until_quiet("PolicyDeniedConnections", "orders")
    since = datetime.now(UTC) - timedelta(seconds=1)
    scan = subprocess.Popen(
        [
            "kubectl",
            "--context",
            KUBE_CONTEXT,
            *INTRUDER,
            "sh",
            "-c",
            SCAN,
            "scan",
            orders_pod_ip(),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        message = wait_for_email("PolicyDeniedConnections", "orders", since)
    finally:
        # Zakończenie kubectl exec nie zatrzymuje procesu w podzie: kill po PID z pliku.
        kubectl(
            *INTRUDER,
            "sh",
            "-c",
            f'read pid < {SCAN_PID} && kill "$pid"',
            check=False,
        )
        scan.terminate()
        try:
            scan.wait(timeout=10)
        except subprocess.TimeoutExpired:
            scan.kill()
    assert "rules" in common_labels(message), message["Subject"]
