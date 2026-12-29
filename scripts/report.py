"""Raport testów z artefaktów GitHub Actions jednego commitu (T31).

Użycie: uv run --locked python scripts/report.py [--e2e-run ID] [--reports DIR]
Bez --e2e-run wybiera E2E_RUN ze środowiska lub najnowszy zielony E2E na main.
Pobiera artefakty E2E, CI i Images przez gh do DIR/ci/ i zapisuje
DIR/raport-testow.md. Linki względne działają, gdy plik leży jeden poziom
pod korzeniem repozytorium (np. w reports/ lub docs/).
Po sprawdzeniu opcji usuwa poprzedni raport, zanim sprawdzi katalog DIR/ci/.
Obcy katalog pozostawia nietknięty i kończy pracę bez wywołania gh.

Każdy JUnit musi zawierać przypadki testowe, a raport detekcji — tytuł i trzy
sekcje ewaluacji. Lista Results skanu Trivy musi zawierać wynik klasy
os-pkgs dla obrazu albo config dla manifestów. Brak poszczególnych list
znalezisk oznacza brak znalezisk. Skan obrazu wymaga też metadanych obrazu
i wersji Trivy.

Kody wyjścia: 0 — raport bez problemów; 1 — raport z problemami albo błąd
krytyczny bez nowego raportu (m.in. obcy katalog ci/, brak właściwego,
zakończonego przebiegu E2E lub błąd gh podczas wyboru przebiegów);
2 — błędne opcje lub wartość E2E_RUN.
"""

import argparse
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from fnmatch import fnmatchcase
from pathlib import Path
from typing import TypedDict, cast

REPO = "l3x1cn/secure-k8s-aiops"
REPO_URL = f"https://github.com/{REPO}"
REPO_ROOT = Path(__file__).resolve().parents[1]
REPORT_NAME = "raport-testow.md"
MARKER = ".report-artifacts"
GH_TIMEOUT = 300
RUN_FIELDS = "databaseId,workflowName,headSha,headBranch,event,status,conclusion,url,createdAt,attempt,jobs"
JUNIT_FILES = {
    "unit-reports/junit-unit.xml": ("ci", "unit"),
    "e2e-reports/junit-test-s1.xml": ("e2e", "e2e"),
    "e2e-reports/junit-test.xml": ("e2e", "e2e"),
}
DETECTION_REPORT = "e2e-reports/runs/e2e/detection-report.md"
CONFIG_SCAN = "trivy-config/config.json"
SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN")
GATE = frozenset({"CRITICAL", "HIGH"})
ALERTS = ("AnomalyDetected", "PolicyDeniedConnections", "IncidentConfirmed")
ROLES = (
    "R1 Platforma i lider techniczny",
    "R2 Bezpieczeństwo",
    "R3 Obserwowalność (SRE)",
    "R4 AI/ML",
)

# Jak w aiops/src/aiops/evaluate.py: encja kreski nie jest separatorem tabeli.
_CELL_ESCAPES = str.maketrans(
    {
        **{char: f"&#{ord(char)};" for char in "\\|`*_~[]$.@#:"},
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        "\r": " ",
        "\n": " ",
    }
)

type Gh = Callable[[Sequence[str]], str]
type JobKey = tuple[str, str]


class GhError(Exception):
    """GitHub CLI nie zwrócił danych potrzebnych do raportu."""


class ReportError(Exception):
    """Nie da się bezpiecznie rozpocząć raportu dla wybranego przebiegu."""


@dataclass(frozen=True)
class Job:
    url: str
    conclusion: str


@dataclass(frozen=True)
class WorkflowRun:
    label: str
    id: int
    workflow: str
    url: str
    branch: str
    event: str
    status: str
    conclusion: str
    created: datetime
    attempt: int
    jobs: dict[str, Job]


@dataclass(frozen=True)
class Runs:
    commit: str
    e2e: WorkflowRun
    ci: WorkflowRun | None
    images: WorkflowRun | None


@dataclass(frozen=True)
class Case:
    node: str
    package: str
    outcome: str
    seconds: float
    message: str


@dataclass(frozen=True)
class Criterion:
    key: str
    title: str
    claim: str
    tests: tuple[str, ...]
    jobs: tuple[JobKey, ...]
    links: tuple[tuple[str, str], ...]
    trivy_gate: bool = False
    email_delays: bool = False
    complete_report: bool = False


# Identyfikatory wariantów pochodzą z parametryzacji w tests/security/.
_DEFAULT_DENY_NAMESPACES = ("shop", "loadgen", "aiops")
_RBAC_MATRIX = "tests/security/test_rbac.py::test_permission_matrix"
_PSA = "tests/security/test_pod_security.py::test_privileged_pod_is_rejected"
_NET = "tests/security/test_network_policies.py"
_FLOW = "tests/e2e/test_alert_flow.py"
_E2E_JOB = (("e2e", "e2e"),)
_HUBBLE = "../docs/img/hubble-intruder-orders-dropped.png"
_GRAFANA_SECURITY = "../docs/img/grafana-bezpieczenstwo.png"

