Review scope: changes since 344b63b (10 files)

Findings: 9 (0 CRITICAL, 0 HIGH, 4 MEDIUM, 5 LOW)

# Code review: T22 · Dashboardy Grafana (Platforma, Bezpieczeństwo, AIOps)

Changes on branch `t22-dashboardy-grafana` in `344b63b..HEAD`, delivered from `docs/plans/2026-12-04-t22-dashboardy-grafana.md`. Overall health: good; no CRITICAL or HIGH findings. Excluded review artifact: 1 (the QA plan under `docs/testing/`).

## Issues

### [MEDIUM] MAINT-002: Two panel-query tests depend on `test_three_dashboards_are_provisioned` for the provisioning wait
**Status:** ✅ Fixed (2026-12-05)

**ID:** MAINT-002
**Location:** `tests/observability/test_dashboards.py:221-258`
**Category:** Maintainability
**Effort:** easy

**Problem:**
Only `test_three_dashboards_are_provisioned` waits (up to `SEARCH_WAIT_SECONDS`) for the Grafana sidecar to load the ConfigMaps. `test_every_panel_query_runs_without_error[*]` (lines 231-239) and `test_platform_panels_have_data` (lines 242-258) call `panel_targets`, which asserts `status == 200` on the very first `GET /api/dashboards/uid/<uid>` (line 161), with no wait. They pass after `make up` only because pytest runs the module in definition order. A subset run right after `make deploy` (for example `-k platform_panels_have_data`, or the `-k 'every_panel_query and platforma'` form used in the plan's verification step 3) fails at once with 404 "Dashboard not found". This contradicts the documented "do 3 min po make up" (`README.md:79`, `docs/architektura.md:336`) and the python-developer tdd-workflow rule that tests must not depend on other tests.

**Impact:**
Order-dependent tests: running a selected test right after a deploy fails falsely, and reordering tests silently breaks the guarantee.

**Remediation:**
Move the wait into a module-scoped fixture and have all three tests request it.

```python
# Before
def test_three_dashboards_are_provisioned(auth: GrafanaAuth) -> None:
    deadline = time.monotonic() + SEARCH_WAIT_SECONDS
    found = search(auth)
    while found.keys() != DASHBOARDS.keys() and time.monotonic() < deadline:
        time.sleep(5)
        found = search(auth)

    assert found == DASHBOARDS


# After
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
```

---

### [MEDIUM] DOC-001: Caveat about increase/rate on a new counter series is narrower than what the dashboard does
**Status:** ⚠️ Partially Fixed (2026-12-05)
**Verification:** advisory — tool: Grep pierwsze zdarzenie|pierwszego zdarzenia → empty (pass); tool: Grep sprzed pierwszego scrape'u → 2 matches where the plan expected 3 (fail: docs/architektura.md:338 reads „sprzed jej pierwszego scrape'u”, as decided); tool: Read docs/architektura.md:331 (soft, pass); tool: Read docs/architektura.md:338 (soft, pass); jq -r .description bezpieczenstwo.json (pass); make lint (pass)

