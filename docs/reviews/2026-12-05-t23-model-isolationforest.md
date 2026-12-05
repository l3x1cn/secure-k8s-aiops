Review scope: changes since 48b7365 (12 files)

Findings: 4 (0 CRITICAL, 0 HIGH, 0 MEDIUM, 4 LOW)

# Code review: T23 · Model IsolationForest i trening na rozgrzewce

Branch `t23-model-isolationforest`, range `48b7365f5a79f5d8e2efdb1112d24c3d51bb07a2..HEAD`, delivered from `docs/plans/2026-12-05-t23-model-isolationforest.md`. Excluded review artifacts: 1 (the QA plan under `docs/testing/`).

## Summary

The change adds two offline CLIs and the library behind them: `aiops.evaluation`, `aiops.model`, `aiops.train` and `aiops.score`, with tests and documentation. The security audit found nothing (no network surface, no model deserialization, secret scans clean). The linters are clean. After verification only four LOW findings remain: one about test robustness and three about stale or imprecise documentation.

## Findings

### [LOW] MAINT-001: The IsolationForest cases in `test_score.py` assert outcomes that hold only for seed 0
**Status:** ✅ Fixed (2026-12-05)

**ID:** MAINT-001
**Location:** `aiops/tests/test_score.py:57`
**Category:** Maintainability
**Effort:** easy

**Problem:**
`test_labelled_spike_is_detected_without_false_alarms` is parametrized over `DETECTORS`. Its IsolationForest case runs on the default 30-minute warm-up (60 rows) and asserts zero false alarms, `flagged_share["frontend"] == 0.0` and detection 60 s after the spike start. `docs/detekcja.md` (cause 2) and `docs/architektura.md` say that on 30 minutes these outcomes depend on the warm-up. The auditor ran the same scenario through `aiops.score.main` for generator seeds 0–19:

- IsolationForest: passes for 4 of 20 seeds (13 fail on the `flagged_share` line, seeds 1 and 10 also give a false alarm, seed 6 misses the detection);
- z-score: passes for 20 of 20 seeds;
- `test_unlabelled_spike_is_false_alarm` (line 97) fails for seeds 1, 6 and 10; `test_window_coverage_counts_steps_without_score` (line 130) fails for seed 6.

The challenger downgraded this from MEDIUM: the seed is fixed in `aiops/tests/conftest.py` and dependencies are locked (`Makefile` runs `uv run --locked`), so this is test maintenance cost, not a flaky test or a scoring defect.

**Impact:**
A change to how `Synthetic.traffic` draws random numbers, or a numpy or scikit-learn release that changes the random stream, can turn these tests red without any regression in the CLI. The green test also claims a property (no false alarms on a 30-minute warm-up) that the documentation says does not hold in general.

**Remediation:**

```python
# Before
@pytest.mark.parametrize("detector", DETECTORS)
def test_labelled_spike_is_detected_without_false_alarms(
    tmp_path, synthetic, capsys, detector
):
    ...
    assert (report["false_alarms"], report["false_alarms_per_hour"]) == (0, 0.0)
    assert report["flagged_share"]["frontend"] == 0.0


# After: strict outcome assertions for the z-score (holds on all 20 seeds) ...
def test_labelled_spike_is_detected_without_false_alarms(tmp_path, synthetic, capsys):
    report = score(capsys, data, labels, "--detector", "zscore")
    ...


# ... and for IsolationForest only the report contract
def test_isolation_forest_report_is_consistent(tmp_path, synthetic, capsys):
    report = score(capsys, data, labels)
    assert report["scored_share"] == {"frontend": 1.0, "orders": 1.0}
    assert all(0.0 <= share <= 1.0 for share in report["flagged_share"].values())
```

Apply the same treatment to lines 97 and 130 (or switch them to `--detector zscore`). For an IsolationForest detection check through the CLI, train on 4 h (`TRAIN_WINDOW=240m`) and assert only `detected == 1`.

---

### [LOW] DOC-001: The prototype results table still marks p95 as the chosen threshold
**Status:** ✅ Fixed (2026-12-05)