CRITERIA = (
    Criterion(
        "KO1",
        "Powtarzalny manifest",
        "`make down && make up` od zera na dwóch maszynach + zielony e2e w CI (T04, T28)",
        ("tests/e2e/", "tests/observability/", "tests/security/"),
        _E2E_JOB,
        (
            (
                "dwa przebiegi `make down && make up` od zera na maszynie R1 (T04)",
                f"{REPO_URL}/issues/4#issuecomment-6664569509",
            ),
            (
                "świeży klaster `make down && make up` na drugiej maszynie (T18)",
                f"{REPO_URL}/pull/57#issuecomment-6795148936",
            ),
        ),
    ),
    Criterion(
        "KO2",
        "Odmowa połączenia",
        "test `intruder → orders` i przepływ `DROPPED (POLICY_DENIED)` w Hubble (T12, T26)",
        (
            f"{_NET}::test_intruder_to_orders_is_denied",
            f"{_NET}::test_hubble_shows_policy_denied_intruder_to_orders",
        ),
        _E2E_JOB,
        (("zrzut Hubble UI: intruder → orders `dropped` (T12)", _HUBBLE),),
    ),
    Criterion(
        "KO3",
        "Obserwowalność",
        "dashboardy Platforma, Bezpieczeństwo i AIOps; logi i zdarzenia w Loki (T16, T17, T22)",
        (
            "tests/observability/test_dashboards.py",
            "tests/observability/test_logs.py",
            "tests/observability/test_metrics.py",
        ),
        _E2E_JOB,
        (
            ("zrzut dashboardu Platforma", "../docs/img/grafana-platforma.png"),
            ("zrzut dashboardu Bezpieczeństwo", _GRAFANA_SECURITY),
            ("zrzut dashboardu AIOps", "../docs/img/grafana-aiops.png"),
            (
                "logi i zdarzenia w Loki po `make down && make up` (T17)",
                f"{REPO_URL}/issues/17#issuecomment-7098293796",
            ),
        ),
    ),
    Criterion(
        "KO4",
        "Alert",
        "e-maile `PolicyDeniedConnections`, `AnomalyDetected` i `IncidentConfirmed` "
        "w Mailpit (T19, T24, T25, T27)",
        (
            f"{_FLOW}::test_s1_sends_anomaly_detected_email",
            f"{_FLOW}::test_intruder_scan_sends_policy_denied_email",
            f"{_FLOW}::test_intruder_scan_sends_incident_confirmed_email",
        ),
        _E2E_JOB,
        (),
        email_delays=True,
    ),
    Criterion(
        "KO5",
        "Raport testów",
        "`docs/raport-testow.md`: wyniki testów, skany Trivy, ewaluacja detekcji (T31)",
        ("scripts/tests/test_report.py",),
        (("ci", "unit"),),
        (
            ("Wyniki testów", "#wyniki-testów"),
            ("Skany Trivy", "#skany-trivy"),
            ("Ewaluacja detekcji", "#ewaluacja-detekcji"),
            ("generator `scripts/report.py`", "../scripts/report.py"),
        ),
        complete_report=True,
    ),
    Criterion(
        "W1",
        "Ograniczenie uprawnień",
        "konta usług bez tokenu API i bez bindingów; role zespołu tylko do odczytu, "
        "bez secrets i exec; PSA `restricted` i securityContext (T11, T13)",
        (
            "tests/security/test_rbac.py::test_own_pods_have_no_service_account_token",
            "tests/security/test_rbac.py::test_service_accounts_have_no_rbac_bindings",
            _RBAC_MATRIX,
            *(
                f"{_RBAC_MATRIX}[developer-{operation}-{ns}]"
                for ns in _DEFAULT_DENY_NAMESPACES
                for operation in ("get-secrets", "list-secrets", "create-pods/exec")
            ),
            f"{_RBAC_MATRIX}[sre-get-secrets-shop]",
            f"{_RBAC_MATRIX}[sre-list-secrets-klaster]",
            f"{_RBAC_MATRIX}[sre-create-pods/exec-shop]",
            "tests/security/test_rbac.py::test_team_roles_are_read_only",
            "tests/security/test_pod_security.py",
            *(f"{_PSA}[{ns}]" for ns in (*_DEFAULT_DENY_NAMESPACES, "intruder")),
            "tests/security/test_pod_security.py::test_own_containers_are_hardened",
        ),
        _E2E_JOB,
        (
            (
                "zrzut dashboardu Bezpieczeństwo: odmowy RBAC i Pod Security (403)",
                _GRAFANA_SECURITY,
            ),
        ),
    ),
    Criterion(
        "W2",
        "Brak publicznych sekretów",
        "sekrety tworzone przy wdrożeniu; gitleaks na całej historii w CI i w pre-commit (T04, T06, T14)",
        ("tests/security/test_secrets.py",),
        (("ci", "secrets"), *_E2E_JOB),
        (
            (
                "testowy PR #45 z fałszywym kluczem AWS zablokowany przez job `secrets`",
                f"{REPO_URL}/pull/45",
            ),
            (
                "commit z fałszywym kluczem zablokowany przez pre-commit (T14)",
                f"{REPO_URL}/issues/14#issuecomment-6787461751",
            ),
        ),
    ),
    Criterion(
        "W3",
        "Skan obrazów",
        "`trivy image --ignore-unfixed --severity CRITICAL,HIGH` przed publikacją; "
        "`trivy config deploy/` (T15)",
        (),
        (("images", "push (*)"), ("ci", "manifests")),
        (
            (
                "testowy PR #62 z `FROM python:3.8-slim` zablokowany przez bramkę Trivy",
                f"{REPO_URL}/pull/62",
            ),
        ),
        trivy_gate=True,
    ),
    Criterion(
        "W4",
        "Test niedozwolonego połączenia",
        "default-deny w shop, loadgen i aiops; odrzucenie widoczne w Hubble; "
        "alert `PolicyDeniedConnections` (T12, T19, T26, T27)",
        (
            f"{_NET}::test_namespace_has_default_deny",
            *(
                f"{_NET}::test_namespace_has_default_deny[{ns}]"
                for ns in _DEFAULT_DENY_NAMESPACES
            ),
            f"{_NET}::test_intruder_to_orders_is_denied",
            f"{_NET}::test_intruder_to_unlisted_pod_is_denied",
            *(
                f"{_NET}::test_intruder_to_unlisted_pod_is_denied[{ns}]"
                for ns in _DEFAULT_DENY_NAMESPACES
            ),
            f"{_NET}::test_hubble_shows_policy_denied_intruder_to_orders",
            f"{_FLOW}::test_intruder_scan_sends_policy_denied_email",
        ),
        _E2E_JOB,
        (
            (
                "test mutacyjny `tests/security/mutation_check.sh` dla `shop/default-deny` (T26)",
                f"{REPO_URL}/issues/26#issuecomment-7067155132",
            ),
            ("zrzut Hubble UI", _HUBBLE),
        ),
    ),
)