**ID:** DOC-001
**Location:** `docs/architektura.md:331`
**Category:** Documentation
**Drift-class:** decision
**Fix-policy:** needs-decision
**Effort:** easy
**Decision:** A — In `docs/architektura.md:331` replace the whole bullet with "- Sumy w zakresie czasu (`increase(…[$__range])`) i panele z `rate` nie liczą zdarzeń sprzed pierwszego scrape'u nowej serii licznika (scrape co 15 s; np. odrzuceń nowej pary źródło–cel albo odpowiedzi 403 z nową kombinacją etykiet), z tego samego powodu co `service:policy_drops:rate1m` w sekcji „Kontrakt metryk i logów”.", in the `description` value at `deploy/observability/dashboards/bezpieczenstwo.json:4` replace the sentence "Sumy w zakresie pomijają pierwsze zdarzenie nowej serii." with "Sumy w zakresie i tempa nie liczą zdarzeń sprzed pierwszego scrape'u nowej serii licznika.", and at the end of `docs/architektura.md:338` replace "(`kubectl apply --dry-run=server`):" with "(`kubectl apply --dry-run=server`). Licznik „Odrzucenia przy obsłudze żądania (403)” pokazuje na zrzucie 7 z tych 10, bo seria `apiserver_request_total` tych odrzuceń powstała przy pierwszym z nich, a odrzucenia sprzed jej pierwszego scrape'u nie są liczone (punkt o sumach w zakresie czasu wyżej):", leaving `docs/architektura.md:244`, the screenshot `docs/img/grafana-bezpieczenstwo.png` and the historical plan `docs/plans/2026-12-04-t22-dashboardy-grafana.md` unchanged. [user, 2026-12-05]
**Verification-plan:** tool: Grep pattern=pierwsze zdarzenie|pierwszego zdarzenia path=docs/architektura.md;deploy/observability/dashboards;README.md → (empty); tool: Grep pattern=sprzed pierwszego scrape'u path=docs/architektura.md;deploy/observability/dashboards → exactly three matches: docs/architektura.md lines 331 and 338 and bezpieczenstwo.json line 4; tool: Read path=docs/architektura.md:331 → the excerpt says range sums and rate panels do not count events before the first scrape of a new counter series and names section „Kontrakt metryk i logów” (soft); tool: Read path=docs/architektura.md:338 → the excerpt says 10 Pod Security rejections were made and that „Odrzucenia przy obsłudze żądania (403)” shows 7 of them because the series was created with the first one (soft); jq -r .description deploy/observability/dashboards/bezpieczenstwo.json → one line of text containing nie liczą zdarzeń sprzed pierwszego scrape'u nowej serii licznika and no parse error; make lint → the output contains All checks passed! and already formatted and no Would reformat
**Decision-pin:** block=9879cb74223209dc05cac44f6e030bcaf24a28c0a60383bad3b361d18fd890d2 | docs/architektura.md=3eec03e43a380182c37c7a4b88a12809c0347c3a:edit | deploy/observability/dashboards/bezpieczenstwo.json=78ec11d45c807c9b3cc6d1efe3b213efbb201659:edit | docs/img/grafana-bezpieczenstwo.png=7f5d54f89a5d4acd4d55767121b5cd719700189e:ref | docs/plans/2026-12-04-t22-dashboardy-grafana.md=6196d80b481a2b0ec7994d32dd84b884cb6a7f79:ref
**Dispatch:** attempt 1 dispatched 2026-12-05

**Problem:**
Line 331 says that range sums and `rate` panels skip "the first event of a new counter series". `increase()` starts from the first scraped sample, so every increment before that first scrape is lost (scrape interval 15 s). The older contract text at `docs/architektura.md:244` describes this correctly. The same narrower caveat is in the dashboard description (`deploy/observability/dashboards/bezpieczenstwo.json:4`). The section's own evidence shows the gap: line 338 says 10 Pod Security rejections were made, while `docs/img/grafana-bezpieczenstwo.png` shows 7 in "Odrzucenia przy obsłudze żądania (403)" because that series was created during the burst.

**Impact:**
A reader who repeats the demo (10 rejections, dashboard shows 7) will think the dashboard or the documentation is wrong; on a security dashboard the size of the undercount for new source–destination pairs matters.

**Remediation:**
Reword line 331 to say that events before the first scrape of a new counter series are not counted (point to line 244 instead of restating it), update `bezpieczenstwo.json:4` the same way, and note at line 338 that the stat in the screenshot shows 7 of the 10 rejections and why.

---

### [MEDIUM] DOC-002: The scrape gate hides every value of the four security counters, not only zero
**Status:** ✅ Fixed (2026-12-05)
**Verification:** advisory — grep -n 'zamiast zera' → empty (pass); grep -noE expr prefix → lines 43, 72, 90, 119 (pass); grep -noE scrape gate → lines 43, 72, 90, 119 (pass); tool: Read docs/architektura.md:328-330 (soft, pass)

