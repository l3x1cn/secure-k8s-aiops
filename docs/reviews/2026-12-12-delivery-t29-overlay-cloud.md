Review scope: changes since 6de4b46 (9 files)

Findings: 4 (0 CRITICAL, 0 HIGH, 0 MEDIUM, 4 LOW)

# Code review: delivery/t29-overlay-cloud

Review request: changes on branch `delivery/t29-overlay-cloud` in `6de4b46..HEAD`, delivered from `docs/plans/2026-12-12-t29-overlay-cloud.md`. One review artifact (`docs/testing/plans/…`) was excluded from the file list; the secret scan still covered it.

**Summary.** `check_cloud`, the cloud overlay, the README section and the model updates hold up. Every attempt to slip an overlay-only change past the contract failed either the comparison with `deploy/base` or an independent check. No secrets were found. The four findings below are LOW: two are gaps in what T33 must check before it exposes the frontend, one is a misleading diagnostic, one is a redundant render.

## Findings

### [LOW] SEC-001: Cloud LoadBalancer serves the frontend over plain HTTP; TLS is missing from the threat model and from T33's conditions
**Status:** ✅ Fixed (2026-12-13)


**ID:** SEC-001
**Location:** `deploy/overlays/cloud/kustomization.yaml:40`
**Category:** Security
**OWASP:** A04:2025
**CWE:** CWE-319
**Effort:** easy

**Problem:**
The patch at `deploy/overlays/cloud/kustomization.yaml:33-40` makes Service `shop/frontend` a `LoadBalancer`. That Service has one port, `http` 8080 (`deploy/base/frontend/service.yaml:11-14`), served as plain HTTP.
- Locally plain HTTP was acceptable because `extraPortMappings` listen only on `127.0.0.1` (`docs/bezpieczenstwo.md:9`). The cloud overlay removes that assumption.
- R8 (`docs/bezpieczenstwo.md:122`) and the LoadBalancer bullet (`README.md:210`) list what T33 must decide: address, request limit, node-port bypass. TLS termination is not on that list. `deploy/observability/values/alloy.yaml:117` defers TLS for Alloy to T33; the frontend has no such entry.
- `docs/bezpieczenstwo.md:5` requires an accepted risk to be recorded in „Ryzyka szczątkowe” with a reason and a return condition.

**Impact:**
If T33 applies the overlay with a public address, anyone on the network path can read and change shop traffic. The data is synthetic, and nothing deploys the overlay yet, so the impact stays low. T33's checklist as written would not catch it.

**Remediation:**

```text
# docs/bezpieczenstwo.md, R8, ostatnia komórka — Before
wdrożenie w chmurze (T33): wybór adresu publicznego albo wewnętrznego i limit żądań przed LoadBalancerem

# After
wdrożenie w chmurze (T33): wybór adresu publicznego albo wewnętrznego, terminacja TLS przed frontendem (certyfikat na LoadBalancerze albo Gateway API z cert-manager), limit żądań przed LoadBalancerem i sprawdzenie portu węzła
```

Add the same TLS condition to the LoadBalancer bullet in `README.md:210`.

---

### [LOW] SEC-002: Cloud LoadBalancer also publishes the frontend's unauthenticated `/metrics`
**Status:** ✅ Fixed (2026-12-13)


**ID:** SEC-002
**Location:** `deploy/overlays/cloud/kustomization.yaml:40`
**Category:** Security
**OWASP:** A02:2025
**CWE:** CWE-200
**Effort:** easy

**Problem:**
The frontend calls `instrument(app)` (`services/frontend/src/frontend/app.py:92`), which registers an unauthenticated `GET /metrics` on the same app and port 8080 (`libs/observability/src/observability/__init__.py:146-148`). The Service has only that port, so the LoadBalancer patch puts `/metrics` on the LB address too. Prometheus scrapes pod endpoints through the ServiceMonitor (`deploy/base/frontend/servicemonitor.yaml:14-16`) and does not need the LB. Neither `docs/bezpieczenstwo.md` nor the README section mentions it.

**Impact:**
Anyone who can reach the LB can read per-route request, error and latency series. These are the signals the anomaly detector uses, so an attacker can tune traffic to stay under detection (threat model Z7). The data is aggregate and synthetic.

**Remediation:**
Record the condition in R8 and in `README.md:210`, as a T33 condition: serve metrics on a separate container port that the LoadBalancer Service does not include (ClusterIP Service for the ServiceMonitor), or route the LB through a Gateway/Ingress that forwards only application paths. T33 acceptance should check that `/metrics` is unreachable through the LB and that Prometheus still scrapes it in-cluster.

---

### [LOW] MAINT-001: `check_cloud` reports a missing intruder or fault-runner Deployment as a token violation
**Status:** ✅ Fixed (2026-12-13)


**ID:** MAINT-001
**Location:** `scripts/manifests.sh:119-128`
**Category:** Maintainability
**Effort:** trivial

**Problem:**
The token check selects a Deployment only when it already passes, then compares the result with the expected name. A missing Deployment gives the same empty result as a non-compliant one, so the script prints „musi mieć automountServiceAccountToken: false …” for a Deployment that does not exist. The `FAULTS_ENABLED` check at `:109-117` has the same issue in a milder form.

**Impact:**
The run still fails and the base→cloud diff further down shows the deletion, so nothing slips through. The first message names the wrong cause, and someone reading the CI log will chase a token setting first.

**Remediation:**