def run_gh(args: Sequence[str]) -> str:
    """Uruchamia GitHub CLI bez powłoki i zwraca stdout."""
    command = ["gh", *args]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=GH_TIMEOUT
        )
    except FileNotFoundError as exc:
        raise GhError(
            "gh (GitHub CLI) not found in PATH: install it and run `gh auth login`"
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise GhError(f"{shlex.join(command)}: timed out after {GH_TIMEOUT} s") from exc
    except OSError as exc:
        raise GhError(f"{shlex.join(command)}: {exc}") from exc
    if result.returncode:
        raise GhError(f"{shlex.join(command)}: {result.stderr.rstrip()}")
    return result.stdout


class _GhRunId(TypedDict):
    databaseId: int


class _GhJob(TypedDict):
    name: str
    url: str
    conclusion: str


class _GhRun(_GhRunId):
    workflowName: str
    url: str
    headSha: str
    headBranch: str
    event: str
    status: str
    conclusion: str
    createdAt: str
    attempt: int
    jobs: list[_GhJob]


def _latest_run(gh: Gh, workflow: str, *filters: str) -> int | None:
    data = cast(
        list[_GhRunId],
        json.loads(
            gh(
                [
                    "run",
                    "list",
                    "-R",
                    REPO,
                    "--workflow",
                    workflow,
                    *filters,
                    "--limit",
                    "1",
                    "--json",
                    "databaseId",
                ]
            )
        ),
    )
    return data[0]["databaseId"] if data else None


def _view_run(gh: Gh, run_id: int) -> _GhRun:
    return cast(
        _GhRun,
        json.loads(
            gh(
                [
                    "run",
                    "view",
                    str(run_id),
                    "-R",
                    REPO,
                    "--json",
                    RUN_FIELDS,
                ]
            )
        ),
    )


def _workflow_run(label: str, data: _GhRun) -> WorkflowRun:
    return WorkflowRun(
        label=label,
        id=data["databaseId"],
        workflow=data["workflowName"],
        url=data["url"],
        branch=data["headBranch"],
        event=data["event"],
        status=data["status"],
        conclusion=data["conclusion"],
        created=datetime.fromisoformat(data["createdAt"]),
        attempt=data["attempt"],
        jobs={job["name"]: Job(job["url"], job["conclusion"]) for job in data["jobs"]},
    )


def _resolve_runs(gh: Gh, e2e_run: int | None) -> Runs:
    if e2e_run is None:
        e2e_run = _latest_run(gh, "e2e.yml", "--branch", "main", "--status", "success")
        if e2e_run is None:
            raise ReportError("no successful E2E run on main")

    data = _view_run(gh, e2e_run)
    if data["workflowName"] != "E2E":
        raise ReportError(f"run {e2e_run} is {data['workflowName']}, not E2E")
    if data["status"] != "completed":
        raise ReportError(f"run {e2e_run} is {data['status']}, wait until it completes")

    commit = data["headSha"]

    def companion(workflow: str, label: str) -> WorkflowRun | None:
        run_id = _latest_run(gh, workflow, "--commit", commit, "--event", "push")
        return (
            _workflow_run(label, _view_run(gh, run_id)) if run_id is not None else None
        )

    return Runs(
        commit,
        _workflow_run("E2E", data),
        companion("ci.yml", "CI"),
        companion("images.yml", "Images"),
    )


def resolve_runs(gh: Gh, e2e_run: int | None) -> Runs:
    """Wybiera E2E oraz przebiegi CI i Images z pushu tego samego commitu."""
    try:
        return _resolve_runs(gh, e2e_run)
    except (ValueError, KeyError, TypeError) as exc:
        raise GhError(f"invalid GitHub CLI run data: {exc}") from exc


def _images(run: WorkflowRun | None) -> list[str]:
    if run is None:
        return []
    return sorted(
        match[1]
        for job in run.jobs
        if (match := re.fullmatch(r"push \(([^/\\()]+)\)", job))
    )


def _downloads(runs: Runs) -> Iterator[tuple[WorkflowRun, str]]:
    yield runs.e2e, "e2e-reports"
    if runs.ci is not None:
        yield runs.ci, "unit-reports"
        yield runs.ci, "trivy-config"
    if runs.images is not None:
        for image in _images(runs.images):
            yield runs.images, f"trivy-image-{image}"


def download(gh: Gh, runs: Runs, directory: Path) -> list[str]:
    """Pobiera artefakty i usuwa niekompletne wyniki nieudanych pobrań."""
    problems = []
    for run, artifact in _downloads(runs):
        destination = directory / artifact
        try:
            gh(
                [
                    "run",
                    "download",
                    str(run.id),
                    "-R",
                    REPO,
                    "-n",
                    artifact,
                    "-D",
                    str(destination),
                ]
            )
        except GhError as exc:
            if destination.exists():
                shutil.rmtree(destination)
            problems.append(
                f"pobranie artefaktu `{artifact}` z przebiegu {run.label} {run.id}: {exc}"
            )
    return problems


def package_of(path: str) -> str:
    """Wyznacza pakiet z repozytoryjnej ścieżki pliku testu."""
    directories = path.split("/")[:-1]
    if directories[:1] == ["tests"]:
        return "/".join(directories[:2])
    if "tests" in directories:
        directories = directories[: directories.index("tests")]
    return "/".join(directories) or "."


def _measure(value: str) -> float:
    seconds = float(value)
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError(f"invalid duration: {value!r}")
    return seconds


def read_junit(path: Path) -> tuple[list[Case], dict[str, float]]:
    """Czyta przypadki pytest (xunit2) i opóźnienia zapisane przy testsuite."""
    root = ET.parse(path).getroot()
    cases = []
    outcomes = {"error": "error", "failure": "failed", "skipped": "skipped"}
    for test in root.iter("testcase"):
        classname = test.get("classname", "")
        name = test.attrib["name"]
        if not name.strip():
            raise ValueError("JUnit testcase has no name")
        file = (classname or name).replace(".", "/") + ".py"
        node = f"{file}::{name}" if classname else file
        outcome, message = "passed", ""
        for result in test:
            if result.tag in outcomes:
                outcome = outcomes[result.tag]
                lines = result.get("message", "").splitlines()
                message = lines[0][:300] if lines else ""
                break
        cases.append(
            Case(
                node,
                package_of(file),
                outcome,
                _measure(test.get("time") or "0"),
                message,
            )
        )
    if not cases:
        raise ValueError("JUnit report contains no testcases")

    delays = {}
    for properties in root.iter("properties"):
        for prop in properties.iterfind("property"):
            prefix, _, alert = prop.get("name", "").partition(":")
            if prefix == "email_delay_seconds" and alert:
                delays[alert] = _measure(prop.attrib["value"])
    return cases, delays


def matches(selector: str, node: str) -> bool:
    """Dopasowuje katalog, plik, funkcję lub konkretny wariant pytest."""
    file, _, test = node.partition("::")
    if "::" in selector:
        if "[" in selector.partition("::")[2]:
            return selector == node
        return selector == f"{file}::{test.partition('[')[0]}"
    if selector.endswith("/"):
        return file.startswith(selector)
    return selector.endswith(".py") and selector == file


def cell(text: str) -> str:
    """Chroni tekst z artefaktów przed interpretacją jako Markdown tabeli."""
    return text.translate(_CELL_ESCAPES)


def demote(markdown: str) -> str:
    """Zagnieżdża nagłówki ewaluacji pod sekcją raportu o dwa poziomy."""
    return re.sub(r"^#{1,6}(?= )", r"##\g<0>", markdown, flags=re.MULTILINE)


@dataclass(frozen=True)
class _Scan:
    name: str
    os: str
    version: str
    counts: Counter[str]
    files: int
    secrets: int
    gate: int


def _objects(data: dict[str, object], key: str) -> Iterator[dict[str, object]]:
    if key not in data:
        return
    values = data[key]
    if not isinstance(values, list):
        raise ValueError(f"Trivy {key} must be a list")
    for value in values:
        if not isinstance(value, dict):
            raise ValueError(f"Trivy {key} entries must be objects")
        yield value


def _severity(finding: dict[str, object]) -> str:
    severity = finding["Severity"]
    if not isinstance(severity, str) or not severity:
        raise ValueError("Trivy finding has no severity")
    return severity if severity in SEVERITIES else "UNKNOWN"


def _read_scan(path: Path, artifact_type: str) -> _Scan:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"not a Trivy {artifact_type} report")
    name = data.get("ArtifactName")
    if (
        data.get("SchemaVersion") != 2
        or data.get("ArtifactType") != artifact_type
        or not isinstance(name, str)
        or not name.strip()
    ):
        raise ValueError(f"not a Trivy {artifact_type} report")

    image = artifact_type == "container_image"
    trivy = data.get("Trivy", {})
    version = trivy.get("Version", "") if isinstance(trivy, dict) else None
    if not isinstance(version, str) or (image and not version.strip()):
        raise ValueError("Trivy report has no version")
    system = ""
    if image:
        metadata = data.get("Metadata")
        if not isinstance(metadata, dict) or not metadata:
            raise ValueError("Trivy image report has no metadata")
        os_data = metadata.get("OS", {})
        if not isinstance(os_data, dict):
            raise ValueError("Trivy image OS must be an object")
        family, os_name = os_data.get("Family", ""), os_data.get("Name", "")
        if not isinstance(family, str) or not isinstance(os_name, str):
            raise ValueError("Trivy image OS family and name must be strings")
        system = f"{family} {os_name}".strip()

    counts: Counter[str] = Counter()
    files = secrets = gate = 0
    required_class = "os-pkgs" if image else "config"
    has_required_result = False
    for result in _objects(data, "Results"):
        result_class = result.get("Class")
        if not isinstance(result_class, str) or not result_class:
            raise ValueError("Trivy result has no class")
        has_required_result |= result_class == required_class
        if image:
            counts.update(
                _severity(finding) for finding in _objects(result, "Vulnerabilities")
            )
            for finding in _objects(result, "Secrets"):
                secrets += 1
                gate += _severity(finding) in GATE
        else:
            files += result_class == "config"
            for finding in _objects(result, "Misconfigurations"):
                severity = _severity(finding)
                status = finding["Status"]
                if status not in ("PASS", "FAIL", "EXCEPTION"):
                    raise ValueError(
                        f"invalid Trivy misconfiguration status: {status!r}"
                    )
                if status == "FAIL":
                    counts[severity] += 1
    if not has_required_result:
        raise ValueError(f"Trivy report has no {required_class} results")
    return _Scan(
        name,
        system,
        version,
        counts,
        files,
        secrets,
        gate + sum(counts[level] for level in GATE),
    )