**ID:** DOC-002
**Location:** `docs/architektura.md:330`
**Category:** Documentation
**Drift-class:** decision
**Fix-policy:** needs-decision
**Effort:** easy
**Decision:** A — In `docs/architektura.md:330` replace the bullet „- Cztery liczniki Bezpieczeństwa mogą pokazać zero tylko przy działającym scrape na końcu zakresu. Jeśli Prometheus nie pobiera wtedy metryk z odpowiedniego źródła (`hubble-metrics` dla odrzuceń Hubble, `apiserver` dla odpowiedzi 403), licznik pokazuje „No data” zamiast zera.” with „- Cztery liczniki Bezpieczeństwa zależą od scrape'u źródła na końcu zakresu: `hubble-metrics` dla odrzuceń Hubble, `apiserver` dla odpowiedzi 403. Jeśli Prometheus nie ma wtedy celu tego zadania lub któryś z jego celów jest niedostępny (np. agent Cilium na jednym z trzech węzłów), licznik pokazuje „No data”, nawet gdy w zakresie zapisano zdarzenia, więc „No data” nie oznacza zera. Przy działającym scrape i braku zdarzeń pokazuje 0.”, changing no other line and no dashboard JSON. [user, 2026-12-05]
**Verification-plan:** grep -n 'zamiast zera' docs/architektura.md → (empty); grep -noE '"expr": "\(round\(sum\(increase\(' deploy/observability/dashboards/bezpieczenstwo.json → exactly four lines, prefixed 43:, 72:, 90: and 119:; grep -noE '\) or vector\(0\)\) and \(min\(up\{job=\\"(hubble-metrics|apiserver)\\"\}\) == 1\)' deploy/observability/dashboards/bezpieczenstwo.json → exactly four lines, prefixed 43:, 72:, 90: and 119:; tool: Read path=docs/architektura.md:328-330 → the excerpt states for „Pody nie Ready” and for the four counters the same rule: „No data” when a target of the scrape job is missing or unavailable, and 0 only with a working scrape (soft)
**Decision-pin:** block=e888aa71a756240e0af55e12f6b156f1edcc00531132ce74e9ed114926d3d0ef | docs/architektura.md=53c0774b8d126fcf25bb3864512e7987a522697c:edit
**Dispatch:** attempt 1 dispatched 2026-12-05

**Problem:**
Line 330 says that when Prometheus does not scrape the source, the counter shows "No data" instead of zero. In the queries (`deploy/observability/dashboards/bezpieczenstwo.json:43,72,90,119`) `and (min(up{job=...}) == 1)` applies to the whole expression, so when the gate fails a non-zero count (for example the 1113 drops in the screenshot) also becomes "No data". `hubble-metrics` has one target per node (3 nodes), so one Cilium agent down at the end of the range hides drops recorded by the other two.

**Impact:**
An operator who reads "No data" as "would have been zero" may miss real `POLICY_DENIED` drops or 403 responses.

**Remediation:**
Decide, then change docs or code: (a) keep the code and reword line 330 to say that a value (also 0) is shown only when every target of the job has `up` = 1 and otherwise "No data" is shown even if events were recorded; or (b) gate only the zero: `round(sum(increase(...[$__range]))) or (vector(0) and on() (min(up{job="..."}) == 1))`, after which line 330 is correct as written.

---

### [MEDIUM] COMP-001: Platforma reports zero unready pods when readiness telemetry is unavailable
**Status:** ✅ Fixed (2026-12-05)
**Verification:** advisory — fixer self-report (promtool 6 cases: healthy, failed, missing and mixed scrape; live Prometheus job check; ruff); orchestrator: make deploy then test_dashboards.py 5 passed

**ID:** COMP-001
**Location:** `deploy/observability/dashboards/platforma.json:62`
**Category:** Composite
**Effort:** easy
**Composed-of:** SEC-001, MAINT-001
**Origin:** review

**Problem:**
The unconditional `or vector(0)` of "Pody nie Ready" collapses two states into one result: no unready pods and no pod metrics to evaluate. The panel's data assertion in `test_platform_panels_have_data` accepts any finite value, so it also accepts the synthetic zero without verifying that readiness was observed.

**Impact:**
Operators can see a green readiness stat while monitoring is blind, and the test will not flag it.

**Remediation:**
Gate the entire `(count(...) or vector(0))` expression on a healthy `kube-state-metrics` scrape (zero is kept when the source is healthy and no pods match; "No data" when the scrape is down or absent), as the Bezpieczeństwo counters already do, and extend `docs/architektura.md:328-330` to cover the stat.

---

### [LOW] SEC-001: "Pody nie Ready" shows a green 0 when kube-state-metrics stops reporting
**Status:** ✅ Fixed (2026-12-05)
**Verification:** advisory — fixer self-report (promtool 6 cases; live Prometheus job check); orchestrator: test_dashboards.py 5 passed