**ID:** DOC-001
**Location:** `docs/detekcja.md:24` (was: `docs/detekcja.md:28`)
**Category:** Documentation
**Effort:** trivial
**Drift-class:** decision
**Fix-policy:** needs-decision
**Decision:** B — In docs/detekcja.md, rename the heading at line 24 from `## Wyniki` to `## Wyniki prototypu (T09)`, change the Próg cell of line 28 from `p99,5 (dotychczas w T23)` to `p99,5 (model T23)` and the Próg cell of line 29 from `**p95 (wybrany)**` to `p95 (wybrany w T09)` without bold, leaving every number in both rows and all other lines unchanged (no file in the repository links to the old anchor). [user, 2026-12-05]
**Verification-plan:** Grep pattern=dotychczas w T23|\(wybrany\)|\*\*p95 path=docs/detekcja.md → no matching lines (empty result); Grep pattern=\| 1,60 \| 0,03 \| 0,40 \| 0,00 \| 0,37 \||\| 3,60 \| 0,33 \| 2,35 \| 0,09 \| 0,66 \| path=docs/detekcja.md → exactly two matching lines, one for the p99,5 row and one for the p95 row; Grep pattern=^## Wyniki path=docs/detekcja.md → exactly two lines, "## Wyniki prototypu (T09)" and "## Wyniki na klastrze (T23)", and no line that is only "## Wyniki"; Grep pattern=#wyniki\) path=. → no matching lines in any file (empty result); Read docs/detekcja.md:24-30 → heading "## Wyniki prototypu (T09)", the 1,60 row's Próg cell reads "p99,5 (model T23)" and the 3,60 row's Próg cell reads "p95 (wybrany w T09)" with no ** markers (soft)
**Decision-pin:** block=99fc78ba40d613480c25b3d6269c14ba41bfe121d62fc8b83ebcd20319bbc261 | docs/detekcja.md=504b4d0a6cc8b1ee1edbeea083d64ebf6b3ea55a:edit
**Dispatch:** attempt 1 dispatched 2026-12-05
**Verification:** advisory — Grep stale labels absent, Grep both result rows intact, Grep ^## Wyniki headings, Grep #wyniki) links absent, Read docs/detekcja.md:24-30 (soft)

**Problem:**
The table under `## Wyniki` (lines 24–29) was left unchanged. Row 28 labels IsolationForest p99,5 as `p99,5 (dotychczas w T23)` and row 29 shows `**p95 (wybrany)**` in bold. The same file now says in `## Decyzja` (line 8) and in „Próg: p95 w prototypie, p99,5 na klastrze” that the rule is p99,5, and the code has `THRESHOLD_PERCENTILE = 99.5` (`aiops/src/aiops/model.py:31`). The plan's Task 4 does not list these lines and records no decision to keep the labels. The challenger downgraded this from MEDIUM: the current rule is stated explicitly elsewhere in the file, so the table label is stale rather than wrong operating guidance.

**Impact:**
A reader who goes straight to the table, such as T24 choosing a detector or T30 comparing against the prototype, may take p95 as the current threshold and p99,5 as superseded.

**Remediation:**
Relabel the rows and keep the history, e.g. `p99,5 (model T23)` and `p95 (wybrany w T09)` without bold. Optionally rename the section to „Wyniki prototypu (T09)”; no link points to `#wyniki`. Whether to relabel, rename or add a pointer to „Wyniki na klastrze (T23)” is a wording decision for the author.

---

### [LOW] DOC-002: The `aiops.score` docstring attributes the evaluation to the T30 definition
**Status:** ✅ Fixed (2026-12-05)

**ID:** DOC-002
**Location:** `aiops/src/aiops/score.py:1` (was: `aiops/src/aiops/score.py:6`)
**Category:** Documentation
**Effort:** trivial
**Drift-class:** decision
**Fix-policy:** needs-decision
**Decision:** A — In aiops/src/aiops/score.py, replace module-docstring line 6, which reads „wynik > próg, alert `for: 1m` i ewaluacja według definicji T30 (aiops.evaluation).”, with two lines: line 6 „wynik > próg, alert `for: 1m` i ewaluacja według definicji z notebooka 01” and line 7 „(aiops.evaluation; konwencję granic rozstrzygnie T30).”; leave docstring lines 1–5, the former lines 7–9 (now 8–10) and all code unchanged. [user, 2026-12-05]
**Verification-plan:** Grep pattern=definicji T30 path=aiops/src → no matching lines (empty result); Grep pattern=rozstrzygnie T30 path=aiops/src/aiops/score.py → exactly one line, prefixed 7: and ending with the text konwencję granic rozstrzygnie T30).; Read aiops/src/aiops/score.py:1-10 → line 6 reads „wynik > próg, alert `for: 1m` i ewaluacja według definicji z notebooka 01”, line 7 ends „konwencję granic rozstrzygnie T30).” and line 10 is the closing triple quote (soft); mise exec -- uv run --locked python -m aiops.score --help → the first output line begins usage: python -m aiops.score [-h] --data DATA; make lint → output contains All checks passed! and files already formatted, and does not contain Would reformat
**Decision-pin:** block=55e5633211a4f6c0313217c7a3e8e068588c4b91a2fd05a285e9fea48889b439 | aiops/src/aiops/score.py=6a10a3bbad0f882a311e4168cdf9baf2a1292973:edit
**Dispatch:** attempt 1 dispatched 2026-12-05
**Verification:** advisory — Grep definicji T30 absent from aiops/src, Grep rozstrzygnie T30 at line 7, Read aiops/src/aiops/score.py:1-10 (soft), score --help usage line, make lint all checks passed

