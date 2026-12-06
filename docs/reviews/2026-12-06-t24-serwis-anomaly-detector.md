Review scope: changes since 7c6900f (32 files)

Findings: 4 (0 CRITICAL, 0 HIGH, 1 MEDIUM, 3 LOW)

# Code review: T24, serwis anomaly-detector i alert AnomalyDetected

Gałąź `t24-serwis-anomaly-detector`, zakres `7c6900f..HEAD`, dostarczone z `docs/plans/2026-12-06-t24-anomaly-detector.md`. Skany sekretów nie znalazły sekretów, a ruff (check i format) nie zgłasza uwag dla 13 zmienionych plików Pythona.

### [MEDIUM] SEC-001: A forged Loki event line crashes the detector and blinds ML detection for each warm-up
**Status:** ✅ Fixed (2026-12-06)


**ID:** SEC-001
**Location:** `aiops/src/aiops/detector.py:289`
**Category:** Security
**OWASP:** A10:2025
**CWE:** CWE-674
**Effort:** easy

**Problem:**
`_event()` catches only `ValueError` around `json.loads(entry.line)`. A line of about 20 KB made of 10,000 nested arrays makes `json.loads` raise `RecursionError`, which is a `RuntimeError`, not a `ValueError`. The auditor reproduced it in the repo's `.venv` (Python 3.13.16) by calling `DetectorService._log_anomaly` with such a line. Nothing catches the exception on the way up (the list comprehension in `_log_anomaly`, `step()`, the loop in `main()`), so the process exits and kubelet restarts it, which starts a new `TRAIN_WINDOW` warm-up (30m in the Deployment). This breaks the documented contract (`docs/architektura.md`: „niepoprawna linia staje się `msg`”) and the plan's rule that a bad line must not interrupt the loop. `test_malformed_event_line_keeps_analysis` covers only the input `not json`. The crash was reproduced in process, not end to end through Loki.

**Impact:**
`docs/bezpieczenstwo.md` (R1) accepts that a pod in `intruder`, `monitoring` or `kube-system` can push forged entries to Loki without authentication. R1 accepts forged entries, not loss of ML detection. Such a pod can keep a stream matching the detector's events query (`job="loki.source.kubernetes_events"`, `namespace="shop"`, `type="Warning"`, `name="orders-…"`) with a deeply nested line. At the next orders anomaly the detector sets `aiops_anomaly=1`, asks Loki for events and crashes. Its series go stale before `for: 1m` is met, so `AnomalyDetected` does not fire, and the model stays unready for 30 minutes. `PodRestarts` covers only shop `frontend|orders`, so nothing alerts on the restart (see SEC-003). [INFERENCE: the stream labels satisfy the filters whatever `| json` does with the line, and `values/loki.yaml` does not lower Loki's default line limit.]

**Remediation:**
Treat Loki lines as untrusted input: cap the line length before parsing, catch `RecursionError` as well as `ValueError`, keep only scalar field values, and add the 10,000-deep array line to `test_malformed_event_line_keeps_analysis`.

```python
# Before
try:
    event = json.loads(entry.line)
except ValueError:
    event = None

# After
MAX_EVENT_LINE = 16 * 1024


def _scalar(value: object) -> object:
    return (
        value if value is None or isinstance(value, (str, int, float, bool)) else None
    )


def _event(entry: LogEntry) -> dict[str, object]:
    event: object = None
    if len(entry.line) <= MAX_EVENT_LINE:
        try:
            event = json.loads(entry.line)
        except (ValueError, RecursionError):
            event = None
    if not isinstance(event, dict):
        event = {"msg": entry.line[:MAX_EVENT_LINE]}
    return {
        "ts": entry.timestamp.isoformat(),
        **{key: _scalar(event.get(key)) for key in EVENT_FIELDS},
    }
```

---

### [LOW] SEC-002: honorLabels lets a compromised detector forge any job's or namespace's metrics
**Status:** ✅ Fixed (2026-12-06)


**ID:** SEC-002
**Location:** `deploy/base/anomaly-detector/servicemonitor.yaml:18`
**Category:** Security
**OWASP:** A08:2025
**CWE:** CWE-345
**Effort:** trivial

**Problem:**
With `honorLabels: true`, labels in the scraped data win over the labels Prometheus attaches to the target (`namespace`, `job`, `instance`, `pod`, `service`). `deploy/observability/values/kube-prometheus-stack.yaml` sets neither `enforcedNamespaceLabel` nor `overrideHonorLabels`, and the ServiceMonitor has no `metricRelabelings`. Anything the detector exposes is therefore stored under whatever label set it claims. The setting was added only to keep the `service` label of `aiops_*` metrics, as issue #24 requires; its integrity side effect is not in the threat model (R1 covers Loki only).

**Impact:**
Code running in the detector (for example through a malicious dependency, threat Z5) could expose series such as `kube_pod_container_status_restarts_total{namespace="shop",container="orders"}` or `hubble_drop_total` with chosen labels. They feed the `service:*` recording rules and could trigger false `PodRestarts`, `PolicyDeniedConnections` or `HighCPU` alerts or poison the features the model reads. LOW because the detector must already be compromised. The challenger confirmed the finding at LOW.

