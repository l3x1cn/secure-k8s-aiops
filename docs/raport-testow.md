# Raport testów

Raport z `make report` (`scripts/report.py`, T31): wyniki testów, skany Trivy i ewaluacja detekcji z artefaktów przebiegów GitHub Actions jednego commitu oraz mapa kryteriów odbioru na dowody. Tabelę „Przegląd” wypełniają recenzenci w kopii `docs/raport-testow.md`; resztę zmienia tylko generator.

- Commit: [`4ba0d9c`](https://github.com/l3x1cn/secure-k8s-aiops/commit/4ba0d9c4d42b28ffdfce65e0cf61d1a2da67e53b).
- E2E: [przebieg 52608010256](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010256), 2026-12-29 20:32 UTC, gałąź `main`, zdarzenie `push`, próba 1: `success`.
- CI: [przebieg 52608010480](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010480), 2026-12-29 20:32 UTC: `success`.
- Images: [przebieg 52608010333](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010333), 2026-12-29 20:32 UTC: `success`.
- Wygenerowano: 2026-12-29 21:49 UTC.
- Wynik: wszystkie kryteria spełnione, bez problemów.

## Kryteria odbioru

Pięć kryteriów odbioru z [karty projektu](../docs/karta-projektu.md#kryteria-odbioru--dowód) (KO1–KO5) i cztery wymogi bezpieczeństwa z [modelu zagrożeń](../docs/bezpieczenstwo.md#wymogi-bezpieczeństwa-mvp) (W1–W4). Kryterium wymaga co najmniej jednego zaliczenia na selektor, żadnego błędu ani niezaliczenia i `success` każdego wskazanego joba. Liczą się tylko wyniki z tych jobów. Dla selektora funkcji wszystkie dopasowane warianty muszą być zaliczone; wskazane w tabeli warianty są obowiązkowe. W3 wymaga też zielonej bramki Trivy we wszystkich skanach, KO4 trzech zmierzonych opóźnień e-maili, a KO5 kompletu artefaktów raportu.

| Kryterium | Stan | Testy | Joby CI | Inne dowody |
|---|---|---|---|---|
| KO1 Powtarzalny manifest: `make down && make up` od zera na dwóch maszynach + zielony e2e w CI (T04, T28) | spełnione | [`tests/e2e/`](../tests/e2e/): zaliczone 3 z 3; [`tests/observability/`](../tests/observability/): zaliczone 29 z 30, pominięte 1; [`tests/security/`](../tests/security/): zaliczone 121 z 121 | [E2E · e2e](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010256/job/162790663277): `success` | [dwa przebiegi `make down && make up` od zera na maszynie R1 (T04)](https://github.com/l3x1cn/secure-k8s-aiops/issues/4#issuecomment-6664569509); [świeży klaster `make down && make up` na drugiej maszynie (T18)](https://github.com/l3x1cn/secure-k8s-aiops/pull/57#issuecomment-6795148936) |
| KO2 Odmowa połączenia: test `intruder → orders` i przepływ `DROPPED (POLICY_DENIED)` w Hubble (T12, T26) | spełnione | [`tests/security/test_network_policies.py::test_intruder_to_orders_is_denied`](../tests/security/test_network_policies.py): zaliczone 1 z 1; [`tests/security/test_network_policies.py::test_hubble_shows_policy_denied_intruder_to_orders`](../tests/security/test_network_policies.py): zaliczone 1 z 1 | [E2E · e2e](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010256/job/162790663277): `success` | [zrzut Hubble UI: intruder → orders `dropped` (T12)](../docs/img/hubble-intruder-orders-dropped.png) |
| KO3 Obserwowalność: dashboardy Platforma, Bezpieczeństwo i AIOps; logi i zdarzenia w Loki (T16, T17, T22) | spełnione | [`tests/observability/test_dashboards.py`](../tests/observability/test_dashboards.py): zaliczone 5 z 5; [`tests/observability/test_logs.py`](../tests/observability/test_logs.py): zaliczone 6 z 6; [`tests/observability/test_metrics.py`](../tests/observability/test_metrics.py): zaliczone 12 z 12 | [E2E · e2e](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010256/job/162790663277): `success` | [zrzut dashboardu Platforma](../docs/img/grafana-platforma.png); [zrzut dashboardu Bezpieczeństwo](../docs/img/grafana-bezpieczenstwo.png); [zrzut dashboardu AIOps](../docs/img/grafana-aiops.png); [logi i zdarzenia w Loki po `make down && make up` (T17)](https://github.com/l3x1cn/secure-k8s-aiops/issues/17#issuecomment-7098293796) |
| KO4 Alert: e-maile `PolicyDeniedConnections`, `AnomalyDetected` i `IncidentConfirmed` w Mailpit (T19, T24, T25, T27) | spełnione | [`tests/e2e/test_alert_flow.py::test_s1_sends_anomaly_detected_email`](../tests/e2e/test_alert_flow.py): zaliczone 1 z 1; [`tests/e2e/test_alert_flow.py::test_intruder_scan_sends_policy_denied_email`](../tests/e2e/test_alert_flow.py): zaliczone 1 z 1; [`tests/e2e/test_alert_flow.py::test_intruder_scan_sends_incident_confirmed_email`](../tests/e2e/test_alert_flow.py): zaliczone 1 z 1 | [E2E · e2e](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010256/job/162790663277): `success` | opóźnienia e-maili od pierwszego polecenia: AnomalyDetected 156,2 s; PolicyDeniedConnections 128,0 s; IncidentConfirmed 107,1 s |
| KO5 Raport testów: `docs/raport-testow.md`: wyniki testów, skany Trivy, ewaluacja detekcji (T31) | spełnione | [`scripts/tests/test_report.py`](../scripts/tests/test_report.py): zaliczone 38 z 38 | [CI · unit](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010480/job/162790663772): `success` | [Wyniki testów](#wyniki-testów); [Skany Trivy](#skany-trivy); [Ewaluacja detekcji](#ewaluacja-detekcji); [generator `scripts/report.py`](../scripts/report.py) |
| W1 Ograniczenie uprawnień: konta usług bez tokenu API i bez bindingów; role zespołu tylko do odczytu, bez secrets i exec; PSA `restricted` i securityContext (T11, T13) | spełnione | [`tests/security/test_rbac.py::test_own_pods_have_no_service_account_token`](../tests/security/test_rbac.py): zaliczone 1 z 1; [`tests/security/test_rbac.py::test_service_accounts_have_no_rbac_bindings`](../tests/security/test_rbac.py): zaliczone 1 z 1; [`tests/security/test_rbac.py::test_permission_matrix`](../tests/security/test_rbac.py): zaliczone 77 z 77; [`tests/security/test_rbac.py::test_permission_matrix[developer-get-secrets-shop]`](../tests/security/test_rbac.py): zaliczone 1 z 1; [`tests/security/test_rbac.py::test_permission_matrix[developer-list-secrets-shop]`](../tests/security/test_rbac.py): zaliczone 1 z 1; [`tests/security/test_rbac.py::test_permission_matrix[developer-create-pods/exec-shop]`](../tests/security/test_rbac.py): zaliczone 1 z 1; [`tests/security/test_rbac.py::test_permission_matrix[developer-get-secrets-loadgen]`](../tests/security/test_rbac.py): zaliczone 1 z 1; [`tests/security/test_rbac.py::test_permission_matrix[developer-list-secrets-loadgen]`](../tests/security/test_rbac.py): zaliczone 1 z 1; [`tests/security/test_rbac.py::test_permission_matrix[developer-create-pods/exec-loadgen]`](../tests/security/test_rbac.py): zaliczone 1 z 1; [`tests/security/test_rbac.py::test_permission_matrix[developer-get-secrets-aiops]`](../tests/security/test_rbac.py): zaliczone 1 z 1; [`tests/security/test_rbac.py::test_permission_matrix[developer-list-secrets-aiops]`](../tests/security/test_rbac.py): zaliczone 1 z 1; [`tests/security/test_rbac.py::test_permission_matrix[developer-create-pods/exec-aiops]`](../tests/security/test_rbac.py): zaliczone 1 z 1; [`tests/security/test_rbac.py::test_permission_matrix[sre-get-secrets-shop]`](../tests/security/test_rbac.py): zaliczone 1 z 1; [`tests/security/test_rbac.py::test_permission_matrix[sre-list-secrets-klaster]`](../tests/security/test_rbac.py): zaliczone 1 z 1; [`tests/security/test_rbac.py::test_permission_matrix[sre-create-pods/exec-shop]`](../tests/security/test_rbac.py): zaliczone 1 z 1; [`tests/security/test_rbac.py::test_team_roles_are_read_only`](../tests/security/test_rbac.py): zaliczone 1 z 1; [`tests/security/test_pod_security.py`](../tests/security/test_pod_security.py): zaliczone 5 z 5; [`tests/security/test_pod_security.py::test_privileged_pod_is_rejected[shop]`](../tests/security/test_pod_security.py): zaliczone 1 z 1; [`tests/security/test_pod_security.py::test_privileged_pod_is_rejected[loadgen]`](../tests/security/test_pod_security.py): zaliczone 1 z 1; [`tests/security/test_pod_security.py::test_privileged_pod_is_rejected[aiops]`](../tests/security/test_pod_security.py): zaliczone 1 z 1; [`tests/security/test_pod_security.py::test_privileged_pod_is_rejected[intruder]`](../tests/security/test_pod_security.py): zaliczone 1 z 1; [`tests/security/test_pod_security.py::test_own_containers_are_hardened`](../tests/security/test_pod_security.py): zaliczone 1 z 1 | [E2E · e2e](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010256/job/162790663277): `success` | [zrzut dashboardu Bezpieczeństwo: odmowy RBAC i Pod Security (403)](../docs/img/grafana-bezpieczenstwo.png) |
| W2 Brak publicznych sekretów: sekrety tworzone przy wdrożeniu; gitleaks na całej historii w CI i w pre-commit (T04, T06, T14) | spełnione | [`tests/security/test_secrets.py`](../tests/security/test_secrets.py): zaliczone 3 z 3 | [CI · secrets](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010480/job/162790663957): `success`; [E2E · e2e](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010256/job/162790663277): `success` | [testowy PR #45 z fałszywym kluczem AWS zablokowany przez job `secrets`](https://github.com/l3x1cn/secure-k8s-aiops/pull/45); [commit z fałszywym kluczem zablokowany przez pre-commit (T14)](https://github.com/l3x1cn/secure-k8s-aiops/issues/14#issuecomment-6787461751) |
| W3 Skan obrazów: `trivy image --ignore-unfixed --severity CRITICAL,HIGH` przed publikacją; `trivy config deploy/` (T15) | spełnione | — | [Images · push (anomaly-detector)](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010333/job/162790663636): `success`; [Images · push (fault-runner)](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010333/job/162790662917): `success`; [Images · push (frontend)](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010333/job/162790663667): `success`; [Images · push (orders)](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010333/job/162790663291): `success`; [CI · manifests](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010480/job/162790663275): `success` | bramka Trivy zielona w 5 skanach ([Skany Trivy](#skany-trivy)); [testowy PR #62 z `FROM python:3.8-slim` zablokowany przez bramkę Trivy](https://github.com/l3x1cn/secure-k8s-aiops/pull/62) |
| W4 Test niedozwolonego połączenia: default-deny w shop, loadgen i aiops; odrzucenie widoczne w Hubble; alert `PolicyDeniedConnections` (T12, T19, T26, T27) | spełnione | [`tests/security/test_network_policies.py::test_namespace_has_default_deny`](../tests/security/test_network_policies.py): zaliczone 3 z 3; [`tests/security/test_network_policies.py::test_namespace_has_default_deny[shop]`](../tests/security/test_network_policies.py): zaliczone 1 z 1; [`tests/security/test_network_policies.py::test_namespace_has_default_deny[loadgen]`](../tests/security/test_network_policies.py): zaliczone 1 z 1; [`tests/security/test_network_policies.py::test_namespace_has_default_deny[aiops]`](../tests/security/test_network_policies.py): zaliczone 1 z 1; [`tests/security/test_network_policies.py::test_intruder_to_orders_is_denied`](../tests/security/test_network_policies.py): zaliczone 1 z 1; [`tests/security/test_network_policies.py::test_intruder_to_unlisted_pod_is_denied`](../tests/security/test_network_policies.py): zaliczone 3 z 3; [`tests/security/test_network_policies.py::test_intruder_to_unlisted_pod_is_denied[shop]`](../tests/security/test_network_policies.py): zaliczone 1 z 1; [`tests/security/test_network_policies.py::test_intruder_to_unlisted_pod_is_denied[loadgen]`](../tests/security/test_network_policies.py): zaliczone 1 z 1; [`tests/security/test_network_policies.py::test_intruder_to_unlisted_pod_is_denied[aiops]`](../tests/security/test_network_policies.py): zaliczone 1 z 1; [`tests/security/test_network_policies.py::test_hubble_shows_policy_denied_intruder_to_orders`](../tests/security/test_network_policies.py): zaliczone 1 z 1; [`tests/e2e/test_alert_flow.py::test_intruder_scan_sends_policy_denied_email`](../tests/e2e/test_alert_flow.py): zaliczone 1 z 1 | [E2E · e2e](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010256/job/162790663277): `success` | [test mutacyjny `tests/security/mutation_check.sh` dla `shop/default-deny` (T26)](https://github.com/l3x1cn/secure-k8s-aiops/issues/26#issuecomment-7067155132); [zrzut Hubble UI](../docs/img/hubble-intruder-orders-dropped.png) |

## Wyniki testów

Testy jednostkowe (`make unit`) z artefaktu `unit-reports` joba `unit` w CI i testy na klastrze z artefaktu `e2e-reports` joba `e2e` (`junit-test-s1.xml` i `junit-test.xml`). Pakiet to katalog z testami jednostkowymi albo katalog w `tests/`.

| Pakiet | Job | Testy | Zaliczone | Niezaliczone | Błędy | Pominięte | Czas |
|---|---|---|---|---|---|---|---|
| `aiops` | [CI · unit](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010480/job/162790663772) | 189 | 189 | 0 | 0 | 0 | 7,5 s |
| `chaos` | [CI · unit](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010480/job/162790663772) | 44 | 44 | 0 | 0 | 0 | 1,1 s |
| `libs/observability` | [CI · unit](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010480/job/162790663772) | 11 | 11 | 0 | 0 | 0 | 0,1 s |
| `scripts` | [CI · unit](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010480/job/162790663772) | 38 | 38 | 0 | 0 | 0 | 0,1 s |
| `services/frontend` | [CI · unit](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010480/job/162790663772) | 10 | 10 | 0 | 0 | 0 | 0,1 s |
| `services/orders` | [CI · unit](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010480/job/162790663772) | 65 | 65 | 0 | 0 | 0 | 2,5 s |
| `tests/e2e` | [E2E · e2e](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010256/job/162790663277) | 3 | 3 | 0 | 0 | 0 | 296,1 s |
| `tests/observability` | [E2E · e2e](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010256/job/162790663277) | 30 | 29 | 0 | 0 | 1 | 67,9 s |
| `tests/security` | [E2E · e2e](https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/52608010256/job/162790663277) | 121 | 121 | 0 | 0 | 0 | 112,1 s |
| Razem |  | 511 | 510 | 0 | 0 | 1 | 487,5 s |

Niezaliczone i błędy:

Brak.

Pominięte:

- `tests/observability/test_traffic.py::test_frontend_rate_oscillates_with_30_minute_period`: Locust działa za krótko&#58; godzina ruchu będzie za 22 min

## Skany Trivy

Bramka Trivy (`scripts/trivy.sh`, T15) w jobach `push (<obraz>)` przebiegu Images i w jobie `manifests` przebiegu CI blokuje znaleziska HIGH i CRITICAL. Obrazy skanuje się z `--ignore-unfixed`, więc liczby obejmują tylko podatności z dostępną poprawką; wyjątki z `.trivyignore` są już pominięte. Trivy 0.76.0.

| Obraz | Skanowany obraz | System | CRITICAL | HIGH | MEDIUM | LOW | UNKNOWN | Sekrety | Bramka |
|---|---|---|---|---|---|---|---|---|---|
| anomaly-detector | `ghcr.io/l3x1cn/secure-k8s-aiops/anomaly-detector:sha-4ba0d9c` | debian 13&#46;8 | 0 | 0 | 1 | 0 | 0 | 0 | zielona |
| fault-runner | `ghcr.io/l3x1cn/secure-k8s-aiops/fault-runner:sha-4ba0d9c` | debian 13&#46;8 | 0 | 0 | 0 | 0 | 0 | 0 | zielona |
| frontend | `ghcr.io/l3x1cn/secure-k8s-aiops/frontend:sha-4ba0d9c` | debian 13&#46;8 | 0 | 0 | 1 | 0 | 0 | 0 | zielona |
| orders | `ghcr.io/l3x1cn/secure-k8s-aiops/orders:sha-4ba0d9c` | debian 13&#46;8 | 0 | 0 | 1 | 0 | 0 | 0 | zielona |

| Manifesty | Pliki | CRITICAL | HIGH | MEDIUM | LOW | Bramka |
|---|---|---|---|---|---|---|
| `deploy/` | 27 | 0 | 0 | 11 | 7 | zielona |

Liczby manifestów to niezaliczone kontrole (status `FAIL`).

## Ewaluacja detekcji

Raport `aiops.evaluate` (T30) z kroku „Ewaluacja detekcji (T30)” przebiegu E2E: scenariusze S1, S3 i S7 z przerwą 4 min (`chaos/run.py --scenarios S1,S3,S7 --gap 4m`). Wynik nie jest bramką jakości: okno S7 kończy się po końcu przebiegu (`truncated_windows`), a alerty z testów mogą jeszcze trwać na starcie S1. Ewaluację S1–S7 w dwóch pełnych przebiegach opisuje [docs/detekcja.md](../docs/detekcja.md#ewaluacja-na-klastrze-t30).

### Ewaluacja detekcji: przebieg e2e

- Commit: `4ba0d9c4d42b28ffdfce65e0cf61d1a2da67e53b`.
- Oceniany zakres: 2026-12-29 21:23:16 – 2026-12-29 21:48:16 UTC (0,42 h); liczą się alerty z początkiem w tym zakresie.
- Wykrycie: pierwszy początek alertu detektora dla usługi docelowej w [start, end + 5 min]; fałszywy alarm: początek alertu poza wszystkimi oknami [start − 1 min, end + 5 min]; alert detektora: okres, w którym działa (firing) co najmniej jeden jego alert tej samej usługi.
- Detektory: rules (`detector="rules"`), ml (`detector="ml"`), hybrid-or (rules lub ml), hybrid-and (`detector="hybrid"`, IncidentConfirmed).
- Uwaga: okno wykrycia kończy się po końcu przebiegu dla: S7; alerty z początkiem po 2026-12-29 21:48:16 nie są liczone.

#### Miary

| Detektor | Wykryte | Recall | Precision | F1 | Średnie opóźnienie | Alerty | Fałszywe alarmy | Fałszywe alarmy / h |
|---|---|---|---|---|---|---|---|---|
| rules | 2 z 3 | 0,67 | 1,00 | 0,80 | 128 s | 3 | 0 | 0,00 |
| ml | 3 z 3 | 1,00 | 1,00 | 1,00 | 128 s | 5 | 0 | 0,00 |
| hybrid-or | 3 z 3 | 1,00 | 1,00 | 1,00 | 113 s | 5 | 0 | 0,00 |
| hybrid-and | 2 z 3 | 0,67 | 1,00 | 0,80 | 137 s | 3 | 0 | 0,00 |

#### Wykrycia według scenariusza

Opóźnienie od początku okna i alerty źródłowe, które rozpoczęły alert detektora; „—” = brak wykrycia. W nawiasie: alert detektora usługi docelowej, który trwał już na starcie okna, i alerty, które w oknie wykrycia były w stanie pending i nie przeszły w firing.

| Scenariusz | Cel | rules | ml | hybrid-or | hybrid-and |
|---|---|---|---|---|---|
| S1 cpu | orders | — (pending: HighCPU) | 128 s: AnomalyDetected | 128 s: AnomalyDetected | — |
| S3 errors | orders | 173 s: HighErrorRate | 128 s: AnomalyDetected | 128 s: AnomalyDetected | 182 s: IncidentConfirmed |
| S7 scan | orders | 83 s: PolicyDeniedConnections | 128 s: AnomalyDetected | 83 s: PolicyDeniedConnections | 92 s: IncidentConfirmed |

#### Alerty detektorów

| Detektor | Usługa | Początek | Koniec | Alerty | Scenariusz |
|---|---|---|---|---|---|
| rules | frontend | 2026-12-29 21:38:08 | 2026-12-29 21:39:08 | HighErrorRate | S3 |
| rules | orders | 2026-12-29 21:38:08 | 2026-12-29 21:39:08 | HighErrorRate | S3 |
| rules | orders | 2026-12-29 21:43:38 | 2026-12-29 21:45:08 | PolicyDeniedConnections | S7 |
| ml | frontend | 2026-12-29 21:29:23 | 2026-12-29 21:31:53 | AnomalyDetected | S1 |
| ml | orders | 2026-12-29 21:29:23 | 2026-12-29 21:31:53 | AnomalyDetected | S1 |
| ml | orders | 2026-12-29 21:37:23 | 2026-12-29 21:38:53 | AnomalyDetected | S3 |
| ml | frontend | 2026-12-29 21:37:53 | 2026-12-29 21:38:53 | AnomalyDetected | S3 |
| ml | orders | 2026-12-29 21:44:23 | 2026-12-29 21:44:53 | AnomalyDetected | S7 |
| hybrid-or | frontend | 2026-12-29 21:29:23 | 2026-12-29 21:31:53 | AnomalyDetected | S1 |
| hybrid-or | orders | 2026-12-29 21:29:23 | 2026-12-29 21:31:53 | AnomalyDetected | S1 |
| hybrid-or | orders | 2026-12-29 21:37:23 | 2026-12-29 21:39:08 | AnomalyDetected, HighErrorRate | S3 |
| hybrid-or | frontend | 2026-12-29 21:37:53 | 2026-12-29 21:39:08 | AnomalyDetected, HighErrorRate | S3 |
| hybrid-or | orders | 2026-12-29 21:43:38 | 2026-12-29 21:45:08 | AnomalyDetected, PolicyDeniedConnections | S7 |
| hybrid-and | frontend | 2026-12-29 21:38:18 | 2026-12-29 21:38:48 | IncidentConfirmed | S3 |
| hybrid-and | orders | 2026-12-29 21:38:18 | 2026-12-29 21:38:48 | IncidentConfirmed | S3 |
| hybrid-and | orders | 2026-12-29 21:43:48 | 2026-12-29 21:44:48 | IncidentConfirmed | S7 |

## Przegląd

Kryterium akceptacji T31: raport przeglądają wszystkie cztery role zespołu z [karty projektu](../docs/karta-projektu.md#zespół). Recenzent wpisuje osobę, datę i link do swojej recenzji albo komentarza w PR.

| Rola | Osoba | Data | Recenzja |
|---|---|---|---|
| R1 Platforma i lider techniczny | Michal S. | 2026-12-30 | [komentarz](https://github.com/l3x1cn/secure-k8s-aiops/pull/107#issuecomment-8212972145) |
| R2 Bezpieczeństwo | Michal S. | 2026-12-30 | [komentarz](https://github.com/l3x1cn/secure-k8s-aiops/pull/107#issuecomment-8212972145) |
| R3 Obserwowalność (SRE) | | | |
| R4 AI/ML | | | |