**Problem:**
The module docstring says the evaluation follows „definicji T30”. `aiops/src/aiops/evaluation.py` (lines 138–141 and 165–173) uses right-open intervals from the notebook, so an alert exactly at `end + 5 min` is a false alarm. Issue #30 writes the intervals as closed. `docs/detekcja.md:18`, `docs/architektura.md` and the `evaluation.py` docstring all state that T30 still has to decide the boundary convention. This finding was reinstated by the challenger from the auditors' rejected list.

**Impact:**
The docstring implies a settled T30 contract that does not exist yet.

**Remediation:**
Reword to „ewaluacja według definicji z notebooka 01 (aiops.evaluation; konwencję granic rozstrzygnie T30)”.

---

### [LOW] DOC-003: The architecture text says alerts are counted on steps after the warm-up
**Status:** ✅ Fixed (2026-12-05)

**ID:** DOC-003
**Location:** `docs/architektura.md:287`
**Category:** Documentation
**Effort:** trivial
**Drift-class:** decision
**Fix-policy:** needs-decision
**Decision:** A — In docs/architektura.md line 287 („Ocena offline” paragraph), replace the clause „liczy alerty `for: 1m` na krokach siatki po rozgrzewce i wypisuje raport JSON” with „liczy alerty `for: 1m` na całej siatce i uwzględnia te, które zaczynają się po rozgrzewce, i wypisuje raport JSON”, leaving the rest of line 287, the sentence „Liczą się alerty zaczynające się po rozgrzewce.” on line 289 and all code unchanged. [user, 2026-12-05]
**Verification-plan:** Grep pattern=na krokach siatki po rozgrzewce path=docs/architektura.md;docs/detekcja.md;README.md;aiops/src → no matching lines (empty result); Grep pattern=liczy alerty `for: 1m` na całej siatce i uwzględnia te, które zaczynają się po rozgrzewce, i wypisuje raport JSON path=docs/architektura.md → exactly one match, prefixed *287|; Grep pattern=Liczą się alerty zaczynające się po rozgrzewce path=docs/architektura.md → exactly one match, prefixed *289|; Grep pattern=alert_starts\(alert_state\(flags\)\) if start >= scored_from path=aiops/src/aiops/score.py → exactly one match; Read docs/architektura.md:287 → excerpt contains „uczy tak samo, liczy alerty `for: 1m` na całej siatce i uwzględnia te, które zaczynają się po rozgrzewce, i wypisuje raport JSON: progi” (soft)
**Decision-pin:** block=6ed3cd88f5197f65d02ca16db40cf22a28552925e29b89d66259241d7a0a9cd0 | docs/architektura.md=ad3c7b8a6ad2f53413750e00e7b9351e0a2bf130:edit
**Dispatch:** attempt 1 dispatched 2026-12-05
**Verification:** advisory — Grep old clause absent, Grep new clause on line 287, Grep line 289 sentence intact, Grep whole-series alert code unchanged, Read docs/architektura.md:287 (soft)

**Problem:**
The „Ocena offline” paragraph says `aiops.score` counts `for: 1m` alerts „na krokach siatki po rozgrzewce”. In `aiops/src/aiops/score.py:93-101` the alert state is computed over the whole series and only alert starts at or after the end of the warm-up are counted. A streak of flagged steps that begins in the warm-up can therefore fire before three post-warm-up steps have passed. The next sentence of the paragraph („liczą się alerty zaczynające się po rozgrzewce”) is accurate, so the two clauses read as contradictory. This finding was reinstated by the challenger from the auditors' rejected list.

