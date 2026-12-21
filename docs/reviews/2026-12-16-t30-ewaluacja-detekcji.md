Review scope: changes since 3a55760 (14 files)

Findings: 6 (0 CRITICAL, 0 HIGH, 0 MEDIUM, 6 LOW)

# Code review: T30 · Ewaluacja detekcji (branch t30-ewaluacja-detekcji, 3a55760..HEAD)

Delivered from docs/plans/2026-12-16-t30-ewaluacja-detekcji.md. No CRITICAL, HIGH or MEDIUM issues; no secret in any changed file; QA (6 BE scenarios against the two measured runs) passed.

## Findings

### [LOW] SEC-001: Label values from `ALERTS` go into the Markdown report unescaped
**Status:** ✅ Fixed (2026-12-17)


**ID:** SEC-001
**Location:** `aiops/src/aiops/evaluate.py:198`
**Category:** Security
**CWE:** CWE-74
**Effort:** easy

**Problem:**
`service` and `alertname` come from Prometheus `ALERTS` series (`aiops/src/aiops/alerts.py:96`) and are written into Markdown table cells by `render_markdown` without escaping `|`, newlines or HTML. The threat model includes a compromised pod (`docs/bezpieczenstwo.md:29`), the detector scrape keeps the target's `service` label (`deploy/base/anomaly-detector/servicemonitor.yaml:18`) and the ML alert rule retains it (`deploy/observability/ml-alert-rules.yaml:19-26`). The report is meant to be pasted into an issue comment and a CI step summary (T28).

**Impact:**
Report integrity only: a crafted label can break the table or inject Markdown/HTML into the published report. No code execution.

**Remediation:**

```python
# Before
f"| {name} | {alert['service']} | {_time(alert['start'])} "


# After: escape cell values once
def _cell(value: str) -> str:
    return value.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


f"| {name} | {_cell(alert['service'])} | {_time(alert['start'])} "
```

---

### [LOW] SEC-002: A malformed `--prometheus-url` raises an uncaught `httpx.InvalidURL`
**Status:** ✅ Fixed (2026-12-17)


**ID:** SEC-002
**Location:** `aiops/src/aiops/evaluate.py:85`
**Category:** Security
**CWE:** CWE-755
**Effort:** trivial

**Problem:**
The option goes straight to the HTTPX client constructor (`aiops/src/aiops/prometheus.py:43`). A malformed port raises `httpx.InvalidURL`, which is not in the handler at `aiops/src/aiops/evaluate.py:103` (`OSError`, `ValueError`, `PrometheusError`), so an operator typo ends with a traceback instead of the documented exit code 1 (`docs/architektura.md:399`).

**Impact:**
A local CLI defect: wrong diagnostics and a traceback in a CI log; not exploitable.

**Remediation:**

```python
# Before
    except (OSError, ValueError, PrometheusError) as exc:

# After
    except (OSError, ValueError, PrometheusError, httpx.InvalidURL) as exc:
```

---

### [LOW] MAINT-001: `aiops.score` rejects an export that covers every step of a closed window
**Status:** ✅ Fixed (2026-12-17)


**ID:** MAINT-001
**Location:** `aiops/src/aiops/score.py:191`
**Category:** Maintainability
**Effort:** trivial

**Problem:**
T30 changed `_outside` from `end > scored_to + STEP` to `end > scored_to` (`aiops/src/aiops/score.py:192`). The export grid starts at `--from` (`aiops/src/aiops/features.py:62`), so `end + 5 min` usually falls between two grid steps. When it lies in (`scored_to`, `scored_to + 30 s`) every grid step of the closed window is scored, but `aiops.score` exits 1, although the same export was accepted before T30. The new case `STEPS - 16` (`aiops/tests/test_score.py:174`) covers only the on-grid case, which both conditions reject. The plan prescribed this exact line; the closed-window decision only needs `end >= scored_to + STEP`.

**Impact:**
A valid export is rejected when `--to` is within 30 s after the last window's `end + 5 min` (for example a run with `--gap` around 5 min); the documented export (`--to` = `end` of `run.json`, `--gap 10m`) is not affected.

**Remediation:**

```python
# Before
        end = label.end + GRACE_AFTER
        if end > scored_to:

# After (restore the STEP import)
        end = label.end + GRACE_AFTER
        if end >= scored_to + STEP:
```

Add an off-grid test case (label end 10 s after a grid step) that is accepted.

---

### [LOW] MAINT-002: The `try` in `aiops.evaluate.main` also wraps report building and rendering
**Status:** ✅ Fixed (2026-12-17)


**ID:** MAINT-002
**Location:** `aiops/src/aiops/evaluate.py:80`
**Category:** Maintainability
**Effort:** trivial

**Problem:**
`except (OSError, ValueError, PrometheusError)` (line 103) covers `build_report` and `render_markdown` (lines 97-98), which do no I/O. A `ValueError` bug in them would be printed as a one-line exit-1 "run data" error without a traceback. `python-developer:coding-standards` (Error Handling) limits a try block to the I/O it guards; `aiops/src/aiops/export.py:69-73` keeps the try around the fetch only.

