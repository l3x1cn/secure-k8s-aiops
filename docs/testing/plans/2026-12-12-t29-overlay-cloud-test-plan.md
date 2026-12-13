# Test Plan: T29 cloud overlay — GHCR images by digest, LoadBalancer frontend and the `make manifests` contract

## Source
- Type: last 3 commits (`git diff HEAD~3...HEAD`)
- Base: main
- Date: 2026-12-12
- Branch: delivery/t29-overlay-cloud
- Head: af2c06083947653c6e4edbfb75ddc5c4b855de32

## Changes Summary

All three commits name the delivery plan `docs/plans/2026-12-12-t29-overlay-cloud.md` in their own `Delivery-Plan:` trailer. The path was accepted: it is repository-relative with no `..` segment, no component is a symlink, and it resolves to a regular file inside the repository root. No trailer was rejected.

- `8963165b` "feat(deploy): overlay cloud z obrazami GHCR po digeście, frontendem LoadBalancer i kontraktem w make manifests (T29)", Delivery-Task-Title "Overlay cloud z kontraktem w make manifests", maps to plan Task 1:
  - `deploy/overlays/cloud/kustomization.yaml` (new; replaces `.gitkeep`): `resources: ../../base`, four `images:` entries for the project images with `newTag: sha-9141a11` and a `digest`, and one inline patch that makes Service `shop/frontend` `type: LoadBalancer` (lines 13-40).
  - `scripts/manifests.sh`: the `IMAGE_REPO` guard (line 19), function `check_cloud` (lines 87-168), its call for `deploy/overlays/cloud` in the overlay loop (lines 188-190) and the mandatory-overlay check after the loop (lines 195-199).
  - `Makefile`: the `manifests` recipe passes `IMAGE_REPO` (lines 53-54), plus comments at lines 20, 50-52 and 132. `.github/workflows/images.yml`: comment at line 14.
- `1344e79d` "docs: sekcja Wdrożenie w chmurze w README z tabelą różnic local i cloud (T29)", Delivery-Task-Title "README, sekcja „Wdrożenie w chmurze”", maps to plan Task 2: `README.md` lines 193-271.
- `af2c0608` "docs: overlay cloud (T29) w architekturze i modelu zagrożeń; warunki powrotu do T33", Delivery-Task-Title "Model zagrożeń i architektura po overlayu cloud", maps to plan Task 3: `docs/bezpieczenstwo.md`, `docs/architektura.md` and the comment at `deploy/observability/values/alloy.yaml:117`.

How the delivered files differ from the plan text. Each difference answers one of the plan's open review findings (docs/plans/2026-12-12-t29-overlay-cloud.md:524). Each one tightens the plan's contract, and none contradicts it. That contract says the overlay differs from `deploy/base` only by the frontend's LoadBalancer type and the project-image pins.
- `check_cloud` adds checks that do not depend on `deploy/base` (scripts/manifests.sh:100-129). The cloud render must have no `NodePort` Service and no explicit `nodePort`, `shop/frontend` must be its only `LoadBalancer`, with node-port allocation left on, the orders container needs exactly one `FAULTS_ENABLED` entry with value `"false"`, and the pod templates of `intruder/intruder` and `loadgen/fault-runner` must have `automountServiceAccountToken: false` and no projected `serviceAccountToken`. The current base satisfies all of these (deploy/base/orders/deployment.yaml:43-44; deploy/base/intruder/deployment.yaml:21; deploy/base/fault-runner/deployment.yaml:24; Services in `deploy/base` and deploy/observability/mailpit/service.yaml set no `type`). Rows Z3 and Z6 and risks R9 and R11 in `docs/bezpieczenstwo.md` describe these checks.
- The README image-bump block (README.md:223-270) replaces the plan's `docker buildx imagetools inspect` loop. It reads the image names from the overlay's `images:` and checks each image's tag, index digest, linux/amd64 manifest, config and layers in GHCR without logging in. It prints the pins only after every image passed and otherwise exits non-zero.
- The overlay comment (deploy/overlays/cloud/kustomization.yaml:4-5, 31), README.md:200, docs/architektura.md:178 and 195, and docs/bezpieczenstwo.md:9 and 122 separate two things. The rendered manifests have no `NodePort` Service and no explicit `nodePort`. After deployment, the API still allocates a node port for the LoadBalancer. All of these files leave the choice of a public or internal address to T33.
- README.md:219 and docs/bezpieczenstwo.md:131-132 add notes for T33 acceptance. The telemetry test needs Hubble Relay, and `tests/security/mutation_check.sh` may run only on a disposable kind cluster.

