import importlib.util
import json
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

# Skrypt hosta spoza workspace'u, tak jak chaos/run.py.
_spec = importlib.util.spec_from_file_location(
    "scripts_report", Path(__file__).resolve().parents[1] / "report.py"
)
assert _spec is not None and _spec.loader is not None
report = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = report
_spec.loader.exec_module(report)

NOW = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
COMMIT = "abc1234def0123456789abcdef0123456789abcdef"
UNIT = "unit-reports/junit-unit.xml"
S1 = "e2e-reports/junit-test-s1.xml"
E2E = "e2e-reports/junit-test.xml"
DETECTION = "e2e-reports/runs/e2e/detection-report.md"
CONFIG = "trivy-config/config.json"
FRONTEND = "trivy-image-frontend/image-frontend.json"
ORDERS = "trivy-image-orders/image-orders.json"
FLOW = "tests.e2e.test_alert_flow"
NETWORK = "tests.security.test_network_policies"
RBAC = "tests.security.test_rbac"
PSA = "tests.security.test_pod_security"
E2E_DELAYS = {"PolicyDeniedConnections": 143.0, "IncidentConfirmed": 123.1}
REPORT_TEST = ("scripts.tests.test_report", "test_y", "passed", "")


type JunitCase = tuple[str, str, str, str]


def junit(cases: Sequence[JunitCase], delays: dict[str, float] | None = None) -> str:
    suites = ET.Element("testsuites")
    suite = ET.SubElement(suites, "testsuite")
    if delays:
        properties = ET.SubElement(suite, "properties")
        for name, value in delays.items():
            ET.SubElement(
                properties,
                "property",
                name=f"email_delay_seconds:{name}",
                value=str(value),
            )
    for module, name, outcome, message in cases:
        case = ET.SubElement(
            suite, "testcase", classname=module, name=name, time="1.25"
        )
        if outcome != "passed":
            tag = "failure" if outcome == "failed" else outcome
            ET.SubElement(case, tag, message=message)
    return ET.tostring(suites, encoding="unicode")


def e2e_cases() -> list[JunitCase]:
    tests = [
        (FLOW, "test_intruder_scan_sends_policy_denied_email"),
        (FLOW, "test_intruder_scan_sends_incident_confirmed_email"),
        (NETWORK, "test_intruder_to_orders_is_denied"),
        (NETWORK, "test_hubble_shows_policy_denied_intruder_to_orders"),
        (
            "tests.observability.test_dashboards",
            "test_three_dashboards_are_provisioned",
        ),
        ("tests.observability.test_logs", "test_detector_logs_reach_loki"),
        ("tests.observability.test_metrics", "test_app_targets_are_up"),
        (RBAC, "test_own_pods_have_no_service_account_token"),
        (RBAC, "test_service_accounts_have_no_rbac_bindings"),
        (RBAC, "test_team_roles_are_read_only"),
        (RBAC, "test_permission_matrix[developer-list-pods-shop]"),
        (RBAC, "test_permission_matrix[sre-get-secrets-shop]"),
        (RBAC, "test_permission_matrix[sre-list-secrets-klaster]"),
        (RBAC, "test_permission_matrix[sre-create-pods/exec-shop]"),
        (PSA, "test_own_containers_are_hardened"),
        ("tests.security.test_secrets", "test_history_has_no_leaks"),
    ]
    for ns in ("shop", "loadgen", "aiops"):
        tests.extend(
            [
                (NETWORK, f"test_namespace_has_default_deny[{ns}]"),
                (NETWORK, f"test_intruder_to_unlisted_pod_is_denied[{ns}]"),
                (RBAC, f"test_permission_matrix[developer-get-secrets-{ns}]"),
                (RBAC, f"test_permission_matrix[developer-list-secrets-{ns}]"),
                (RBAC, f"test_permission_matrix[developer-create-pods/exec-{ns}]"),
            ]
        )
    tests.extend(
        (PSA, f"test_privileged_pod_is_rejected[{ns}]")
        for ns in ("shop", "loadgen", "aiops", "intruder")
    )
    cases = [(module, test, "passed", "") for module, test in tests]
    cases.append(
        (
            "tests.observability.test_traffic",
            "test_frontend_rate_oscillates_with_30_minute_period",
            "skipped",
            "Locust działa krócej niż 65 min",
        )
    )
    return cases