def _read_detection(path: Path) -> str:
    markdown = path.read_text(encoding="utf-8")
    lines = markdown.splitlines()
    required = {"## Miary", "## Wykrycia według scenariusza", "## Alerty detektorów"}
    if not lines or not re.fullmatch(r"# Ewaluacja detekcji: przebieg \S.*", lines[0]):
        raise ValueError("detection report has no evaluation heading")
    if not required.issubset(lines):
        raise ValueError("detection report is missing evaluation sections")
    return markdown


def _read_artifact[T](
    directory: Path,
    name: str,
    reader: Callable[[Path], T],
    problems: list[str],
) -> T | None:
    try:
        return reader(directory / name)
    except FileNotFoundError:
        problems.append(f"brak pliku `{name}`")
    except (OSError, ET.ParseError, ValueError, KeyError, TypeError) as exc:
        problems.append(f"błąd odczytu `{name}`: {exc}")
    return None


def _utc(date: datetime) -> str:
    return date.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def _number(number: float) -> str:
    return f"{number:.1f}".replace(".", ",")


def _run_checks(runs: Runs) -> list[str]:
    problems = []
    if runs.e2e.conclusion != "success":
        problems.append(f"przebieg E2E {runs.e2e.id}: {runs.e2e.conclusion}")
    if runs.e2e.branch != "main":
        problems.append(
            f"przebieg E2E {runs.e2e.id} z gałęzi `{runs.e2e.branch}`, nie z main"
        )
    for label, run in (("CI", runs.ci), ("Images", runs.images)):
        if run is None:
            problems.append(
                f"brak przebiegu {label} (push) dla commitu {runs.commit[:7]}"
            )
        elif run.conclusion != "success":
            problems.append(f"przebieg {label} {run.id}: {run.conclusion}")
    if runs.images is not None and not _images(runs.images):
        problems.append(f"przebieg Images {runs.images.id}: brak jobów `push (…)`")
    return problems