Classification (Step 3). Every changed file is **neither**, so the plan has no FE, BE or DESKTOP section:
- `deploy/overlays/cloud/kustomization.yaml` and the deleted `deploy/overlays/cloud/.gitkeep` are infrastructure config that no running environment applies. `make deploy` renders only `deploy/overlays/local` (Makefile:142-143), and the overlay states that nothing deploys it yet (deploy/overlays/cloud/kustomization.yaml:1-2).
- `scripts/manifests.sh`, `Makefile` and `.github/workflows/images.yml` are repository tooling and CI. In `Makefile`, only the `manifests` recipe changes outside comments. `images.yml` changes only a comment: its parsed YAML is identical to `HEAD~3`, checked with yq.
- `deploy/observability/values/alloy.yaml` changes one comment. Its parsed values are identical to `HEAD~3`, checked with yq.
- `README.md`, `docs/architektura.md` and `docs/bezpieczenstwo.md` are documentation.
- The three commits do not touch `deploy/base`, `deploy/overlays/local`, `services/`, `libs/`, `platform/`, `chaos/` or `tests/`. The kind cluster behind the configured targets `frontend`, `grafana`, `mailpit` and `orders` therefore serves exactly what it served before this change. Every verifiable effect of the change is listed under Out of harness scope.

Intended contract, from the delivery plan's Context, Tasks 1-3 and Verification (docs/plans/2026-12-12-t29-overlay-cloud.md:32-36, 509-518):
- Success path:
  - `make manifests` exits 0, prints `Kontrakt overlayu cloud zgodny (T29).` for the cloud overlay and ends with `Wszystkie overlaye poprawne (2).`.
  - The cloud render pins every image by digest and differs from the local render only as described in the delivery plan.
  - The pinned GHCR images can be pulled without logging in.
  - `make trivy-config`, `tests/security/test_secrets.py`, `make lint` and `make gitleaks` pass.
  - README has the section, its table and a working bump procedure.
  - The docs point cloud-only return conditions at T33.
  - The required CI job `manifests` is green on the PR.
- Declared error paths: all of them are CLI exits with no HTTP status.
  - A missing cloud overlay fails `make manifests`.
  - Every contract violation fails it with its own message.
  - Running the script without `IMAGE_REPO` stops it.
  - `check_pins` returns 2 for a missing tag, 3 for a package that cannot be read without login and 1 for any other error, including a tag that points at a different digest (docs/plans/2026-12-12-t29-overlay-cloud.md:54).
  - The README bump block exits non-zero without printing pins when any check fails.
- Cloud runtime: a LoadBalancer address for the frontend, `/faults/*` answering 404, and NetworkPolicy enforced by the cluster's CNI. These need a cloud deployment, which belongs to T33.
- This leaves nothing inside the browser/HTTP/DB harness for this change.

## Blockers / Findings

None found.

## Users

No users are declared. With no FE, BE or DESKTOP scenario, the plan references no user field, value, State Check or registration, so neither the configured user `grafana_admin` nor the value `FAULT_SECRET` is needed.

## Detected Tools
- Playwright MCP: unavailable
- HTTP client: curl (httpie unavailable); jq and perl JSON::PP available
- Store clients: psql and sqlite3 available; mysql and redis-cli unavailable. No store is configured, and no State Check is needed.
- Desktop drivers: none

