# Test Plan: T31 raport testów (`make report`, `scripts/report.py`, artefakt `unit-reports`)

## Source
- Type: last 3 commits
- Base: main
- Date: 2026-12-29
- Branch: t31-raport-testow
- Head: 87e55fbcd8392d03adb67f9361a096e2e4ae9a83
- Review: draft
- Changed files:
  - `.github/workflows/ci.yml`
  - `.github/workflows/images.yml`
  - `Makefile`
  - `README.md`
  - `docs/architektura.md`
  - `pyproject.toml`
  - `scripts/report.py`
  - `scripts/tests/test_report.py`

## Changes Summary

Delivery plan `docs/plans/2026-12-29-t31-raport-testow.md` (trailer validated: repository-relative regular file, no symlink, inside the repository root) covers all three commits:

- `04578e7` feat(scripts): raport testów z mapą kryteriów odbioru z artefaktów CI (T31) — Task „Generator raportu `scripts/report.py` z testami”: new host-side CLI `scripts/report.py` (standard library only) that selects an E2E workflow run plus the CI and Images push runs of its commit through `gh`, downloads their artifacts into `reports/ci/`, and writes `reports/raport-testow.md` with the KO1–KO5 / W1–W4 criteria map, pytest results per package, Trivy tables and the pasted detection report; `scripts/tests/test_report.py` unit tests; `scripts` added to pytest `testpaths` in `pyproject.toml`.
- `06cfcc4` ci: make report i artefakt unit-reports z JUnit testów jednostkowych (T31) — Task „`make report` i JUnit testów jednostkowych w CI”: `make unit` writes `reports/junit-unit.xml`, new `make report` target, `unit` job in `.github/workflows/ci.yml` uploads `unit-reports`, header comment in `.github/workflows/images.yml`.
- `87e55fb` docs: make report i raport testów w README i architekturze (T31) — Task „README i architektura: raport testów”: `README.md` and `docs/architektura.md`.

File classification:

- `scripts/report.py`, `scripts/tests/test_report.py`: **neither** — a host CLI that talks only to the GitHub API through `gh` and the local filesystem; it does not run in the cluster, serve HTTP or render in a browser (`scripts/report.py:319`, `scripts/report.py:1176`).
- `Makefile`, `pyproject.toml`, `.github/workflows/ci.yml`, `.github/workflows/images.yml`: **neither** — repository tooling and CI.
- `README.md`, `docs/architektura.md`: **neither** — documentation.

No changed file affects the configured targets (`frontend`, `grafana`, `mailpit`, `orders`): no service code, manifest, dashboard or alert rule changed. The plan therefore has no FE, BE or DESKTOP scenarios; the change's behaviour is verified by the delivery plan's Verification (unit tests, `make unit`, `make report` against real GitHub Actions runs), which lies outside this harness.

## Blockers / Findings

None found.

## Users

No users: the change has no browser or HTTP surface on any configured target.

## Detected Tools
- Playwright MCP: unavailable (not probed; the change has no UI)
- HTTP client: curl
- Store clients: psql, sqlite3 (mysql and redis-cli unavailable)
- Desktop drivers: none

## Out of harness scope
- `make report` / `scripts/report.py` selecting the E2E run and the CI/Images push runs of its commit, downloading artifacts into `reports/ci/` and writing `reports/raport-testow.md` with exit codes 0/1/2 (`scripts/report.py:449`, `scripts/report.py:477`, `scripts/report.py:1176-1213`) — host CLI driven by `gh` against GitHub, not reachable through browser, HTTP targets or stores.
- Refusal to replace a `reports/ci/` directory without `.report-artifacts` and removal of a stale `reports/raport-testow.md` before run selection (`scripts/report.py:1182-1192`) — local filesystem behaviour of a host script.
- `E2E_RUN` / `--e2e-run` validation rejecting non-digit values with exit code 2 (`scripts/report.py:1147-1150`, `scripts/report.py:1161-1167`) — command-line argument parsing on the host.
- `make unit` writing `reports/junit-unit.xml` including `scripts/tests` (`Makefile:40-44`, `pyproject.toml:43`) — local test-runner output, not an application behaviour.
- `unit` job uploading the `unit-reports` artifact even after failed tests (`.github/workflows/ci.yml:56-63`) — GitHub Actions workflow behaviour, observable only on a pushed commit's CI run.
- README and `docs/architektura.md` describing `make report` — documentation, no runtime behaviour.