def _header(runs: Runs, now: datetime, problem_count: int) -> list[str]:
    e2e = runs.e2e
    lines = [
        "# Raport testów",
        "",
        "Raport z `make report` (`scripts/report.py`, T31): wyniki testów, skany Trivy i "
        "ewaluacja detekcji z artefaktów przebiegów GitHub Actions jednego commitu oraz "
        "mapa kryteriów odbioru na dowody. Tabelę „Przegląd” wypełniają recenzenci w kopii "
        "`docs/raport-testow.md`; resztę zmienia tylko generator.",
        "",
        f"- Commit: [`{runs.commit[:7]}`]({REPO_URL}/commit/{runs.commit}).",
        f"- E2E: [przebieg {e2e.id}]({e2e.url}), {_utc(e2e.created)}, gałąź `{e2e.branch}`, "
        f"zdarzenie `{e2e.event}`, próba {e2e.attempt}: `{e2e.conclusion}`.",
    ]
    for label, run in (("CI", runs.ci), ("Images", runs.images)):
        if run is None:
            lines.append(f"- {label}: brak przebiegu `push` dla tego commitu.")
        else:
            lines.append(
                f"- {label}: [przebieg {run.id}]({run.url}), {_utc(run.created)}: `{run.conclusion}`."
            )
    lines.append(f"- Wygenerowano: {_utc(now)}.")
    if problem_count:
        lines.append(
            f"- Wynik: niekompletny, problemy: {problem_count} (sekcja [Problemy](#problemy))."
        )
    else:
        lines.append("- Wynik: wszystkie kryteria spełnione, bez problemów.")
    return lines


