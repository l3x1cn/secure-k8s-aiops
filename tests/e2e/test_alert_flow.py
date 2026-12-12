# Przepływ alertu end-to-end (T27) na działającym klastrze po rozgrzewce detektora:
# awaria albo ruch intrudera → reguła lub detektor ML → Prometheus → Alertmanager →
# e-mail w Mailpit (docs/architektura.md, sekcje „Alerty” i „Scenariusze awarii”).
# Test przyjmuje tylko nowe wiadomości dostarczone w ciągu 5 min od pierwszego
# polecenia. Rozpoznaje je po alertname i service w temacie, bo te same zdarzenia
# dają też e-maile dla frontend. Opóźnienia trafiają do JUnit email_delay_seconds:<alert>.
# Najpierw S1 (pętla CPU w orders → AnomalyDetected), potem skan jak S7
# (PolicyDeniedConnections i IncidentConfirmed), bo skan sam wywołuje AnomalyDetected.
# Przed skanem czekamy, aż orders wróci do stanu bazowego. Gdy S1 sam wywoła
# IncidentConfirmed, komunikat wskazuje, kiedy ponowić tylko testy skanu, bez
# ponownego S1. make test uruchamia ten moduł przed testami obserwowalności
# i bezpieczeństwa, które też wywołują alerty orders.
# Niegotowy model lub niedawna aktywność alertu kończy test z godziną ponowienia.
# Zapytania idą przez proxy API serwera (kubectl get --raw), bez port-forwardu.
# Uruchomienie: uv run --locked pytest tests/e2e (kubectl z mise.toml w PATH).
# Kontekst: zmienna KUBE_CONTEXT, domyślnie kind-secure-k8s-aiops, jak w Makefile.
import json
import os
import re
import select
import shutil
import subprocess
import time
import urllib.parse
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Any
from uuid import uuid4

import pytest

from aiops.model import (
    DEFAULT_TRAIN_WINDOW,
    TRAIN_WINDOW_ENV,
    ZSCORE_HISTORY,
    parse_window,
)

pytestmark = pytest.mark.e2e

KUBE_CONTEXT = os.environ.get("KUBE_CONTEXT", "kind-secure-k8s-aiops")
PROMETHEUS_PROXY = (
    "/api/v1/namespaces/monitoring/services/prometheus-operated:9090/proxy"
)
MAILPIT_PROXY = "/api/v1/namespaces/monitoring/services/mailpit:8025/proxy"
FAULT_RUNNER = ("exec", "-n", "loadgen", "deploy/fault-runner", "--", "fault-runner")
RUN_LOCK = ("-n", "intruder", "configmap", "t27-alert-flow-lock")
# Adresat z odbiorców mailpit i mailpit-krytyczny (docs/architektura.md, „Alerty”).
MAIL_TO = "zespol@platforma.local"
# Limit z issue T27: e-mail najwyżej 5 min po pierwszym poleceniu awarii albo ruchu.
EMAIL_LIMIT_SECONDS = 300
POLL_SECONDS = 5
KUBECTL_TIMEOUT_SECONDS = 65  # kubectl wait może czekać do 60 s.
# S1 z docs/architektura.md („Scenariusze awarii”): pętla CPU w orders przez 4 min.
S1_SECONDS = 240
# Jak w test_anomaly_detector.py: po TRAIN_WINDOW krok pętli 30 s, scrape 15 s i zapas.
READY_MARGIN_SECONDS = 120
ANOMALY_QUIET_SECONDS = int(ZSCORE_HISTORY.total_seconds())
# Prometheus ponawia wysyłkę rozwiązanego alertu przez 15 min. Alertmanager może
# utrzymać grupę do następnego group_interval (5 min). Minuta zapasu.
GROUP_QUIET_SECONDS = (15 + 5 + 1) * 60
# Flaga ML orders gaśnie zwykle do minuty po końcu S1; HighCPU po spadku CPU.
BASELINE_WAIT_SECONDS = 300
SCAN_START_SECONDS = 15
SCAN_STOP_SECONDS = 15
# Skan jak S7 (SCAN w chaos/run.py): co sekundę 6 prób naraz na IP poda orders.
# Nie zbieramy wyników prób: dowodem są alerty od odrzuceń przez politykę.
# Pętla nie zakłada pliku sama, więc spóźniony kubectl exec nie wznowi już skanu.
SCAN_FLAG = PurePosixPath("/tmp/t27-scan.run")
SCAN = f"""flag=$2
[ -f "$flag" ] || exit 1
end=$(($(date +%s) + {EMAIL_LIMIT_SECONDS}))
printf 1
while [ -f "$flag" ] && [ "$(date +%s)" -lt "$end" ]; do
  for port in 8080 22 80 443 5432 6379; do
    curl -s -o /dev/null -m 1 "http://$1:$port/" &
  done
  sleep 1
  wait
done
rm -f "$flag"
"""
# Domyślny temat Alertmanagera: [FIRING:<liczba>] <alertname> <service> (…); trasa
# severity="critical" dokłada prefiks [KRYTYCZNY].
SUBJECT = re.compile(r"(?:\[KRYTYCZNY\] )?\[FIRING:\d+\] (\S+) (\S+)")