def put(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def scan(
    name: str, results: list[dict[str, object]] | None = None
) -> dict[str, object]:
    config = name == "deploy"
    data: dict[str, object] = {
        "SchemaVersion": 2,
        "ArtifactType": "filesystem" if config else "container_image",
        "ArtifactName": name if config else f"ghcr.io/{report.REPO}/{name}:sha-abc1234",
        "Trivy": {"Version": "0.76.0"},
    }
    if not config:
        data["Metadata"] = {"OS": {"Family": "debian", "Name": "13.8"}}
    if results is not None:
        data["Results"] = results
    return data


def bundle(root: Path) -> Path:
    put(
        root, UNIT, junit([("aiops.tests.test_a", "test_x", "passed", ""), REPORT_TEST])
    )
    put(
        root,
        S1,
        junit(
            [(FLOW, "test_s1_sends_anomaly_detected_email", "passed", "")],
            {"AnomalyDetected": 177.1},
        ),
    )
    put(root, E2E, junit(e2e_cases(), E2E_DELAYS))
    put(
        root,
        DETECTION,
        "# Ewaluacja detekcji: przebieg e2e\n\n## Miary\n\n"
        "| Detektor | Wykryte |\n|---|---|\n| ml | 3 z 3 |\n\n"
        "## Wykrycia według scenariusza\n\nBrak scenariuszy w labels.jsonl.\n\n"
        "## Alerty detektorów\n\nBrak alertów.\n",
    )
    put(
        root,
        CONFIG,
        json.dumps(
            scan(
                "deploy",
                [
                    {
                        "Target": "deploy/pod.yaml",
                        "Class": "config",
                        "Misconfigurations": [{"Severity": "MEDIUM", "Status": "FAIL"}],
                    }
                ],
            )
        ),
    )
    put(
        root,
        FRONTEND,
        json.dumps(
            scan(
                "frontend",
                [
                    {
                        "Target": "frontend",
                        "Class": "os-pkgs",
                        "Vulnerabilities": [{"Severity": "MEDIUM"}],
                    }
                ],
            )
        ),
    )
    # Czysty skan ma wynik dla systemu, ale Trivy pomija puste listy znalezisk.
    put(
        root,
        ORDERS,
        json.dumps(scan("orders", [{"Target": "orders", "Class": "os-pkgs"}])),
    )
    return root


def green_runs() -> report.Runs:
    def run(number: int, workflow: str, jobs: Sequence[str]) -> report.WorkflowRun:
        url = f"{report.REPO_URL}/actions/runs/{number}"
        return report.WorkflowRun(
            label=workflow,
            id=number,
            workflow=workflow,
            url=url,
            branch="main",
            event="push",
            status="completed",
            conclusion="success",
            created=NOW.replace(hour=8),
            attempt=1,
            jobs={
                name: report.Job(
                    f"{url}/job/{number}{i}",
                    "skipped" if name.startswith("build (") else "success",
                )
                for i, name in enumerate(jobs)
            },
        )

    return report.Runs(
        COMMIT,
        run(101, "E2E", ["e2e"]),
        run(102, "CI", ["unit", "secrets", "manifests"]),
        run(
            103,
            "Images",
            ["push (orders)", "build (${{ matrix.image }})", "push (frontend)"],
        ),
    )


def slugs(markdown: str) -> set[str]:
    return {
        re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")
        for heading in re.findall(r"^#{1,6} (.+)$", markdown, re.MULTILINE)
    }


def row(markdown: str, prefix: str) -> str:
    return next(
        line for line in markdown.splitlines() if line.startswith(f"| {prefix}")
    )


class FakeGh:
    def __init__(
        self,
        artifacts: Path,
        runs: report.Runs | None = None,
        *,
        fail_after_copy: str | None = None,
        no_green_run: bool = False,
    ) -> None:
        self.artifacts = artifacts
        runs = runs if runs is not None else green_runs()
        self.by_workflow = {
            "e2e.yml": runs.e2e,
            "ci.yml": runs.ci,
            "images.yml": runs.images,
        }
        self.by_id = {
            run.id: run for run in self.by_workflow.values() if run is not None
        }
        self.commit = runs.commit
        self.fail_after_copy = fail_after_copy
        self.no_green_run = no_green_run
        self.calls: list[list[str]] = []

    def __call__(self, args: Sequence[str]) -> str:
        self.calls.append(list(args))
        match list(args):
            case ["run", "list", *rest]:
                workflow = rest[rest.index("--workflow") + 1]
                run = self.by_workflow[workflow]
                if run is None or (workflow == "e2e.yml" and self.no_green_run):
                    return "[]"
                return json.dumps([{"databaseId": run.id}])
            case ["run", "view", number, *_]:
                run = self.by_id[int(number)]
                return json.dumps(
                    {
                        "databaseId": run.id,
                        "workflowName": run.workflow,
                        "headSha": self.commit,
                        "headBranch": run.branch,
                        "event": run.event,
                        "status": run.status,
                        "conclusion": run.conclusion,
                        "url": run.url,
                        "createdAt": run.created.isoformat().replace("+00:00", "Z"),
                        "attempt": run.attempt,
                        "jobs": [
                            {"name": name, "url": job.url, "conclusion": job.conclusion}
                            for name, job in run.jobs.items()
                        ],
                    }
                )
            case ["run", "download", _, *rest]:
                name = rest[rest.index("-n") + 1]
                destination = Path(rest[rest.index("-D") + 1])
                shutil.copytree(self.artifacts / name, destination)
                if name == self.fail_after_copy:
                    raise report.GhError("no artifact matches")
                return ""
            case _:
                raise AssertionError(f"Nieoczekiwane polecenie gh: {args}")


@pytest.fixture(autouse=True)
def without_e2e_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("E2E_RUN", raising=False)


def test_package_of_test_file() -> None:
    expected = {
        "aiops/tests/test_a.py": "aiops",
        "libs/observability/tests/test_observability.py": "libs/observability",
        "services/orders/tests/test_app.py": "services/orders",
        "scripts/tests/test_report.py": "scripts",
        "tests/security/test_rbac.py": "tests/security",
        "docs/test_x.py": "docs",
    }
    assert {path: report.package_of(path) for path in expected} == expected


def test_read_junit_cases_and_delays(tmp_path: Path) -> None:
    put(
        tmp_path,
        E2E,
        junit(
            [
                (
                    NETWORK,
                    "test_intruder_to_unlisted_pod_is_denied[shop]",
                    "passed",
                    "",
                ),
                ("aiops.tests.test_a", "test_x", "failed", "boom | x\ny"),
                ("aiops.tests.test_a", "test_y", "skipped", "Nie dotyczy"),
                ("", RBAC, "error", "Nie zebrano testów"),
            ],
            {"AnomalyDetected": 177.1},
        ),
    )

    cases, delays = report.read_junit(tmp_path / E2E)

    assert cases == [
        report.Case(
            "tests/security/test_network_policies.py::test_intruder_to_unlisted_pod_is_denied[shop]",
            "tests/security",
            "passed",
            1.25,
            "",
        ),
        report.Case(
            "aiops/tests/test_a.py::test_x", "aiops", "failed", 1.25, "boom | x"
        ),
        report.Case(
            "aiops/tests/test_a.py::test_y", "aiops", "skipped", 1.25, "Nie dotyczy"
        ),
        report.Case(
            "tests/security/test_rbac.py",
            "tests/security",
            "error",
            1.25,
            "Nie zebrano testów",
        ),
    ]
    assert delays == {"AnomalyDetected": 177.1}


def test_selector_matching() -> None:
    selector = (
        "tests/security/test_network_policies.py::"
        "test_intruder_to_unlisted_pod_is_denied"
    )
    assert report.matches(selector, f"{selector}[shop]")
    assert not report.matches(selector, f"{selector}_extra")
    assert report.matches(f"{selector}[shop]", f"{selector}[shop]")
    assert not report.matches(f"{selector}[shop]", f"{selector}[aiops]")
    assert report.matches(
        "tests/security/test_pod_security.py",
        "tests/security/test_pod_security.py::test_privileged_pod_is_rejected[shop]",
    )
    assert not report.matches("tests/e2e/", "tests/e2e2/test_x.py::test_y")


def test_complete_bundle_meets_every_criterion(tmp_path: Path) -> None:
    text, problems = report.render(green_runs(), bundle(tmp_path), NOW)

    assert problems == []
    assert "- Wynik: wszystkie kryteria spełnione, bez problemów." in text
    for key in ("KO1", "KO2", "KO3", "KO4", "KO5", "W1", "W2", "W3", "W4"):
        assert "| spełnione |" in row(text, f"{key} ")
    assert "CI · unit" in row(text, "`aiops` |")
    assert "| zielona |" in row(text, "frontend |")
    assert "| 0 | 0 | 0 | 0 | 0 | 0 | zielona |" in row(text, "orders |")
    assert "### Ewaluacja detekcji: przebieg e2e" in text
    assert "#### Miary" in text
    assert "AnomalyDetected 177,1 s" in row(text, "KO4 ")
    assert "Wygenerowano: 2026-12-30 12:00 UTC." in text
    assert "## Problemy" not in text


def test_missing_file_and_failed_test_are_problems(tmp_path: Path) -> None:
    bundle(tmp_path)
    (tmp_path / E2E).unlink()
    put(
        tmp_path,
        UNIT,
        junit([("aiops.tests.test_a", "test_x", "failed", "boom | x\ny"), REPORT_TEST]),
    )

    text, problems = report.render(green_runs(), tmp_path, NOW)

    assert f"brak pliku `{E2E}`" in problems
    assert "test niezaliczony: `aiops/tests/test_a.py::test_x`" in problems
    assert "KO1 Powtarzalny manifest: niespełnione" in problems
    assert "KO2 Odmowa połączenia: niespełnione" in problems
    assert "KO5 Raport testów: niespełnione" in problems
    assert "boom &#124; x" in text
    assert "boom &#124; x y" not in text
    assert "## Problemy" in text


def test_report_preserves_problem_order_and_header_count(tmp_path: Path) -> None:
    runs = green_runs()
    runs = replace(runs, e2e=replace(runs.e2e, branch="feature"))
    bundle(tmp_path)
    (tmp_path / ORDERS).unlink()
    download_error = "pobranie artefaktu `trivy-image-orders` z przebiegu Images 103: artifact expired"
    put(
        tmp_path,
        UNIT,
        junit([("aiops.tests.test_a", "test_x", "failed", "boom"), REPORT_TEST]),
    )
    put(
        tmp_path,
        FRONTEND,
        json.dumps(
            scan(
                "frontend",
                [
                    {
                        "Target": "frontend",
                        "Class": "os-pkgs",
                        "Vulnerabilities": [{"Severity": "HIGH"}],
                    }
                ],
            )
        ),
    )

    text, problems = report.render(runs, tmp_path, NOW, [download_error])

    assert problems == [
        "przebieg E2E 101 z gałęzi `feature`, nie z main",
        download_error,
        f"brak pliku `{ORDERS}`",
        "test niezaliczony: `aiops/tests/test_a.py::test_x`",
        "bramka Trivy: obraz frontend: znaleziska HIGH/CRITICAL: 1",
        "KO5 Raport testów: niespełnione",
        "W3 Skan obrazów: niespełnione",
    ]
    assert "- Wynik: niekompletny, problemy: 7 (sekcja [Problemy](#problemy))." in text


def test_trivy_gate_counts_high_critical_and_secrets(tmp_path: Path) -> None:
    bundle(tmp_path)
    put(
        tmp_path,
        FRONTEND,
        json.dumps(
            scan(
                "frontend",
                [
                    {
                        "Target": "frontend",
                        "Class": "os-pkgs",
                        "Vulnerabilities": [
                            {"Severity": level} for level in ("HIGH", "CRITICAL", "LOW")
                        ],
                        "Secrets": [{"Severity": "HIGH"}],
                    }
                ],
            )
        ),
    )
    put(
        tmp_path,
        CONFIG,
        json.dumps(
            scan(
                "deploy",
                [
                    {
                        "Target": "deploy/pod.yaml",
                        "Class": "config",
                        "Misconfigurations": [
                            {"Severity": "HIGH", "Status": "FAIL"},
                            {"Severity": "CRITICAL", "Status": "PASS"},
                        ],
                    }
                ],
            )
        ),
    )

    text, problems = report.render(green_runs(), tmp_path, NOW)

    assert "| 1 | 1 | 0 | 1 | 0 | 1 | czerwona |" in row(text, "frontend |")
    assert "bramka Trivy: obraz frontend: znaleziska HIGH/CRITICAL: 3" in problems
    assert "bramka Trivy: `deploy/`: znaleziska HIGH/CRITICAL: 1" in problems
    assert "W3 Skan obrazów: niespełnione" in problems


def test_trivy_scan_validation(tmp_path: Path) -> None:
    bundle(tmp_path)
    put(tmp_path, ORDERS, "{}")
    put(
        tmp_path,
        CONFIG,
        json.dumps(scan("deploy") | {"ArtifactType": "container_image"}),
    )

    text, problems = report.render(green_runs(), tmp_path, NOW)

    assert f"błąd odczytu `{ORDERS}`: not a Trivy container_image report" in problems
    assert f"błąd odczytu `{CONFIG}`: not a Trivy filesystem report" in problems
    assert row(text, "orders |").endswith("| brak wyników |")
    assert "| niespełnione |" in row(text, "W3 ")


@pytest.mark.parametrize(
    ("relative", "content"),
    [
        pytest.param(UNIT, "<testsuites><testsuite/></testsuites>", id="pusty-junit"),
        pytest.param(
            S1,
            junit([], {"AnomalyDetected": 177.1}),
            id="junit-tylko-wlasciwosci",
        ),
        pytest.param(DETECTION, "", id="pusta-ewaluacja"),
        pytest.param(
            DETECTION,
            "# Ewaluacja detekcji: przebieg e2e\n\n## Miary\n",
            id="ucieta-ewaluacja",
        ),
        pytest.param(ORDERS, json.dumps(scan("orders")), id="brak-results-trivy"),
        pytest.param(
            CONFIG, json.dumps(scan("deploy")), id="brak-results-konfiguracji"
        ),
        pytest.param(ORDERS, json.dumps(scan("orders", [])), id="puste-wyniki-trivy"),
        pytest.param(
            ORDERS,
            json.dumps(scan("orders") | {"Results": {}}),
            id="uciete-wyniki-trivy",
        ),
        pytest.param(
            ORDERS,
            json.dumps(scan("orders", [{"Target": "Python", "Class": "lang-pkgs"}])),
            id="brak-wyniku-os-pkgs",
        ),
        pytest.param(
            CONFIG,
            json.dumps(scan("deploy", [{"Target": "deploy", "Class": "secret"}])),
            id="brak-wyniku-config",
        ),
        pytest.param(
            ORDERS,
            json.dumps(scan("orders", [{"Class": "os-pkgs"}]) | {"Metadata": None}),
            id="brak-metadanych-obrazu",
        ),
        pytest.param(
            ORDERS,
            json.dumps(scan("orders", [{"Class": "os-pkgs"}]) | {"Trivy": {}}),
            id="brak-wersji-trivy",
        ),
    ],
)
def test_incomplete_artifact_is_not_evidence(
    tmp_path: Path, relative: str, content: str
) -> None:
    bundle(tmp_path)
    put(tmp_path, relative, content)

    text, problems = report.render(green_runs(), tmp_path, NOW)

    assert any(
        problem.startswith(f"błąd odczytu `{relative}`:") for problem in problems
    )
    assert "| niespełnione |" in row(text, "KO5 ")
    if relative in (ORDERS, CONFIG):
        assert "| niespełnione |" in row(text, "W3 ")


def test_runs_problems(tmp_path: Path) -> None:
    runs = green_runs()
    runs = replace(
        runs,
        e2e=replace(runs.e2e, conclusion="failure", branch="t28-e2e-proba"),
        ci=None,
    )

    text, problems = report.render(runs, bundle(tmp_path), NOW)

    assert "przebieg E2E 101: failure" in problems
    assert "przebieg E2E 101 z gałęzi `t28-e2e-proba`, nie z main" in problems
    assert "brak przebiegu CI (push) dla commitu abc1234" in problems
    assert "CI · unit: brak przebiegu" in row(text, "KO5 ")
    assert "| niespełnione |" in row(text, "KO5 ")


def test_ko4_requires_three_email_delays(tmp_path: Path) -> None:
    bundle(tmp_path)
    put(tmp_path, E2E, junit(e2e_cases(), {"PolicyDeniedConnections": 143.0}))

    text, problems = report.render(green_runs(), tmp_path, NOW)

    assert "IncidentConfirmed —" in row(text, "KO4 ")
    assert "| niespełnione |" in row(text, "KO4 ")
    assert "KO4 Alert: niespełnione" in problems


@pytest.mark.parametrize(
    ("module", "name", "outcome", "key"),
    [
        (NETWORK, "test_namespace_has_default_deny[aiops]", None, "W4"),
        (NETWORK, "test_intruder_to_unlisted_pod_is_denied[loadgen]", "skipped", "W4"),
        (RBAC, "test_permission_matrix[developer-create-pods/exec-shop]", None, "W1"),
        (RBAC, "test_permission_matrix[developer-list-pods-shop]", "skipped", "W1"),
        (PSA, "test_privileged_pod_is_rejected[intruder]", None, "W1"),
    ],
)
def test_required_variants_have_to_pass(
    tmp_path: Path, module: str, name: str, outcome: str | None, key: str
) -> None:
    bundle(tmp_path)
    cases = [case for case in e2e_cases() if case[:2] != (module, name)]
    if outcome is not None:
        cases.append((module, name, outcome, "Pominięto wariant"))
    put(tmp_path, E2E, junit(cases, E2E_DELAYS))

    text, _ = report.render(green_runs(), tmp_path, NOW)

    assert "| niespełnione |" in row(text, f"{key} ")


def test_selector_evidence_must_come_from_criterion_job(tmp_path: Path) -> None:
    bundle(tmp_path)
    put(tmp_path, UNIT, junit([("aiops.tests.test_a", "test_x", "passed", "")]))
    put(tmp_path, E2E, junit([*e2e_cases(), REPORT_TEST], E2E_DELAYS))

    text, problems = report.render(green_runs(), tmp_path, NOW)

    assert "| niespełnione |" in row(text, "KO5 ")
    assert "brak wyniku" in row(text, "KO5 ")
    assert "KO5 Raport testów: niespełnione" in problems


def test_demote_headings() -> None:
    assert report.demote("# A\n\n## B\ntekst #x\n") == "### A\n\n#### B\ntekst #x\n"


def test_criteria_links_point_to_existing_files(tmp_path: Path) -> None:
    text, _ = report.render(green_runs(), bundle(tmp_path), NOW)

    for link in re.findall(r"\]\((\.\./[^)#]+)(?:#[^)]*)?\)", text):
        assert (report.REPO_ROOT / "docs" / link).resolve().exists(), link


def test_report_anchors_resolve(tmp_path: Path) -> None:
    text, _ = report.render(green_runs(), bundle(tmp_path), NOW)

    assert set(re.findall(r"\]\(#([^)]+)\)", text)) <= slugs(text)
    for file, target in re.findall(r"\]\(\.\./docs/([^#)]+\.md)#([^)]+)\)", text):
        source = (report.REPO_ROOT / "docs" / file).read_text(encoding="utf-8")
        assert target in slugs(source), f"{file}#{target}"


def test_main_downloads_artifacts_of_e2e_commit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    reports = tmp_path / "reports"
    gh = FakeGh(bundle(tmp_path / "bundle"))
    put(reports, "ci/.report-artifacts", "scripts/report.py\n")
    put(reports, "ci/stale.txt", "stary")
    put(reports, "raport-testow.md", "stary")

    assert report.main(["--reports", str(reports)], gh=gh, now=NOW) == 0

    assert not (reports / "ci/stale.txt").exists()
    assert (reports / "ci/.report-artifacts").is_file()
    path = reports / "raport-testow.md"
    assert "E2E: [przebieg 101]" in path.read_text(encoding="utf-8")
    assert capsys.readouterr().out == f"{path}\n"
    repo = ["-R", "l3x1cn/secure-k8s-aiops"]
    run_fields = "databaseId,workflowName,headSha,headBranch,event,status,conclusion,url,createdAt,attempt,jobs"
    list_fields = ["--limit", "1", "--json", "databaseId"]
    assert gh.calls == [
        [
            "run",
            "list",
            *repo,
            "--workflow",
            "e2e.yml",
            "--branch",
            "main",
            "--status",
            "success",
            *list_fields,
        ],
        ["run", "view", "101", *repo, "--json", run_fields],
        [
            "run",
            "list",
            *repo,
            "--workflow",
            "ci.yml",
            "--commit",
            COMMIT,
            "--event",
            "push",
            *list_fields,
        ],
        ["run", "view", "102", *repo, "--json", run_fields],
        [
            "run",
            "list",
            *repo,
            "--workflow",
            "images.yml",
            "--commit",
            COMMIT,
            "--event",
            "push",
            *list_fields,
        ],
        ["run", "view", "103", *repo, "--json", run_fields],
        *[
            [
                "run",
                "download",
                run,
                *repo,
                "-n",
                artifact,
                "-D",
                str(reports / "ci" / artifact),
            ]
            for run, artifact in (
                ("101", "e2e-reports"),
                ("102", "unit-reports"),
                ("102", "trivy-config"),
                ("103", "trivy-image-frontend"),
                ("103", "trivy-image-orders"),
            )
        ],
    ]


def test_main_refuses_foreign_ci_directory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    put(tmp_path, "ci/obcy.txt", "obcy")
    put(tmp_path, "raport-testow.md", "stary")
    gh = FakeGh(tmp_path)

    assert report.main(["--reports", str(tmp_path)], gh=gh, now=NOW) == 1
    assert "refusing to replace" in capsys.readouterr().err
    assert not (tmp_path / "raport-testow.md").exists()
    assert (tmp_path / "ci/obcy.txt").read_text(encoding="utf-8") == "obcy"
    assert gh.calls == []


@pytest.mark.parametrize(
    ("case", "message"),
    [
        ("no-green-run", "no successful E2E run on main"),
        ("other-workflow", "run 5 is CI, not E2E"),
        ("in-progress", "run 5 is in_progress, wait until it completes"),
    ],
    ids=["no-green-run", "other-workflow", "in-progress"],
)
def test_main_fatal_errors_write_no_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: str, message: str
) -> None:
    put(tmp_path, "raport-testow.md", "stary")
    runs = green_runs()
    args = ["--reports", str(tmp_path)]
    if case != "no-green-run":
        args += ["--e2e-run", "5"]
        runs = replace(
            runs,
            e2e=replace(
                runs.e2e,
                id=5,
                workflow="CI" if case == "other-workflow" else "E2E",
                status="in_progress" if case == "in-progress" else "completed",
            ),
        )
    gh = FakeGh(tmp_path, runs, no_green_run=case == "no-green-run")

    assert report.main(args, gh=gh, now=NOW) == 1
    assert message in capsys.readouterr().err
    assert not (tmp_path / "raport-testow.md").exists()