```bash
# Before
found=$(printf '%s\n' "$out" | WORKLOAD=$workload yq -N '
  select(.kind == "Deployment" and (.metadata.namespace + "/" + .metadata.name) == strenv(WORKLOAD) and
    (.spec.template.spec | (...)))
  | .metadata.namespace + "/" + .metadata.name') || return 1

# After
found=$(printf '%s\n' "$out" | WORKLOAD=$workload yq -N '
  select(.kind == "Deployment" and (.metadata.namespace + "/" + .metadata.name) == strenv(WORKLOAD))
  | .spec.template.spec
  | if (.automountServiceAccountToken == false and
        ([.volumes[]?.projected.sources[]? | select(has("serviceAccountToken"))] | length == 0))
    then "ok" else "token" end') || return 1
case $found in
  ok) ;;
  '') echo "Brak Deploymentu $workload w overlayu cloud." >&2; bad=1 ;;
  *) echo "Deployment $workload musi mieć automountServiceAccountToken: false i nie może montować projektowanego tokenu API." >&2; bad=1 ;;
esac
```

---

### [LOW] PERF-001: `check_cloud` renders the cloud overlay a third time per `make manifests` run
**Status:** ✅ Fixed (2026-12-13)


**ID:** PERF-001
**Location:** `scripts/manifests.sh:92`
**Category:** Performance
**Effort:** easy

**Problem:**
Schema validation (`scripts/manifests.sh:178`) and rule extraction (`:50`) already render the cloud overlay; `check_cloud` renders it again at `:92`. (The base render at `:93` is necessary.) Reported after the challenger's spot-check reinstated it from the quality auditor's rejected list.

**Impact:**
A few hundred milliseconds of extra `kustomize build` per run. No correctness effect.

**Remediation:**
Optional: render the overlay once per loop iteration and pass the output to the three consumers. Weigh against the simplicity of three independent functions that each take the overlay path.

---

## Verification Summary

**Method:** Cross-domain correlation and adversarial review (Cross-Verifier + Challenger)

| Metric | Count |
|--------|-------|
| Findings verified | 3 (SEC-001, SEC-002, MAINT-001) |
| False positives removed | 0 |
| Severity adjustments | 0 |
| Cross-analysis findings | 0 |

### Checks
- secret scan: ran (gitleaks 8.30.1 in place of trufflehog, which is not installed: `gitleaks git` over the 4 commits of 6de4b46..HEAD and the full HEAD history, `gitleaks dir` on the changed files including the excluded review artifact; plus grep patterns; 9 files)
- SAST: ran (trivy config on the rendered `deploy/overlays/cloud` output, 1 file / 56 resources; grep patterns, 9 files); unavailable (semgrep, bandit not installed)
- dependency scan: skipped (no manifest or lockfile changed)
- linters: skipped (no lintable files changed)
- docs drift: ran

### Cross-Analysis (Security <-> Quality)
- None. Both security findings concern the frontend LoadBalancer; the quality finding concerns diagnostics for another check. One coverage gap: T33 acceptance should verify that client traffic uses HTTPS, that `/metrics` is unavailable through the LoadBalancer and that Prometheus still scrapes it in-cluster.

### Challenged Findings
- None removed or downgraded. SEC-001, SEC-002 and MAINT-001 were confirmed at LOW.
- Reinstated by the challenger's spot-check: „Overlay built three times and base once per make manifests run” (now PERF-001, LOW).

### Rejected by auditors (self-falsification)
- Security: LoadBalancer without `loadBalancerSourceRanges` — deliberate, owner decision 2; R8 defers address choice and rate limit to T33.
- Security: node ports allocated for the LB can bypass LB restrictions — deliberate; `README.md:210` and R8 make the bypass check a T33 condition.
- Security: intruder and fault-runner deployed in cloud — deliberate, owner decision 1; recorded as R11.
- Security: bump block trusts the registry's tag→digest, no provenance — deliberate deferral to T33 (R6).
- Security: `check_cloud` compares with the current base — documented scope; base guarded by the security tests and `trivy config`; FAULTS and token checks are independent of base.
- Security: token check misses a legacy service-account-token Secret volume — claims scoped to automount and projected volumes.
- Security: `curl -L` blob HEAD forwarding Authorization on redirect — curl ≥ 7.58 drops it; anonymous pull token.
- Security: workflow-runs query could select a run for a tag named `main` — `images.yml` triggers only on pull_request and push to branches.
- Security: `grep -v … || true` could mask a grep error — theoretical.
- Security: KSV-0125 MEDIUM on rendered cloud overlay — same registries as base, below the HIGH/CRITICAL gate.
- Security: shell injection via `IMAGE_REPO='$(IMAGE_REPO)'` — `:=` constant; only a command-line override by the invoking user.
- Quality: no committed regression test for `check_cloud` — plan decision (harness runs from outside the repository).
- Quality: overlay-specific `elif` in the generic loop; every new allowed difference edits the revert expression — owner decision 3, deliberate.
- Quality: `check_cloud` hardcodes workload identities — deliberate independent checks; a rename fails closed.
- Quality: token check ignores legacy token Secret volumes; README bump block hardcodes the repository; 47-line procedure in README; contract described only as base equivalence in two comments.
- Documentation: `imagePullSecrets` and `127.0.0.1:3000` drift hits (pre-pass false positives); R5 justification; StorageClass `standard`; „zmieniaj razem” lists; backlog T29 status; threat-model date; repository tree; S6/S7 pods statement.

### Doctrine-gap candidates
- No single source for the cloud-contract description (7 places; the script header and the overlay comment omit the base-independent checks).
- No written rule on where operational shell procedures live (the 47-line bump block in `README.md` versus `scripts/`).
- T33 acceptance requirements are written twice (`README.md:219`, `docs/bezpieczenstwo.md:131-132`).
- The Trivy config gate scans raw `deploy/` files, not rendered overlays, so overlay-only inline patches never reach its Kubernetes checks.

### Out of scope (scope check)
- None.