**ID:** SEC-001
**Part-of:** COMP-001
**Location:** `deploy/observability/dashboards/platforma.json:62`
**Category:** Security
**OWASP:** A09:2025
**CWE:** CWE-754
**Effort:** trivial

**Problem:**
The query ends in `count(...) or vector(0)` with no scrape check; the thresholds turn the stat green below 1 (lines 66-72). If the kube-state-metrics scrape fails, `kube_pod_info` and related series go stale, `count()` returns nothing and `or vector(0)` shows 0 on green. The same change gated the four Bezpieczeństwo counters (`bezpieczenstwo.json:43,72,90,119`; `docs/architektura.md:330`) but not this panel.

**Impact:**
A clean failed-pod count while workloads are failing and the metrics source is down; partly mitigated by the neighbouring "Pody Ready" showing "No data" and the chart's TargetDown alert.

**Remediation:**

```json
// Before
"expr": "count((kube_pod_info{...} unless on (namespace, pod) (...)) unless on (namespace, pod) (...)) or vector(0)"

// After
"expr": "(count((kube_pod_info{...} unless on (namespace, pod) (...)) unless on (namespace, pod) (...)) or vector(0)) and (min(up{job=\"kube-state-metrics\"}) == 1)"
```

---

### [LOW] MAINT-001: "Pody nie Ready" fallback zero also passes the Platforma data test
**Status:** ✅ Fixed (2026-12-05)
**Verification:** advisory — fixer self-report (no test-side change needed, `has_data` rejects the empty result); orchestrator: test_dashboards.py 5 passed

**ID:** MAINT-001
**Part-of:** COMP-001
**Location:** `deploy/observability/dashboards/platforma.json:62`
**Category:** Maintainability
**Effort:** trivial

**Problem:**
Same defect as SEC-001 seen from the test side: because of `or vector(0)`, `has_data` in `test_platform_panels_have_data` (`tests/observability/test_dashboards.py:211-218,242-258`) always passes this panel (`finite_series` gives `{""}`), so a broken selector would show a silent 0 that no test catches. Severity lowered from MEDIUM by the challenger: the misleading result is limited to one stat.

**Impact:**
Within the delivery the Bezpieczeństwo counters fail loudly when their source is lost while this stat stays green.

**Remediation:**
Apply the gate from SEC-001; then the stat returns no data when the source is lost and the test sees it.

---

### [LOW] MAINT-003: "Stan aiops_anomaly" shows "Data does not have a time field" instead of "No data" before T24
**Status:** ✅ Fixed (2026-12-05)

**ID:** MAINT-003
**Location:** `deploy/observability/dashboards/aiops.json:96-121`
**Category:** Maintainability
**Effort:** easy

**Problem:**
The state-timeline panel shows a missing-time-field diagnostic for the expected pre-T24 empty result (`docs/img/grafana-aiops.png`; QA-001 in the QA report). The four other `aiops_*` panels show "No data", and `docs/architektura.md:333` and the delivery's screenshot check expect "No data". Deferring detector data was approved; presenting that normal empty state as a broken panel was not.

**Impact:**
The message reads like a broken query instead of an empty state.

**Remediation:**
Make an empty result render as "No data" in this panel, or amend `docs/architektura.md:333` to name the text the panel shows.

---

### [LOW] SEC-002: Grafana admin Basic auth is sent through the default urllib opener, which honours proxy environment variables
**Status:** ✅ Fixed (2026-12-05)

**ID:** SEC-002
**Location:** `tests/observability/test_dashboards.py:136-139` (was: `tests/observability/test_dashboards.py:30,136-139`)
**Category:** Security
**CWE:** CWE-522
**Effort:** easy

**Problem:**
The test sends the real admin `Authorization` header with `urllib.request.urlopen` to `http://localhost:3000`. An inherited `http_proxy` without a `localhost` exclusion can route the header (and the admin credentials) to the proxy; `add_unredirected_header` prevents forwarding on redirects only, not proxy routing.