## Out of harness scope
- `make manifests` exits 0. For the cloud overlay it prints `== deploy/overlays/cloud (Kubernetes 1.36.4)` and kubeconform's `Summary: 56 resources found parsing stdin - Valid: 56, Invalid: 0, Errors: 0, Skipped: 0`. Then come the promtool rule checks and alert tests that `check_rules` runs for every overlay, and `Kontrakt overlayu cloud zgodny (T29).`. Its last line is `Wszystkie overlaye poprawne (2).` (scripts/manifests.sh:47-74, 167, 176-191, 209; docs/plans/2026-12-12-t29-overlay-cloud.md:509). These are make, kustomize, kubeconform and promtool results on repository files, which no configured target serves.
- Each contract violation makes `check_cloud` print its message. `make manifests` then fails with `BŁĄD (kontrakt overlayu cloud): deploy/overlays/cloud` and `Błędne overlaye: <n> z <m>.` (scripts/manifests.sh:95-164, 188-190, 205-207). The violations are:
  - `shop/frontend` is not a `LoadBalancer`: `Service shop/frontend ma typ '<typ>' zamiast LoadBalancer.`
  - a `NodePort` Service, an explicit `nodePort`, another `LoadBalancer` or `allocateLoadBalancerNodePorts: false`: `Niedozwolone ustawienia Service w cloud: …`
  - `shop/orders` without exactly one `FAULTS_ENABLED` of `"false"`
  - an API token in `intruder/intruder` or `loadgen/fault-runner`
  - a rendered image without `@sha256:<64 hex>`: `Obrazy bez digestu …`
  - `images:` entries that are not exactly one per project image of `deploy/base`
  - an entry without `newTag` `sha-<7 hex>` and `digest` `sha256:<64 hex>`
  - more than one `newTag`
  - any other difference from `deploy/base` once the LoadBalancer type and the project-image pins are reverted

  The 14 mutations of the delivery plan's Task 1 step 7 exercise these paths on temporary copies and leave the working tree unchanged (docs/plans/2026-12-12-t29-overlay-cloud.md:284, 512). These are CLI exit paths on file copies, with no HTTP status for the harness to observe.
- A missing `deploy/overlays/cloud/kustomization.yaml` fails `make manifests` with `BŁĄD: brak deploy/overlays/cloud/kustomization.yaml (overlay cloud, T29).` (scripts/manifests.sh:195-199). `bash scripts/manifests.sh` without `IMAGE_REPO` stops with `uruchamiaj przez make manifests (IMAGE_REPO z Makefile)`, while `make manifests` passes `IMAGE_REPO` from Makefile:22 (scripts/manifests.sh:19; Makefile:53-54). These are shell exit paths with no browser or HTTP surface.
- `kustomize build deploy/overlays/cloud` renders exactly 7 distinct images, each with a digest. Mailpit, curl and locust are pinned in their own manifests. The project images render as `ghcr.io/l3x1cn/secure-k8s-aiops/{anomaly-detector,fault-runner,frontend,orders}:sha-9141a11@sha256:<digest>` from deploy/overlays/cloud/kustomization.yaml:17-29. The diff against the local render contains only these changes (deploy/overlays/local/kustomization.yaml:19-65; deploy/overlays/cloud/kustomization.yaml:33-40; deploy/base/orders/deployment.yaml:43-44; docs/plans/2026-12-12-t29-overlay-cloud.md:510-511):
  - mailpit-ui loses `type: NodePort` and `nodePort: 30825`
  - frontend changes from `type: NodePort` with `nodePort: 30080` to `type: LoadBalancer`
  - 4 `image:` lines
  - 7 removed `imagePullPolicy: IfNotPresent`
  - `FAULTS_ENABLED` changes from `"true"` to `"false"`

  These are local renders, and no configured target runs the cloud overlay: `make deploy` applies only `deploy/overlays/local` (Makefile:142-143).