type JsonObject = dict[str, Any]
type Record = Callable[[str, object], None]


@dataclass
class Run:
    id: str
    safe_to_unlock: bool = True
    s1_stopped: bool = False


@dataclass
class EmailWindow:
    known: frozenset[str]
    deadline: float = field(init=False)
    started: float = field(init=False)
    # Wspólny ostatni odczyt dla obu testów skanu, także gdy pierwszy zużył budżet.
    fresh: list[JsonObject] = field(default_factory=list, init=False)

    def __post_init__(self) -> None:
        self.deadline = time.monotonic() + EMAIL_LIMIT_SECONDS
        self.started = time.time()


@dataclass(frozen=True)
class Scan:
    window: EmailWindow
    process: subprocess.Popen[str]


def kubectl(
    *args: str, check: bool = True, timeout: float = KUBECTL_TIMEOUT_SECONDS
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


def get_json(path: str, *, timeout: float = KUBECTL_TIMEOUT_SECONDS) -> JsonObject:
    return json.loads(kubectl("get", "--raw", path, timeout=timeout).stdout)


def query(expr: str) -> list[tuple[dict[str, str], float]]:
    """Wynik zapytania natychmiastowego: etykiety i wartość każdej serii."""
    params = urllib.parse.urlencode({"query": expr})
    body = get_json(f"{PROMETHEUS_PROXY}/api/v1/query?{params}")
    assert body["status"] == "success", body
    return [
        (series["metric"], float(series["value"][1]))
        for series in body["data"]["result"]
    ]


def utc(timestamp: float) -> str:
    return f"{datetime.fromtimestamp(timestamp, UTC):%H:%M:%S} UTC"


def running_pod(namespace: str, name: str) -> JsonObject:
    """Jedyny działający pod wskazanego Deploymentu, bez podów usuwanych."""
    pods = json.loads(
        kubectl(
            "get",
            "pods",
            "-n",
            namespace,
            "-l",
            f"app.kubernetes.io/name={name}",
            "--field-selector=status.phase=Running",
            "-o",
            "json",
        ).stdout
    )["items"]
    active = [pod for pod in pods if not pod["metadata"].get("deletionTimestamp")]
    assert len(active) == 1, (
        f"oczekiwany jeden działający pod {namespace}/{name}, są {len(active)}"
    )
    return active[0]


def detector_ready_at() -> float:
    """Start kontenera anomaly-detector + TRAIN_WINDOW + zapas (czas unix)."""
    pod = running_pod("aiops", "anomaly-detector")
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
    return (
        started.timestamp()
        + parse_window(window).total_seconds()
        + READY_MARGIN_SECONDS
    )


def require_model_ready() -> None:
    ready = query('max(aiops_model_ready{service="orders"})')
    if [value for _, value in ready] == [1.0]:
        return
    ready_at = detector_ready_at()
    if time.time() < ready_at:
        pytest.fail(
            "model orders nie jest gotowy (aiops_model_ready): rozgrzewka detektora "
            f"trwa do {utc(ready_at)}. Ponów po {utc(ready_at)}."
        )
    pytest.fail(
        "model orders nie jest gotowy (aiops_model_ready) mimo końca rozgrzewki "
        f"o {utc(ready_at)}: sprawdź logi treningu detektora."
    )


def require_quiet(alertname: str, seconds: int, reason: str) -> None:
    """Pada, gdy alert orders był aktywny (pending albo firing) w ostatnich `seconds`."""
    selector = f'ALERTS{{alertname="{alertname}", service="orders"}}'
    # Czas ostatniej próbki alertu w oknie; krok podzapytania to połowa kroku reguł.
    last = query(f"max(max_over_time(timestamp({selector})[{seconds}s:15s]))")
    if last:
        seen = last[0][1]
        # Podzapytanie widzi próbkę aż do znacznika nieaktualności (do 30 s później).
        retry_at = seen + seconds + 30
        pytest.fail(
            f"{alertname} orders aktywny o {utc(seen)}: {reason}. "
            f"Ponów po {utc(retry_at)}."
        )


def require_scan_groups_quiet(*, after_s1: bool = False) -> None:
    reason = "nowy e-mail tej grupy mógłby czekać na group_interval Alertmanagera"
    if after_s1:
        reason += "; po S1 ponów tylko skan (`uv run --locked pytest tests/e2e -k intruder_scan`)"
    for alertname in ("PolicyDeniedConnections", "IncidentConfirmed"):
        require_quiet(alertname, GROUP_QUIET_SECONDS, reason)


def wait_for_orders_baseline() -> None:
    """Czeka, aż orders nie ma alertów regułowych ani świeżej flagi ML."""
    deadline = time.monotonic() + BASELINE_WAIT_SECONDS
    while True:
        rules = query('ALERTS{detector="rules", service="orders"}')
        flag = [
            value
            for _, value in query(
                'max(aiops_anomaly{service="orders"}) and on () '
                "(time() - max(aiops_last_evaluation_timestamp_seconds) < 60)"
            )
        ]
        if not rules and flag == [0.0]:
            return
        if time.monotonic() >= deadline:
            pytest.fail(
                f"orders bez stanu bazowego po {BASELINE_WAIT_SECONDS} s: "
                f"alerty regułowe {rules}, flaga ML {flag}"
            )
        time.sleep(POLL_SECONDS)


def fault_runner(*args: str) -> None:
    """Polecenie fault-runner w podzie loadgen/fault-runner, do 5 prób co 2 s."""
    for attempt in range(5):
        result = kubectl(*FAULT_RUNNER, *args, check=False)
        if result.returncode == 0:
            return
        # Po restarcie orders usługa dostaje endpoint chwilę po gotowości kontenera.
        if attempt < 4:
            time.sleep(2)
    pytest.fail(
        f"fault-runner {' '.join(args)}: kod {result.returncode}, {result.stderr}"
    )


def wait_for_scan_start(process: subprocess.Popen[str], flag: str) -> None:
    """Czeka na potwierdzenie, że pętla odczytała plik sterujący w podzie."""
    assert process.stdout is not None
    ready, _, _ = select.select([process.stdout], [], [], SCAN_START_SECONDS)
    if not ready:
        pytest.fail(
            f"skan intrudera bez potwierdzenia {flag} po {SCAN_START_SECONDS} s"
        )
    if os.read(process.stdout.fileno(), 1) != b"1":
        _, stderr = process.communicate(timeout=SCAN_START_SECONDS)
        pytest.fail(f"skan intrudera: kod {process.returncode}, {stderr}")


def stop_scan(
    intruder: tuple[str, ...], flag: str, process: subprocess.Popen[str] | None
) -> None:
    """Zatrzymuje pętlę w podzie i odbiera proces lokalny także po błędzie sprzątania."""
    try:
        kubectl(*intruder, "rm", "-f", flag, timeout=SCAN_STOP_SECONDS)
        if process is not None:
            try:
                _, stderr = process.communicate(timeout=SCAN_STOP_SECONDS)
            except subprocess.TimeoutExpired:
                pytest.fail(
                    f"skan intrudera działa {SCAN_STOP_SECONDS} s po usunięciu {flag}"
                )
            if process.returncode != 0:
                pytest.fail(f"skan intrudera: kod {process.returncode}, {stderr}")
    finally:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()


def mailpit_messages(*, timeout: float = KUBECTL_TIMEOUT_SECONDS) -> list[JsonObject]:
    """Wszystkie wiadomości: Mailpit trzyma ich najwyżej 1000 (--max=1000)."""
    path = f"{MAILPIT_PROXY}/api/v1/messages?limit=1000"
    return get_json(path, timeout=timeout)["messages"]


def mailpit_ids() -> frozenset[str]:
    return frozenset(message["ID"] for message in mailpit_messages())


def mailpit_body(message_id: str) -> str:
    """Treść HTML i tekstowa wiadomości."""
    message = get_json(f"{MAILPIT_PROXY}/api/v1/message/{message_id}")
    return message["HTML"] + message["Text"]


def created(message: JsonObject) -> float:
    return datetime.fromisoformat(message["Created"]).timestamp()


def alert_of(subject: str) -> tuple[str, str] | None:
    """(alertname, service) z tematu e-maila Alertmanagera albo None."""
    match = SUBJECT.match(subject)
    return None if match is None else (match[1], match[2])


def earliest_email(alertname: str, window: EmailWindow) -> JsonObject | None:
    earliest = None
    earliest_at = window.started + EMAIL_LIMIT_SECONDS
    for message in window.fresh:
        if alert_of(message["Subject"]) == (alertname, "orders"):
            received = created(message)
            if window.started <= received <= earliest_at:
                earliest, earliest_at = message, received
    return earliest


def wait_for_email(
    alertname: str, window: EmailWindow, traffic: subprocess.Popen[str] | None = None
) -> JsonObject:
    """Najwcześniejszy nowy e-mail alertu `alertname` dla orders, w oknie bodźca."""
    found = earliest_email(alertname, window)
    while found is None:
        remaining = window.deadline - time.monotonic()
        if remaining <= 0:
            break
        if traffic is not None and traffic.poll() not in (None, 0):
            pytest.fail(f"skan intrudera: kod {traffic.returncode}")
        timeout = min(KUBECTL_TIMEOUT_SECONDS, remaining)
        try:
            messages = mailpit_messages(timeout=timeout)
        except subprocess.TimeoutExpired:
            if timeout == remaining:
                break
            pytest.fail(f"API Mailpit nie odpowiedziało w {timeout:g} s")
        window.fresh = [
            message for message in messages if message["ID"] not in window.known
        ]
        found = earliest_email(alertname, window)
        remaining = window.deadline - time.monotonic()
        if found is None and remaining > 0:
            # Zagęszczamy odczyty pod koniec, zamiast przespać resztę okna.
            time.sleep(min(POLL_SECONDS, remaining / 2))
    if found is None:
        subjects = sorted(message["Subject"] for message in window.fresh)
        pytest.fail(
            f"brak e-maila {alertname} orders po {EMAIL_LIMIT_SECONDS} s; "
            f"nowe e-maile: {subjects}"
        )
    return found


def check_delivery(
    alertname: str, message: JsonObject, started: float, record: Record
) -> None:
    """Opóźnienie do JUnit, potem limit i adresat."""
    delay = created(message) - started
    record(f"email_delay_seconds:{alertname}", round(delay, 1))
    assert 0 <= delay <= EMAIL_LIMIT_SECONDS, (message["Subject"], delay)
    assert [to["Address"] for to in message["To"]] == [MAIL_TO], message["To"]


@pytest.fixture(scope="module", autouse=True)
def cluster() -> Iterator[Run]:
    if shutil.which("kubectl") is None:
        pytest.fail("Brak kubectl w PATH: aktywuj mise albo użyj `mise exec --`.")
    result = kubectl("get", "--raw", "/readyz", check=False)
    if result.returncode != 0:
        pytest.fail(f"Klaster {KUBE_CONTEXT} niedostępny (make up): {result.stderr}")
    for name in ("prometheus", "alertmanager"):
        kubectl(
            "wait",
            "-n",
            "monitoring",
            "--for=condition=Ready",
            "pod",
            "-l",
            f"app.kubernetes.io/name={name}",
            "--timeout=60s",
        )
    for namespace, name in (
        ("monitoring", "mailpit"),
        ("aiops", "anomaly-detector"),
        ("loadgen", "fault-runner"),
        ("intruder", "intruder"),
    ):
        kubectl(
            "wait",
            "-n",
            namespace,
            "--for=condition=Available",
            f"deployment/{name}",
            "--timeout=30s",
        )

    # Blokada w API klastra działa również przy starcie z innego hosta lub kontekstu.
    run = Run(uuid4().hex)
    lock = kubectl("create", *RUN_LOCK, f"--from-literal=run={run.id}", check=False)
    if lock.returncode != 0:
        pytest.fail(
            f"nie można zająć blokady T27: {lock.stderr}"
            "Po przerwanym przebiegu usuń ConfigMap intruder/t27-alert-flow-lock tylko "
            "po upewnieniu się, że nie trwają już test, awaria CPU ani skan."
        )
    try:
        yield run
    finally:
        # Bez potwierdzenia sprzątania nie pozwalamy uruchomić następnego przebiegu.
        if run.safe_to_unlock:
            kubectl("delete", *RUN_LOCK)


@pytest.fixture(scope="module")
def scan(cluster: Run) -> Iterator[Scan]:
    """Uruchamia jeden skan do końca obu testów, po sprawdzeniu warunków wstępnych."""
    require_model_ready()
    if not cluster.safe_to_unlock:
        pytest.fail("nie potwierdzono zakończenia S1; skan nie wystartował")
    if not cluster.s1_stopped:
        # Samodzielny skan ma od razu zgłosić niedawną aktywność grup.
        require_scan_groups_quiet()
    wait_for_orders_baseline()
    if cluster.s1_stopped:
        # S1 mógł wywołać incydent, zanim orders wrócił do stanu bazowego.
        require_scan_groups_quiet(after_s1=True)

    address = running_pod("shop", "orders")["status"]["podIP"]
    pod = running_pod("intruder", "intruder")["metadata"]["name"]
    intruder = ("exec", "-n", "intruder", pod, "--")
    flag = f"{SCAN_FLAG}.{cluster.id}"
    process: subprocess.Popen[str] | None = None
    with ExitStack() as stack:
        cluster.safe_to_unlock = False
        try:
            kubectl(*intruder, "touch", flag)
            known = mailpit_ids()
            require_scan_groups_quiet()
            window = EmailWindow(known)
            process = stack.enter_context(
                subprocess.Popen(
                    [
                        "kubectl",
                        "--context",
                        KUBE_CONTEXT,
                        *intruder,
                        "sh",
                        "-c",
                        SCAN,
                        "scan",
                        address,
                        flag,
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
            )
            wait_for_scan_start(process, flag)
            yield Scan(window, process)
        finally:
            stop_scan(intruder, flag, process)
            cluster.safe_to_unlock = True


def test_s1_sends_anomaly_detected_email(
    cluster: Run, record_testsuite_property: Record
) -> None:
    require_model_ready()
    require_quiet(
        "AnomalyDetected",
        ANOMALY_QUIET_SECONDS,
        "S1 wymaga 30 min bez anomalii orders (historia z-score detektora)",
    )
    window = EmailWindow(mailpit_ids())
    cluster.safe_to_unlock = False
    try:
        fault_runner("fault", "cpu", "--seconds", str(S1_SECONDS))
        message = wait_for_email("AnomalyDetected", window)
    finally:
        # Także po nieudanym starcie: orders mógł przyjąć awarię bez odpowiedzi.
        fault_runner("stop")
        cluster.s1_stopped = True
        cluster.safe_to_unlock = True
    check_delivery(
        "AnomalyDetected", message, window.started, record_testsuite_property
    )


def test_intruder_scan_sends_policy_denied_email(
    scan: Scan, record_testsuite_property: Record
) -> None:
    message = wait_for_email("PolicyDeniedConnections", scan.window, scan.process)
    check_delivery(
        "PolicyDeniedConnections",
        message,
        scan.window.started,
        record_testsuite_property,
    )


def test_intruder_scan_sends_incident_confirmed_email(
    scan: Scan, record_testsuite_property: Record
) -> None:
    # Alert regułowy PolicyDeniedConnections w stanie firing i świeża flaga ML orders
    # (cecha policy_drops_rate1m) naraz; trasa severity="critical" dokłada prefiks.
    message = wait_for_email("IncidentConfirmed", scan.window, scan.process)
    check_delivery(
        "IncidentConfirmed", message, scan.window.started, record_testsuite_property
    )
    assert message["Subject"].startswith("[KRYTYCZNY] "), message["Subject"]
    # Adnotacja description wymienia alerty regułowe, które potwierdziły incydent.
    assert "PolicyDeniedConnections" in mailpit_body(message["ID"]), message["ID"]