**Remediation:**
Keep `honorLabels: true` but let the scrape keep only the detector's own metric names.

```yaml
endpoints:
  - port: http
    path: /metrics
    honorLabels: true
    metricRelabelings:
      - sourceLabels: [__name__]
        regex: aiops_.*
        action: keep
```

Note: `aiops_scoring_errors_total` also matches `aiops_.*`, but `up` and the scrape's own series are produced by Prometheus, not by this filter.

---

### [LOW] SEC-003: Nothing alerts when the ML detector stops evaluating
**Status:** ✅ Fixed (2026-12-06)


**ID:** SEC-003
**Location:** `deploy/observability/ml-alert-rules.yaml:19`
**Category:** Security
**OWASP:** A09:2025
**CWE:** CWE-778
**Effort:** easy

**Problem:**
The `ml-anomaly` group has only `AnomalyDetected`, and its freshness clause correctly keeps it from firing while the detector is down. Nothing alerts when the detector restarts and spends `TRAIN_WINDOW` (30 min) with `aiops_model_ready=0`, when every step fails (`step()` counts the error and resets the flags to 0), or when training keeps failing. `PodRestarts` covers only shop `frontend|orders` (`recording-rules.yaml`), and the chart's `TargetDown` needs 10 minutes of downtime, while a restart takes seconds. The only signals are dashboard panels. The challenger confirmed the finding: the gap is silent loss of scoring, not absence of all outage alerts.

**Impact:**
If the detector is crashed (SEC-001), OOM-killed at its 512Mi limit or loses its network path to Prometheus, ML detection is off for 30 minutes or longer and no e-mail is sent. An attack that only the ML path would catch goes unnoticed during that time.

**Remediation:**
Add health alerts to the `ml-anomaly` group: detector restart, evaluation going stale after the model was ready, the model not becoming ready well past `TRAIN_WINDOW`, and a sustained rise in scoring errors. Adding alerts changes the contract in `docs/architektura.md` (Alerty), so the owner should decide the set.

```yaml
- alert: AnomalyDetectorStale
  expr: max(aiops_model_ready) == 1 and on () (time() - max(aiops_last_evaluation_timestamp_seconds) > 120)
  for: 2m
  labels: {severity: warning}
- alert: AnomalyDetectorRestarted
  expr: increase(kube_pod_container_status_restarts_total{namespace="aiops", container="anomaly-detector"}[10m]) > 0
  labels: {severity: warning}
- alert: AnomalyDetectorNotReady
  expr: min(aiops_model_ready) == 0
  for: 45m
  labels: {severity: warning}
```

---

### [LOW] MAINT-001: HELP text of aiops_last_evaluation_timestamp_seconds says both services were evaluated
**Status:** ✅ Fixed (2026-12-06)


**ID:** MAINT-001
**Location:** `aiops/src/aiops/detector.py:123`
**Category:** Maintainability
**Effort:** trivial

**Problem:**
The HELP text (lines 123-124) says the timestamp marks the last step „w którym wyniki obu usług zostały ocenione”. The code sets it as soon as at least one service with a model has been scored (`evaluated = True`, lines 201-205), and `docs/architektura.md` („Detektor (T24)”) describes the code correctly („jeśli oceniono co najmniej jedną usługę”). For example, while training of `orders` keeps failing (`test_service_without_enough_warmup_rows_waits`), the timestamp still updates every 30 s although `orders` has never been scored.

**Impact:**
The text shown in `/metrics` and in Grafana's metric browser is wrong while one service is untrained. The alert is not affected, because an untrained service's `aiops_anomaly` stays 0. The documentation auditor's DOC-001 and the quality auditor's finding describe this same defect.

**Remediation:**
Align the HELP text with the contract and the code.

```python
# Before
"Czas (unix, s) ostatniego kroku, w którym wyniki obu usług zostały"

"ocenione na świeżych cechach; 0 przed pierwszą oceną"

# After
"Czas (unix, s) ostatniego kroku, w którym detektor ocenił co najmniej "
"jedną usługę na świeżych cechach; 0 przed pierwszą oceną"
```

---

## Verification Summary

**Method:** Cross-domain correlation and adversarial review (Cross-Verifier + Challenger)

| Metric | Count |
|--------|-------|
| Findings verified | 4 |
| False positives removed | 1 |
| Severity adjustments | 0 |
| Cross-analysis findings | 0 |

### Checks
- secret scan: ran (trufflehog 3.100.0 git and filesystem, gitleaks 8.30.1 git; 34 files incl. 2 review artifacts, 10 commits)
- SAST: ran (ruff flake8-bandit S rules, 13 files; hadolint, 1 file; zizmor, 1 file; trivy config on the local overlay rendered from 9 changed deploy files); unavailable (semgrep not installed; bandit not installed)
- dependency scan: ran (trivy fs on uv.lock and uv lock --check, 2 files; trivy image on the locally built anomaly-detector:dev, not confirmed to match HEAD; trivy DB from 2026-12-05, not updated); unavailable (pip-audit not installed)
- linters: ran (ruff, 13 files)
- docs drift: ran