**Impact:**
A small imprecision for readers who reproduce the evaluation; no effect on the measured results (the warm-up has no flags above its own p99,5 threshold in the recorded run).

**Remediation:**
Reword to „liczy alerty `for: 1m` na całej siatce i uwzględnia te, które zaczynają się po rozgrzewce”.

---

## Verification Summary

**Method:** Cross-domain correlation and adversarial review (Cross-Verifier + Challenger)

| Metric | Count |
|--------|-------|
| Findings verified | 4 |
| False positives removed | 0 |
| Severity adjustments | 2 |
| Cross-analysis findings | 0 |

### Checks
- secret scan: ran (trufflehog 3.100.0 git range + filesystem, gitleaks 8.30.1 git range + directory, grep patterns, 13 files)
- SAST: ran (semgrep 1.186.0 with p/python, p/security-audit, p/owasp-top-ten, p/secure-defaults, p/command-injection and p/sql-injection, plus bandit 1.9.4; 9 files)
- dependency scan: skipped (no manifest or lockfile changed)
- linters: ran (ruff, 9 files)
- docs drift: ran

### Cross-Analysis (Security <-> Quality)
None. The auditors reported no security or architecture findings; the seed-dependent test assertions and the stale threshold labels concern the same detector but do not compound each other.

### Challenged Findings
- MAINT-001 (test assertions tied to seed 0) — severity adjusted MEDIUM to LOW: the seed is fixed and dependencies are locked, so this is maintenance cost, not flakiness or a scoring defect.
- DOC-001 (stale prototype table labels) — severity adjusted MEDIUM to LOW: the current rule is explicit in `docs/detekcja.md:8,63-70` and in the code.

### Rejected by auditors (self-falsification)
- Bandit B101: assert used (98 hits) — all in pytest test files, none in `aiops/src`.
- Unsafe deserialization of the Parquet input (CWE-502) — pyarrow 26.0.1 is pinned and not affected; no pickle or joblib; input is the operator's own export.
- Path traversal via `--data` / `--labels` (CWE-22) — operator-supplied paths in a local CLI, no trust boundary.
- Exception text printed to stderr (CWE-209) — goes to the operator who ran the CLI.
- Uncaught non-ValueError from `json.loads` / `read_parquet` — traceback only for a malformed file of the operator's own.
- Detector baseline poisoning during warm-up (CWE-1039) — cannot be checked in the offline T23 code; routed to the T24 threat model.
- README block uses `uv run` without `--locked` — plain `uv run` already appears elsewhere in the README and the Makefile enforces `--locked`.
- Fixed `random_state=42` — reproducibility, required by issue #23.
- OCP: `make_detector` if-chain parallel to `DETECTORS` — two entries, a parametrized test covers it, API fixed by the plan.
- `aiops.score` imports `add_model_arguments` from `aiops.train` — shared CLI options by design, no cycle.
- Alert extraction embedded in `score.main` — deliberate until T24 needs a second implementation.
- SRP: `aiops.model` mixes window parsing, Parquet validation and detectors — contract fixed by the plan, each part small and tested.
- Rolling z-score window counted in rows — correct on the gap-free grid that `load_features` enforces.
- Duplicated `STEP` constant and ISO-with-timezone parser — both derive from `STEP_SECONDS`, no drift risk.
- Broad `try` block in `score.main` — each error keeps its own message and maps to the documented exit code.
- `docs/backlog.md` row T23 not updated — the plan records backlog as unchanged, a dated snapshot.
- README index line describes `detekcja.md` as prototype results — incomplete, not false; the T23 paragraph links the cluster results.
- Diagram label „IsolationForest, T24” — not contradicted; the detector choice for T24 is still open.
- `labels.jsonl` `target` described as the service counted for detection „(T30)” — still true.
- „z-score wymaga cech z ostatnich 30 min zamiast 5” — the 5 min figure comes from issue #24 and cannot be checked in the repository.

### Doctrine-gap candidates
- No adversarial-robustness requirement for the anomaly detector — `docs/detekcja.md` and `docs/architektura.md` set no rule on how T24 must protect the warm-up and the rolling history from attacker-controlled traffic.
- No written rule on statistical assertions over synthetic data — a rule such as „a statistical assertion holds across N seeds or the test states its seed dependence” would have caught MAINT-001.

### Out of scope (scope check)
None.