def test_main_incomplete_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    reports = tmp_path / "reports"
    gh = FakeGh(
        bundle(tmp_path / "bundle"),
        replace(green_runs(), ci=None),
        fail_after_copy="trivy-image-orders",
    )

    assert report.main(["--reports", str(reports)], gh=gh, now=NOW) == 1

    text = (reports / "raport-testow.md").read_text(encoding="utf-8")
    assert "brak przebiegu CI (push) dla commitu abc1234" in text
    assert (
        "pobranie artefaktu `trivy-image-orders` z przebiegu Images 103: no artifact matches"
        in text
    )
    assert f"brak pliku `{ORDERS}`" in text
    assert not (reports / "ci/trivy-image-orders").exists()
    assert "report incomplete: " in capsys.readouterr().err


def test_e2e_run_from_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    gh = FakeGh(bundle(tmp_path / "bundle"))
    args = ["--reports", str(tmp_path / "reports")]
    monkeypatch.setenv("E2E_RUN", "101")

    assert report.main(args, gh=gh, now=NOW) == 0
    assert gh.calls[0][:3] == ["run", "view", "101"]
    assert all("e2e.yml" not in call for call in gh.calls)

    monkeypatch.setenv("E2E_RUN", "12;echo x")
    with pytest.raises(SystemExit) as exc:
        report.main(args, gh=gh, now=NOW)
    assert exc.value.code == 2
    assert "expected a run ID (digits), got '12;echo x'" in capsys.readouterr().err