**Impact:**
An internal bug is reported as a problem with the run files or Prometheus.

**Remediation:**

```python
# Before
    try:
        ...
        found = fetch_episodes(client, fetched_from, run.end)
        report = build_report(args.run.name, run, labels, found)
        markdown = render_markdown(report)
        (args.run / REPORT_JSON).write_text(...)
        (args.run / REPORT_MARKDOWN).write_text(markdown, encoding="utf-8")
    except (OSError, ValueError, PrometheusError) as exc:

# After: build the report after the try; wrap only the two writes in their own try (OSError)
```

---

### [LOW] ARCH-001: Watchdog samples are described as proof of rule evaluation in `aiops.alerts`
**Status:** ✅ Fixed (2026-12-17)


**ID:** ARCH-001
**Location:** `aiops/src/aiops/alerts.py:31`
**Category:** Architecture
**Effort:** trivial

**Problem:**
The comment above `WATCHDOG_SELECTOR` says Watchdog samples prove that Prometheus evaluated the rules, `MAX_RULE_GAP` and `rule_evaluation_gaps` speak of gaps between rule evaluations, while `aiops/src/aiops/evaluate.py` and `docs/architektura.md:397` (plan finding applied in Task 3) say the check proves only Prometheus data availability, not that `rules-baseline`, `ml-anomaly` and `hybrid-incident` were evaluated.

**Impact:**
A maintainer can read the check as a guarantee of detector rule coverage and trust a report whose misses come from a group that did not run.

**Remediation:**
Reword the comments to "gaps in Watchdog samples (Prometheus data availability)"; renaming `rule_evaluation_gaps` to `watchdog_gaps` is optional.

---

### [LOW] DOC-001: `docs/bezpieczenstwo.md` lost its "Stan na" marker
**Status:** ✅ Fixed (2026-12-17)


**ID:** DOC-001
**Location:** `docs/bezpieczenstwo.md:3`
**Category:** Documentation
**Effort:** trivial
**Drift-class:** decision
**Fix-policy:** needs-decision

**Problem:**
T30 deleted the sentence "Stan na 24.11.2026 (`main` po T17 i T26; T20 w PR #67, nie zmienia macierzy)." The plan asked only to replace the clause about the open T30 row. The marker was already outdated (the matrix has T27 and T29 rows), but the reader is left without a date.

**Impact:**
The matrix has no statement of the revision it describes.

**Remediation:**
Restore an updated marker, for example "Stan na 16.12.2026 (`main` po T29 i T30)."; the date and revision are the owner's call.

---

## Verification Summary

**Method:** Cross-domain correlation and adversarial review (Cross-Verifier + Challenger)

| Metric | Count |
|--------|-------|
| Findings verified | 6 |
| False positives removed | 0 |
| Severity adjustments | 0 |
| Cross-analysis findings | 0 |

### Checks
- secret scan: ran (trufflehog git range + filesystem, gitleaks git range, grep patterns, 16 files)
- SAST: ran (ruff flake8-bandit S rules, grep patterns, 10 files); unavailable (semgrep, bandit not installed)
- dependency scan: skipped (no manifest or lockfile changed)
- linters: ran (ruff, 10 files)
- docs drift: ran

### Cross-Analysis (Security <-> Quality)
- No correlations and no composites. Coverage gaps noted by the cross-verifier: no `aiops.score` test for an off-grid window end (see MAINT-001) and no `aiops.evaluate` test for an interior Watchdog gap longer than 2 min with both range edges covered.

### Challenged Findings
- None removed; the challenger confirmed all four quality and architecture findings and reinstated two auditor-rejected findings (SEC-001, SEC-002) at LOW.

### Rejected by auditors (self-falsification)
- Unbounded Prometheus range query sized by run.json — run.json is written by chaos/run.py and trusted; Prometheus `query.max-samples` caps the query.
- Report writes follow symlinks and are not atomic — needs write access to the operator's own, git-ignored run directory.
- Watchdog coverage does not prove that the detector groups ran — documented, deliberate limitation (plan finding); see ARCH-001 for the wording only.
- Z2 row marked "działa" with a one-off measurement — owner decision 5; the row keeps the detection result separate from the feature evidence.
- Prometheus error body printed to stderr — unchanged code.
- Aborted run accepted by `load_run` — a `chaos/run.py` contract; the abort ends up in `truncated_windows`.
- Untyped dict for the report contract; SRP of `evaluate.py`; DIP of `fetch_episodes`; test factory style — no standard or defect.
- e2e step described in present tense; backlog T30 row; HighCPU risk bullet — recorded T28/plan decisions, not drift.

### Doctrine-gap candidates
- No standard for what earns "działa" in the control matrix (the column is "Test automatyczny", Z2 rests on a one-off measurement).
- Where shared CLI defaults live (`DEFAULT_PROMETHEUS_URL` is imported from `aiops.export`).
- Typed JSON report contracts (`aiops.score`, `aiops.evaluate` build plain dicts).
- Behaviour of another task described in present tense (T28 e2e), two occurrences.

### Out of scope (scope check)
None.