**Impact:**
Admin credentials of the local Grafana could reach an environment proxy; low likelihood (the repository's `test_logs.py` has the same pattern).

**Remediation:**
Build an opener with `urllib.request.ProxyHandler({})` for this client and use it for all requests.

---

### [LOW] DOC-003: Documentation describes dashed threshold lines without saying they are off-axis under normal load
**Status:** ⚠️ Partially Fixed (2026-12-05)
**Verification:** advisory — git grep Przerywane linie… → empty (pass); git grep progów alertów… → empty (pass); git grep axisSoftMax|axisSoftMin|max → empty (pass); tool: Read docs/architektura.md:322 (soft, pass); tool: Read platforma.json:4 (soft, pass); json.tool platforma.json (pass); make deploy → configmap/dashboard-platforma unchanged where the plan expected configured (fail: the fixer had already applied the change); curl+jq dashboard description → ends with the expected sentence (pass)

**ID:** DOC-003
**Location:** `docs/architektura.md:322`
**Category:** Documentation
**Drift-class:** decision
**Fix-policy:** needs-decision
**Effort:** easy
**Decision:** B — Leave the panels' y axes auto-scaled and qualify the two texts that describe the dashed threshold lines: in `docs/architektura.md:322` replace the cell ending `z przerywanymi liniami progów alertów dla CPU, pamięci, 5xx i p95 |` with `z przerywanymi liniami progów alertów dla CPU, pamięci, 5xx i p95, widocznymi tylko wtedy, gdy seria zbliży się do progu (oś Y dopasowuje się do danych) |`, and in `deploy/observability/dashboards/platforma.json:4` replace the sentence `Przerywane linie to progi alertów regułowych.` with `Przerywane linie to progi alertów regułowych; oś Y dopasowuje się do danych, więc linia progu pojawia się dopiero, gdy seria zbliży się do progu.` while keeping the file valid JSON and changing no panel's fieldConfig, then apply it with `make deploy` so Grafana shows the new description. [user, 2026-12-05]
**Verification-plan:** git grep -n 'Przerywane linie to progi alertów regułowych\.' -- deploy docs/architektura.md → (empty); git grep -n 'progów alertów dla CPU, pamięci, 5xx i p95 |' -- docs/architektura.md → (empty); git grep -n 'axisSoftMax\|axisSoftMin\|"max":' -- deploy/observability/dashboards/platforma.json → (empty); tool: Read path=docs/architektura.md:322 → the excerpt contains widocznymi tylko wtedy, gdy seria zbliży się do progu (oś Y dopasowuje się do danych) | (soft); tool: Read path=deploy/observability/dashboards/platforma.json:4 → the excerpt contains więc linia progu pojawia się dopiero, gdy seria zbliży się do progu. (soft); uv run --locked python -m json.tool deploy/observability/dashboards/platforma.json → output begins with { and contains no Expecting or Invalid error line; make deploy → output contains configmap/dashboard-platforma configured; authenticated GET of http://localhost:3000/api/dashboards/uid/platforma piped to jq -r .dashboard.description (admin credentials from make grafana-password, masked here) → the printed line ends with linia progu pojawia się dopiero, gdy seria zbliży się do progu.
**Decision-pin:** block=64721c390a08f2c405b4ac086b69ce4ba492c5f4049b47a4fe90824f2866de06 | docs/architektura.md=d5f33fbe2579fc4252d0ac469344214b6e21d931:edit | deploy/observability/dashboards/platforma.json=afb3a59bce8770d67cd992783679401885556cde:edit
**Dispatch:** attempt 1 dispatched 2026-12-05

**Problem:**
The line describes dashed alert-threshold lines on four Platforma charts without qualifying their visibility. The axes are auto-scaled (`deploy/observability/dashboards/platforma.json:96-107,124-135,214-225`), so under normal load the CPU, memory and p95 lines (80 %, 85 %, 300 ms) are not drawn in `docs/img/grafana-platforma.png` (QA-002); only the 5xx line is. The threshold values are correct.

**Impact:**
The documentation overstates when the lines are visible.

**Remediation:**
Decide: give the four panels a y axis that always reaches the threshold (for example `custom.axisSoftMax` at or above it) and redeploy, or amend `docs/architektura.md:322` and the dashboard description to say a line shows only when the series nears its threshold.

---

## Verification Summary

**Method:** Cross-domain correlation and adversarial review (Cross-Verifier + Challenger)

| Metric | Count |
|--------|-------|
| Findings verified | 5 |
| False positives removed | 0 |
| Severity adjustments | 1 |
| Cross-analysis findings | 1 |

### Checks
- secret scan: ran (trufflehog 3.100.0 git + filesystem, gitleaks 8.30.1 git + dir; 11 files, 4 commits)
- SAST: ran (ruff 0.17.3 bandit-style S rules, 1 file; trivy 0.76.0 config on kustomize build output, 1 file; manual review of 3 dashboard JSON files); unavailable (semgrep, bandit not installed)
- dependency scan: skipped (no manifest or lockfile changed)
- linters: ran (ruff, 1 files)
- docs drift: ran

### Cross-Analysis (Security <-> Quality)
- Security and quality both found that "Pody nie Ready" turns missing telemetry into a green 0 (COMP-001: SEC-001 + MAINT-001); the separate provisioning-wait finding (MAINT-002) does not cause or mask it.
- Coverage gap: `tests/observability/test_dashboards.py:211-218,242-258` checks that the panel returns a number, not that it distinguishes no unready pods from missing telemetry.

### Challenged Findings
- MAINT-001 — severity lowered MEDIUM to LOW by the challenger: same defect as SEC-001, limited to one stat.
- Reinstated from auditors' rejections (spot-check): SEC-002 (Basic auth through the proxy-aware default opener), MAINT-003 (QA-001 empty-state message), DOC-003 (QA-002 threshold lines off-axis).

### Rejected by auditors (self-falsification)
- Dashboard spoofing via sidecar loading labelled ConfigMaps from every namespace — `searchNamespace: ALL` is the chart default and no project principal can write ConfigMaps.
- Grafana admin Basic auth over plain HTTP — loopback-only port mapping (reinstated in narrower form as SEC-002).
- ruff S603/S607, S310, S101 in `test_dashboards.py` — constant URL and argument lists, test code.
- Grafana admin password leaking through pytest tracebacks — `GrafanaAuth.value` has `repr=False`.
- Untrusted Kubernetes event text shown in Grafana (XSS / log injection) — logs panel renders text.
- Credentials or session data in committed screenshots — three PNGs inspected, none present.
- Security counters showing a green 0 when metrics stop — fixed in the delivered files (gate on `up`).
- ruff B905 `zip()` without `strict=` — not a security issue; fields and columns of a Grafana frame are paired.
- Annotations, links and time settings repeated in the three dashboard JSONs — the classic model has no include mechanism, the plan chose it.
- Namespace regex repeated in `platforma.json` — the plan chose no template variables.
- `GRAFANA_URL` hard-coded — plan decision, same as `test_logs.py`.
- Bezpieczeństwo and AIOps queries checked only for errors, not data — plan limits the data check to Platforma.
- `min(up{job="hubble-metrics"}) == 1` hides all Hubble counts when one node is down — documented (see DOC-002 for the wording).
- `panel_targets` ignores row panels; `grafana()` calls `json.load` on HTTPError body — no wrong outcome in scope.
- Docs drift pre-pass NAME_MISSING for `allowUiUpdates`, `honorLabels` (x2), `exported_service` — chart or Prometheus Operator names, statements are true.
- Backlog still lists T22 as "do zrobienia" — snapshot by design, refreshed in a separate commit.
- README "(do 3 min po make up)", pyproject marker description, "Brak danych" vs "No data" wording, README pointer to the Dashboardy subsection — consistent or out of scope.

### Doctrine-gap candidates
- The threat model does not say that ConfigMap write access means dashboard write access in Grafana (`docs/bezpieczenstwo.md`, sidecar `searchNamespace: ALL`).
- The rule that zero-filled panels must hide the zero when scraping stops exists only for the Bezpieczeństwo counters (`docs/architektura.md:330`).
- Cluster-test helpers are copied into every test file (`kubectl()` has 8 copies); no repository rule settles shared `conftest.py` versus per-file helpers.
- Which dashboard fields are the test contract is not written down (`SERVICE_PANELS` titles).
- The new-series caveat is restated in three places with different precision (`docs/architektura.md:244`, `:331`, `bezpieczenstwo.json:4`).

### Out of scope (scope check)
None.