### Cross-Analysis (Security <-> Quality)
- Nothing alerts when the ML detector stops evaluating (SEC-003) correlates with the misleading HELP text (MAINT-001): partial loss of detection can look like healthy operation, because the global timestamp is refreshed when only `frontend` has a trained model. The HELP text does not change alert evaluation; fixing it and adding health alerts are separate changes.
- Composite kept as a plain bullet: „Evaluation timestamp HELP misstates the metric’s service coverage” (bases: MAINT-001 and DOC-001). DOC-001 is a duplicate removed by the challenger, so fewer than two bases remain.
- Coverage gaps: the cluster test checks readiness after warm-up but not operator notification when one model is ready or evaluation stops; `aiops/tests/test_detector.py` checks ordinary malformed Loki input but not whether a parser failure during enrichment interrupts subsequent scoring (see SEC-001); the `service` label test does not check that Prometheus keeps authoritative target identity (see SEC-002).

### Challenged Findings
- DOC-001 (HELP text of `aiops_last_evaluation_timestamp_seconds` vs. the contract, MEDIUM, needs-decision) — duplicate of MAINT-001; the documented contract and the implementation agree and only the exported HELP text is wrong, so one LOW finding remains.

### Rejected by auditors (self-falsification)
- opentelemetry-api 1.45.1 CVE-2026-126360 (ReDoS, fixed in 1.45.2) in the anomaly-detector image — not reachable in the detector (wsgiref server, no OpenTelemetry request handling); the version was already pinned in `uv.lock` before this change and also ships in frontend and orders; worth upgrading repo-wide with `uv lock --upgrade-package opentelemetry-api`.
- KSV-0125 image from untrusted registry — the same hit appears on all 7 Deployments; the registry is the project's own GHCR and the gate blocks only HIGH and CRITICAL.
- Detector egress to Loki :3100 allows pushing forged logs — accepted risk R1 (`docs/bezpieczenstwo.md`), policy predates this diff (T12).
- Forged Warning events copied into the analysis log (log injection) — `JsonFormatter` writes values with `json.dumps`; the crash path is SEC-001.
- /metrics and /healthz unauthenticated on all interfaces, no thread cap — ingress admits only Prometheus, like every other service.
- LogQL injection in `events_query` — the service name comes from the constant `SERVICES`.
- Full Prometheus/Loki error bodies in ERROR logs (CWE-209) — trusted components, logged internally.
- Deeply nested event values breaking `json.dumps` in `JsonFormatter` — disproved; only the parse side fails (SEC-001).
- ruff S603/S607/S105/S104 in tests — constant list arguments, a variable name, a pre-existing command.
- Unpinned `apt-get upgrade` and untagged base image reference — copied from `chaos/Dockerfile`, documented in its comment.
- SCORING_HISTORY and MIN_WINDOW tables repeat the `make_detector` dispatch (OCP) — prescribed by the plan, and tests parametrized over `DETECTORS` catch a missing entry.
- aiops depends on observability, which imports fastapi — deliberate, recorded in the plan.
- LokiClient copies PrometheusClient's structure — duplication by line count is not a finding.
- `_CONTRACT_KEYS` repeats the keys of the entry dict — both match today.
- Static /healthz liveness probe does not track loop progress — prescribed by the plan; every I/O operation has a timeout and the freshness clause prevents stale flags from firing.
- A second analysis line after a brief fetch failure during an anomaly — the contract is one line per 0 to 1 flag change, and a failed fetch publishes flag 0.
- `_event` and `RecursionError` from deeply nested JSON (quality auditor, LOW) — superseded by SEC-001, which reproduced the crash.
- `detector_container` raises `KeyError` when the container is waiting — the test still fails; only the message is worse.
- IncidentConfirmed condition lacks `max by (service)` and the freshness clause — T25's alert, not touched here.
- Charter diagram shows `IsolationForest` — „Wstępny diagram”; the change is recorded in `docs/detekcja.md`.
- Backlog still marks T24 „do zrobienia” — dated snapshot, GitHub Issues are the source of truth.
- Repository tree comments, README `aiops/tests` summary and the ServiceMonitor sentence omit T24 — these lists are not complete.
- Frontend analysis values (z 6.71 and 6.40) cannot be checked statically — they need the Loki query within the 72 h retention.
- `breakdown_seconds` in `docs/detekcja.md:150` flagged by the docs drift pre-pass — a field of the proof report under `reports/`, which git ignores; the document says so.

### Doctrine-gap candidates
- R1 does not tell Loki consumers to treat lines as attacker-controlled — a standard would make SEC-001 reviewable.
- No rule that `honorLabels` comes with a metric-name allowlist.
- Cluster tests import private helpers from production modules (`tests/observability/test_anomaly_detector.py` imports `aiops.detector._event` and `aiops.loki._log_entries`); no project rule covers private names across modules.

### Out of scope (scope check)
None.