def _selector_result(selector: str, cases: Iterable[Case]) -> tuple[str, bool]:
    counts = Counter(case.outcome for case in cases if matches(selector, case.node))
    total = counts.total()
    passed = counts["passed"]
    failed = counts["failed"] + counts["error"]
    skipped = counts["skipped"]
    if failed:
        return f"niezaliczone {failed} z {total}", False
    if passed:
        text = f"zaliczone {passed} z {total}"
        if skipped:
            text += f", pominięte {skipped}"
        return text, not skipped or "::" not in selector
    if skipped:
        return f"pominięte {skipped} z {total}", False
    return "brak wyniku", False


_RUN_LABELS = {"e2e": "E2E", "ci": "CI", "images": "Images"}


def _job_name(key: JobKey) -> str:
    return f"{_RUN_LABELS[key[0]]} · {key[1]}"


def _job_link(runs: Runs, key: JobKey) -> str:
    name = _job_name(key)
    run = getattr(runs, key[0])
    if run is None:
        return f"{name}: brak przebiegu"
    job = run.jobs.get(key[1])
    return f"[{name}]({job.url})" if job else f"{name}: brak joba"


def _criterion_jobs(
    runs: Runs, patterns: tuple[JobKey, ...]
) -> tuple[list[str], set[JobKey], bool]:
    labels = []
    sources = set()
    complete = True
    for workflow, pattern in patterns:
        key = workflow, pattern
        run: WorkflowRun | None = getattr(runs, workflow)
        if run is None:
            labels.append(f"{_job_name(key)}: brak przebiegu")
            complete = False
            continue
        found = False
        for name, job in sorted(run.jobs.items()):
            if not fnmatchcase(name, pattern):
                continue
            found = True
            source = workflow, name
            sources.add(source)
            labels.append(f"[{_job_name(source)}]({job.url}): `{job.conclusion}`")
            complete &= job.conclusion == "success"
        if not found:
            labels.append(f"{_job_name(key)}: brak joba")
            complete = False
    return labels, sources, complete


def _scan_failures(images: dict[str, _Scan | None], config: _Scan | None) -> list[str]:
    bad = [name for name, scan in images.items() if scan is None or scan.gate]
    if not images:
        bad.append("obrazy — brak jobów push")
    if config is None or config.gate:
        bad.append("`deploy/`")
    return bad


def _criterion_rows(
    runs: Runs,
    by_job: dict[JobKey, list[Case]],
    email_delays: dict[str, float],
    images: dict[str, _Scan | None],
    config: _Scan | None,
    complete_report: bool,
) -> tuple[list[str], list[str]]:
    rows, problems = [], []
    for criterion in CRITERIA:
        jobs, sources, fulfilled = _criterion_jobs(runs, criterion.jobs)
        tests = []
        for selector in criterion.tests:
            cases = (
                case
                for source in sources
                if source in by_job
                for case in by_job[source]
            )
            result, evidence = _selector_result(selector, cases)
            tests.append(f"[`{selector}`](../{selector.partition('::')[0]}): {result}")
            fulfilled &= evidence

        notes = []
        if criterion.email_delays:
            delays = (
                f"{alert} {_number(email_delays[alert])} s"
                if alert in email_delays
                else f"{alert} —"
                for alert in ALERTS
            )
            notes.append(
                f"opóźnienia e-maili od pierwszego polecenia: {'; '.join(delays)}"
            )
            fulfilled &= all(alert in email_delays for alert in ALERTS)
        if criterion.trivy_gate:
            bad = _scan_failures(images, config)
            if bad:
                notes.append(
                    f"bramka Trivy czerwona albo bez wyników: {', '.join(bad)} ([Skany Trivy](#skany-trivy))"
                )
                fulfilled = False
            else:
                notes.append(
                    f"bramka Trivy zielona w {len(images) + 1} skanach ([Skany Trivy](#skany-trivy))"
                )
        if criterion.complete_report:
            fulfilled &= complete_report
        notes.extend(f"[{label}]({url})" for label, url in criterion.links)
        title = f"{criterion.key} {criterion.title}"
        status = "spełnione" if fulfilled else "niespełnione"
        if not fulfilled:
            problems.append(f"{title}: {status}")
        rows.append(
            _row(
                title + ": " + criterion.claim,
                status,
                "; ".join(tests) or "—",
                "; ".join(jobs),
                "; ".join(notes) or "—",
            )
        )
    return rows, problems


def _row(*columns: str) -> str:
    return "| " + " | ".join(columns) + " |"


def _case_counts(outcomes: Counter[str], seconds: float) -> tuple[str, ...]:
    return (
        str(outcomes.total()),
        *(str(outcomes[key]) for key in ("passed", "failed", "error", "skipped")),
        f"{_number(seconds)} s",
    )