- Each pinned project image exists in GHCR, and its tag `sha-9141a11` points at the pinned digest. Its OCI index, linux/amd64 manifest, config and layers are readable without login, as the README's "bez `imagePullSecrets`" requires (README.md:199). The delivery plan checks this with `check_pins` (docs/plans/2026-12-12-t29-overlay-cloud.md:54, 513), and `make manifests` does not query GHCR (README.md:221). GHCR is an external registry, outside the app under test and its configured targets.
- The README bump block takes the newest green Images push run on `main` and reads the image names from the overlay's `images:`. It checks every image in GHCR without logging in and prints 4 lines `<name> sha-<7 hex> sha256:<64 hex>` only after all of them pass. Otherwise it exits non-zero with its message, for example `Brak zielonego przebiegu Images po pushu na main.` or `<image>: nie udało się uzyskać anonimowego dostępu do pakietu.` (README.md:223-270; Task 2 check, docs/plans/2026-12-12-t29-overlay-cloud.md:410). This bash, curl and yq procedure runs against the GitHub API and GHCR, outside the app under test and its targets.
- These cloud-deployment behaviours have no deployment to run against (README.md:199-219; deploy/overlays/cloud/kustomization.yaml:1-8):
  - The provider's LoadBalancer controller gives the frontend Service an `EXTERNAL-IP`, and the API allocates a node port for it.
  - `/faults/*` answers 404, because orders registers its fault router only when `FAULTS_ENABLED` is `true` (services/orders/src/orders/app.py:91-93; services/orders/src/orders/faults.py:3).
  - The CNI enforces the unchanged NetworkPolicies.
  - Hubble telemetry feeds `PolicyDeniedConnections`.
  - The intruder and fault-runner pods exist for S6 and S7.

  T29 deploys nothing, so no cluster or configured target runs the cloud overlay until T33.
- `make trivy-config` exits 0 with `Bramka Trivy: deploy/ bez znalezisk HIGH i CRITICAL.` over `deploy/`, which now includes `deploy/overlays/cloud/kustomization.yaml` (Makefile:60; docs/plans/2026-12-12-t29-overlay-cloud.md:514). This is a Trivy CLI scan of repository files.
- `uv run --locked pytest tests/security/test_secrets.py` reports `3 passed`, and `test_overlays_render_no_secret_values` now renders both overlays (tests/security/test_secrets.py:66-85; docs/plans/2026-12-12-t29-overlay-cloud.md:515). `make lint` and `make gitleaks` exit 0 (docs/plans/2026-12-12-t29-overlay-cloud.md:516). These are repository test and lint runs, not requests to a running target.
- Acceptance criterion 1: the PR that closes #29 has a green required `manifests` job, which runs `make manifests` and then `make trivy-config`. Its log contains `== deploy/overlays/cloud (Kubernetes 1.36.4)`, `Kontrakt overlayu cloud zgodny (T29).` and `Wszystkie overlaye poprawne (2).` (.github/workflows/ci.yml:71-86; docs/plans/2026-12-12-t29-overlay-cloud.md:518). This is a GitHub Actions run outside the harness.
- Acceptance criterion 2 and the documentation:
  - `README.md` has `## Wdrożenie w chmurze` (line 193) before `## Jak pracujemy` (line 273). The section holds a 7-row local-versus-cloud table (lines 197-205) and cluster requirements, including a CNI that enforces NetworkPolicy (lines 207-215). It also has the Hubble telemetry and T33 acceptance notes (lines 217-219) and the bump procedure (lines 221-271).
  - `docs/bezpieczenstwo.md` adds rows Z1, Z3, Z5 and Z6 for `check_cloud` (lines 84, 91, 102, 104). It points the return conditions of R1-R4, R6, R8 and R10 at T33 (lines 115-118, 120, 122, 124), rewrites R9 (line 123), and adds R11 (line 125) and the T33 acceptance notes (lines 131-132).
  - On `docs/bezpieczenstwo.md`, `grep -nE '\|[^|]*T29[^|]*\|$'` prints nothing, and `grep -c '^| R11 |'` prints `1` (docs/plans/2026-12-12-t29-overlay-cloud.md:495).
  - `docs/architektura.md` changes lines 100, 109, 110, 178, 195 and 208.

  This is static text with no runtime behaviour to observe.
- Comment-only edits: Makefile:20, 50-52 and 132, `.github/workflows/images.yml:14` and `deploy/observability/values/alloy.yaml:117`. The README table's local column (README.md:199-205) restates local behaviour that this diff leaves unchanged, because `deploy/base` and `deploy/overlays/local` are untouched. None of these edits changes anything a configured target serves.