def _case_rows(
    runs: Runs, by_job: dict[JobKey, list[Case]]
) -> tuple[list[str], list[str]]:
    packages: dict[str, list[Case]] = defaultdict(list)
    jobs: dict[str, set[JobKey]] = defaultdict(set)
    for source, cases in by_job.items():
        for case in cases:
            packages[case.package].append(case)
            jobs[case.package].add(source)

    rows, problems = [], []
    failed, skipped = [], []
    total: Counter[str] = Counter()
    total_seconds = 0.0
    for package, cases in sorted(packages.items()):
        job_links = "; ".join(
            _job_link(runs, source) for source in sorted(jobs[package])
        )
        outcomes = Counter(case.outcome for case in cases)
        seconds = sum(case.seconds for case in cases)
        rows.append(_row(f"`{package}`", job_links, *_case_counts(outcomes, seconds)))
        total.update(outcomes)
        total_seconds += seconds
        for case in sorted(cases, key=lambda case: case.node):
            if case.outcome == "passed":
                continue
            message = cell(case.message) or "—"
            if case.outcome in ("failed", "error"):
                is_error = case.outcome == "error"
                status = "błąd" if is_error else "niezaliczony"
                problem = "błąd testu" if is_error else "test niezaliczony"
                failed.append(f"- `{case.node}` ({status}): {message}")
                problems.append(f"{problem}: `{case.node}`")
            elif case.outcome == "skipped":
                skipped.append(f"- `{case.node}`: {message}")
    rows.append(_row("Razem", "", *_case_counts(total, total_seconds)))
    rows.extend(
        [
            "",
            "Niezaliczone i błędy:",
            "",
            *(failed or ["Brak."]),
            "",
            "Pominięte:",
            "",
            *(skipped or ["Brak."]),
        ]
    )
    return rows, problems


def _gate(scan: _Scan) -> str:
    return "czerwona" if scan.gate else "zielona"


def _scan_rows(
    has_images_run: bool,
    images: dict[str, _Scan | None],
    config: _Scan | None,
) -> tuple[list[str], list[str]]:
    problems = []
    if not has_images_run:
        rows = ["Brak przebiegu Images: brak skanów obrazów."]
    else:
        rows = [
            "| Obraz | Skanowany obraz | System | CRITICAL | HIGH | MEDIUM | LOW | UNKNOWN | Sekrety | Bramka |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for name, scan in images.items():
            if scan is None:
                rows.append(_row(name, *(["—"] * 8), "brak wyników"))
                continue
            rows.append(
                _row(
                    name,
                    f"`{scan.name}`",
                    cell(scan.os) or "—",
                    *(str(scan.counts[level]) for level in SEVERITIES),
                    str(scan.secrets),
                    _gate(scan),
                )
            )
            if scan.gate:
                problems.append(
                    f"bramka Trivy: obraz {name}: znaleziska HIGH/CRITICAL: {scan.gate}"
                )
    rows.extend(
        (
            "",
            "| Manifesty | Pliki | CRITICAL | HIGH | MEDIUM | LOW | Bramka |",
            "|---|---|---|---|---|---|---|",
        )
    )
    if config is None:
        rows.append(_row("`deploy/`", *(["—"] * 5), "brak wyników"))
    else:
        rows.append(
            _row(
                "`deploy/`",
                str(config.files),
                *(str(config.counts[level]) for level in SEVERITIES[:-1]),
                _gate(config),
            )
        )
        if config.gate:
            problems.append(
                f"bramka Trivy: `deploy/`: znaleziska HIGH/CRITICAL: {config.gate}"
            )
    rows.extend(("", "Liczby manifestów to niezaliczone kontrole (status `FAIL`)."))
    return rows, problems


def render(
    runs: Runs,
    artifacts: Path,
    now: datetime,
    download_problems: Sequence[str] = (),
) -> tuple[str, list[str]]:
    """Czyta dowody, ocenia kryteria i zwraca raport Markdown oraz problemy."""
    run_problems = _run_checks(runs)
    file_problems: list[str] = []
    by_job: dict[JobKey, list[Case]] = defaultdict(list)
    email_delays: dict[str, float] = {}
    for name, source in JUNIT_FILES.items():
        junit = _read_artifact(artifacts, name, read_junit, file_problems)
        if junit is not None:
            cases, delays = junit
            by_job[source].extend(cases)
            if source == ("e2e", "e2e"):
                email_delays.update(delays)
    images = {
        name: _read_artifact(
            artifacts,
            f"trivy-image-{name}/image-{name}.json",
            lambda path: _read_scan(path, "container_image"),
            file_problems,
        )
        for name in _images(runs.images)
    }
    config = _read_artifact(
        artifacts,
        CONFIG_SCAN,
        lambda path: _read_scan(path, "filesystem"),
        file_problems,
    )
    detection = _read_artifact(
        artifacts, DETECTION_REPORT, _read_detection, file_problems
    )
    case_rows, test_problems = _case_rows(runs, by_job)
    scan_rows, gate_problems = _scan_rows(runs.images is not None, images, config)
    criterion_rows, criterion_problems = _criterion_rows(
        runs,
        by_job,
        email_delays,
        images,
        config,
        runs.ci is not None
        and runs.images is not None
        and not download_problems
        and not file_problems,
    )
    problems = [
        *run_problems,
        *download_problems,
        *file_problems,
        *test_problems,
        *gate_problems,
        *criterion_problems,
    ]
    versions = sorted(
        {
            scan.version
            for scan in (*images.values(), config)
            if scan is not None and scan.version
        }
    )
    lines = [
        *_header(runs, now, len(problems)),
        "",
        "## Kryteria odbioru",
        "",
        "Pięć kryteriów odbioru z [karty projektu](../docs/karta-projektu.md#kryteria-odbioru--dowód) "
        "(KO1–KO5) i cztery wymogi bezpieczeństwa z [modelu zagrożeń]"
        "(../docs/bezpieczenstwo.md#wymogi-bezpieczeństwa-mvp) (W1–W4). Kryterium wymaga "
        "co najmniej jednego zaliczenia na selektor, żadnego błędu ani niezaliczenia i `success` "
        "każdego wskazanego joba. Liczą się tylko wyniki z tych jobów. Dla selektora funkcji "
        "wszystkie dopasowane warianty muszą być zaliczone; wskazane w tabeli warianty są "
        "obowiązkowe. W3 wymaga też zielonej bramki Trivy we wszystkich skanach, KO4 trzech "
        "zmierzonych opóźnień e-maili, a KO5 kompletu artefaktów raportu.",
        "",
        "| Kryterium | Stan | Testy | Joby CI | Inne dowody |",
        "|---|---|---|---|---|",
        *criterion_rows,
        "",
        "## Wyniki testów",
        "",
        "Testy jednostkowe (`make unit`) z artefaktu `unit-reports` joba `unit` w CI i testy "
        "na klastrze z artefaktu `e2e-reports` joba `e2e` (`junit-test-s1.xml` i `junit-test.xml`). "
        "Pakiet to katalog z testami jednostkowymi albo katalog w `tests/`.",
        "",
        "| Pakiet | Job | Testy | Zaliczone | Niezaliczone | Błędy | Pominięte | Czas |",
        "|---|---|---|---|---|---|---|---|",
        *case_rows,
        "",
        "## Skany Trivy",
        "",
        "Bramka Trivy (`scripts/trivy.sh`, T15) w jobach `push (<obraz>)` przebiegu Images "
        "i w jobie `manifests` przebiegu CI blokuje znaleziska HIGH i CRITICAL. Obrazy skanuje "
        "się z `--ignore-unfixed`, więc liczby obejmują tylko podatności z dostępną poprawką; "
        f"wyjątki z `.trivyignore` są już pominięte. Trivy {', '.join(versions) or '—'}.",
        "",
        *scan_rows,
        "",
        "## Ewaluacja detekcji",
        "",
        "Raport `aiops.evaluate` (T30) z kroku „Ewaluacja detekcji (T30)” przebiegu E2E: "
        "scenariusze S1, S3 i S7 z przerwą 4 min (`chaos/run.py --scenarios S1,S3,S7 --gap 4m`). "
        "Wynik nie jest bramką jakości: okno S7 kończy się po końcu przebiegu (`truncated_windows`), "
        "a alerty z testów mogą jeszcze trwać na starcie S1. Ewaluację S1–S7 w dwóch pełnych "
        "przebiegach opisuje [docs/detekcja.md](../docs/detekcja.md#ewaluacja-na-klastrze-t30).",
        "",
        demote(detection).rstrip()
        if detection is not None
        else "Brak raportu ewaluacji w artefakcie e2e-reports.",
    ]
    if problems:
        lines.extend(["", "## Problemy", "", *(f"- {problem}" for problem in problems)])
    lines.extend(
        [
            "",
            "## Przegląd",
            "",
            "Kryterium akceptacji T31: raport przeglądają wszystkie cztery role zespołu z "
            "[karty projektu](../docs/karta-projektu.md#zespół). Recenzent wpisuje osobę, datę "
            "i link do swojej recenzji albo komentarza w PR.",
            "",
            "| Rola | Osoba | Data | Recenzja |",
            "|---|---|---|---|",
            *(f"| {role} | | | |" for role in ROLES),
            "",
        ]
    )
    return "\n".join(lines), problems


def _run_id(value: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]*", value):
        raise argparse.ArgumentTypeError(f"expected a run ID (digits), got {value!r}")
    return int(value)


def build_parser() -> argparse.ArgumentParser:
    """Definiuje opcje skryptu i domyślną wartość z E2E_RUN."""
    parser = argparse.ArgumentParser(
        prog="scripts/report.py",
        description="Raport testów z mapą kryteriów odbioru z artefaktów GitHub Actions (T31).",
    )
    parser.add_argument(
        "--e2e-run",
        type=_run_id,
        default=os.environ.get("E2E_RUN") or None,
        metavar="ID",
        help="przebieg workflow E2E (także zmienna E2E_RUN); domyślnie najnowszy zielony na main",
    )
    parser.add_argument(
        "--reports",
        type=Path,
        default=REPO_ROOT / "reports",
        metavar="DIR",
        help="artefakty w DIR/ci/, raport w DIR/raport-testow.md",
    )
    return parser


def main(
    argv: Sequence[str] | None = None, *, gh: Gh = run_gh, now: datetime | None = None
) -> int:
    """Zapisuje raport i zwraca kod wyjścia skryptu."""
    args = build_parser().parse_args(argv)
    path = args.reports / REPORT_NAME
    directory = args.reports / "ci"
    marker = directory / MARKER
    try:
        path.unlink(missing_ok=True)
        if directory.is_symlink() or (directory.exists() and not marker.is_file()):
            print(
                f"refusing to replace {directory}: not created by scripts/report.py (no {MARKER})",
                file=sys.stderr,
            )
            return 1

        runs = resolve_runs(gh, args.e2e_run)
        if directory.exists():
            shutil.rmtree(directory)
        directory.mkdir(parents=True)
        marker.write_text("scripts/report.py\n", encoding="utf-8")
        download_problems = download(gh, runs, directory)
        text, problems = render(
            runs, directory, now or datetime.now(UTC), download_problems
        )
        path.write_text(text, encoding="utf-8")
    except (GhError, ReportError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1

    print(path)
    if problems:
        print(
            f"report incomplete: {len(problems)} problem(s), see section Problemy in {path}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
