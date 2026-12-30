# Model zagrożeń i macierz kontroli

Dokument opisuje, przed czym broni się platforma, jakimi kontrolami i jakim testem automatycznym każdą z nich sprawdzamy (T07). Stan na 16.12.2026 (`main` po T29 i T30). Kolumna „Stan” mówi, czy kontrolę już sprawdzono, czy test dojdzie w podanym zadaniu; od T30 żaden wiersz nie czeka na zadanie.

Zadanie, które dodaje zasób, przepływ sieciowy, sekret, obraz albo uprawnienie, aktualizuje macierz w tym samym PR. Zaakceptowane ryzyko dopisuje się do „Ryzyk szczątkowych” z uzasadnieniem i warunkiem powrotu do tematu.

## Zakres i założenia

- Platforma działa na klastrze kind na laptopie albo runnerze CI. Porty z hosta (`extraPortMappings`) słuchają tylko na `127.0.0.1`. Overlay `cloud` (T29) jest gotowy i walidowany w CI (`make manifests`), ale nic go jeszcze nie wdraża. W wyrenderowanych manifestach frontend jest jedynym Service typu `LoadBalancer`; nie ma usług typu `NodePort` ani jawnego `spec.ports[].nodePort`. Po wdrożeniu API przydzieli port węzła dla LoadBalancera. W T33 wybierzemy adres publiczny albo wewnętrzny i sprawdzimy, czy ruch bezpośrednio na port węzła nie omija ograniczeń LoadBalancera. Ryzyka, które zmienia wdrożenie w chmurze, mają w „Ryzykach szczątkowych” warunek powrotu T33.
- Repozytorium i pakiety w GHCR są publiczne.
- Dane są syntetyczne, bez danych osobowych.
- Poza zakresem: przejęcie systemu hosta, GitHuba albo rejestru GHCR jako usług oraz ataki fizyczne. DoS opisujemy tylko tam, gdzie zakłóca detekcję.

## Zasoby

| ID | Zasób | Gdzie | Co tracimy po przejęciu |
|---|---|---|---|
| A1 | Dane zamówień | pamięć procesu `orders` (shop) | poufność i integralność jedynych danych biznesowych |
| A2 | Tokeny: `orders-api-token`, `fault-token`, `grafana-admin` | Secrety w shop, loadgen, monitoring (sekcja „Sekrety” w [architekturze](architektura.md#sekrety)) | `orders-api-token` daje pełny dostęp do API zamówień; `fault-token` pozwala wywołać awarie (CPU, pamięć, crash) |
| A3 | API klastra | kube-apiserver | odczyt sekretów, `exec` w podach i tworzenie podów to pełna kontrola nad klastrem |
| A4 | Obrazy i łańcuch budowy | GHCR, Dockerfile, GitHub Actions, `uv.lock`, `mise.lock`, charty Helm | kod atakującego uruchomiony w każdym wdrożeniu |
| A5 | Sygnały detekcji | metryki, logi, alerty, model ML | atak niewidoczny albo zalew fałszywych alarmów |

## Aktorzy

| ID | Aktor | Punkt wejścia | Co może | W projekcie |
|---|---|---|---|---|
| U1 | Użytkownik zewnętrzny | frontend (`localhost:8080`, NodePort 30080; w chmurze LoadBalancer) | dowolne żądania HTTP do frontendu | Locust, `fault-runner spike` |
| U2 | Przejęty pod | kod wykonany w dowolnym podzie, np. przez lukę we frontendzie albo złośliwą zależność | połączenia sieciowe z wnętrza klastra, odczyt plików poda, skan portów | pod `intruder` w namespace intruder (scenariusz S7) |
| U3 | Nieuważny deweloper | commit i PR | sekret w commicie, osłabiony manifest (privileged, `resources: ["*"]`, usunięta polityka) | testowe PR #45 (fałszywy klucz AWS), #46 (błędny manifest), #50 (zepsuty Dockerfile) |
| U4 | Łańcuch dostaw | zależności PyPI, obrazy bazowe i dostawców, akcje GitHub, narzędzia CLI, charty | złośliwy kod w budowie albo w działającym podzie | kompromitacja `trivy-action` i Trivy 0.69.4 (CVE-2026-33634) |

Granice zaufania i miejsca, w których działają kontrole:

```mermaid
flowchart LR
    U1["U1 użytkownik"] -->|"127.0.0.1:8080"| fe
    U3["U3 deweloper"] -->|"PR: ruleset, CI, gitleaks"| repo[("repozytorium")]
    U4["U4 łańcuch dostaw"] -->|"piny SHA i digest, Dependabot, Trivy"| repo
    repo -->|"images.yml, tylko main"| ghcr[("GHCR")]
    ghcr --> kind
    subgraph kind["klaster kind"]
        subgraph shop["shop · restricted · default-deny"]
            fe["frontend"] -->|"Bearer token"| ord["orders"]
        end
        fr["loadgen/fault-runner"] -->|"X-Fault-Token"| ord
        intr["U2 intruder"] -.->|"POLICY_DENIED"| ord
        api["API klastra"]
    end
    fe -.->|"brak tokenu SA"| api
```

## Zagrożenia

| ID | Zagrożenie | Aktor | Zasób | Przykład |
|---|---|---|---|---|
| Z1 | Ruch boczny | U2 | A1, A2 | przejęty pod łączy się z orders albo skanuje porty usług (S7) |
| Z2 | Eksfiltracja | U2 | A1, A2 | przejęty frontend albo orders wysyła dane do internetu |
| Z3 | Eskalacja uprawnień | U2, U3 | A3 | token ServiceAccount w podzie użyty wobec API; kontener z rootem albo `privileged` jako droga na węzeł; zbyt szeroka rola zespołu |
| Z4 | Wyciek sekretu | U3, U2 | A2 | token w commicie publicznego repozytorium, w manifeście, w logu albo czytelny przez rolę zespołu |
| Z5 | Podatny lub złośliwy obraz | U4, U3 | A4 | obraz bazowy z CVE, przejęta akcja CI, nadpisany tag w GHCR |
| Z6 | Nadużycie endpointów awarii | U1, U2 | A1, A5 | wywołanie `/faults/crash` albo `/faults/memory` przez kogoś innego niż fault-runner |
| Z7 | Zakłócenie detekcji | U1 | A5 | losowe metody i ścieżki HTTP mnożą serie metryk; pamięć poda rośnie i daje fałszywą anomalię |

## Wymogi bezpieczeństwa MVP

Każdy z czterech wymogów z [karty projektu](karta-projektu.md#zakres-mvp) ma kontrolę i nazwany test automatyczny. Wszystkie testy z markerem `security` (`tests/security`) uruchamia `make test-security` (T26), wyniki w `reports/junit-security.xml` i `reports/security.html`. Razem z testami obserwowalności i e2e uruchamia je `make test` (T27), wyniki w `reports/junit-test.xml` i `reports/test.html`.

| Wymóg | Kontrola | Zadanie | Test automatyczny | Stan |
|---|---|---|---|---|
| W1 Ograniczenie uprawnień | konta usług bez tokenu API i bez bindingów; role zespołu tylko do odczytu, bez secrets i exec; PSA `restricted` i securityContext | T11, T13 | `tests/security/test_rbac.py::test_own_pods_have_no_service_account_token`, `::test_permission_matrix`, `::test_team_roles_are_read_only`; `tests/security/test_pod_security.py` | RBAC i test PSA działają |
| W2 Brak publicznych sekretów | sekrety tworzone przy wdrożeniu (`make secrets`); gitleaks na całej historii w CI; gitleaks w pre-commit | T04, T06, T14 | wymagany job CI `secrets` (`make gitleaks`; zablokował PR #45); `tests/security/test_secrets.py` | działa |
| W3 Skan obrazów | `trivy image --ignore-unfixed --severity CRITICAL,HIGH` przed publikacją; `trivy config deploy/` | T15 | `scripts/trivy.sh`: bramka w jobach `build` i `push` w `images.yml` (`push` publikuje dopiero po zielonej bramce) i w `make trivy-config` w jobie `manifests` w `ci.yml`; testowy PR z `FROM python:3.8-slim` zablokowany (PR #62, zamknięty bez scalania) | działa |
| W4 Test niedozwolonego połączenia | default-deny w shop, loadgen i aiops z jawną listą przepływów; odrzucenie widoczne w Hubble; alert `PolicyDeniedConnections` | T12, T19, T26, T27 | `tests/security/test_network_policies.py::test_intruder_to_orders_is_denied`, `::test_intruder_to_unlisted_pod_is_denied`, `::test_hubble_shows_policy_denied_intruder_to_orders`; `tests/security/mutation_check.sh`; `tests/e2e/test_alert_flow.py::test_intruder_scan_sends_policy_denied_email` (Mailpit odbiera e-mail w ciągu 5 min od pierwszego polecenia skanu) | działa |

## Macierz: zagrożenie → kontrola → zadanie → test

| Zagrożenie | Kontrola | Zadanie | Test automatyczny | Stan |
|---|---|---|---|---|
| Z1 Ruch boczny | default-deny dla ruchu przychodzącego i wychodzącego, tylko przepływy z [tablicy](architektura.md#przepływy-sieciowe) | T12, T18, T24, T26 | `tests/security/test_network_policies.py::test_namespace_has_default_deny`, `::test_intruder_to_unlisted_pod_is_denied` (pod bez własnej reguły w shop, loadgen i aiops), `::test_intruder_to_orders_is_denied`, `::test_orders_to_frontend_is_denied`, `::test_locust_to_orders_is_denied`, `::test_anomaly_detector_to_grafana_is_denied` (egress detektora poza DNS tylko do Prometheusa i Lokiego), `::test_allowed_flow` | działa |
| Z1 | test mutacyjny: bez `default-deny` w shop pada test odmowy połączenia do poda bez własnej reguły (frontend i orders mają własne polityki ingress, a `allow-dns` izoluje egress każdego poda w shop, więc ich testy odmowy przechodzą) | T26 | `tests/security/mutation_check.sh`: padają dokładnie `::test_intruder_to_unlisted_pod_is_denied[shop]` i `::test_namespace_has_default_deny[shop]`, a po przywróceniu polityki wszystkie testy sieci przechodzą | działa |
| Z1 | orders wymaga `Authorization: Bearer`, porównanie w stałym czasie (`hmac.compare_digest`) | T05 | `services/orders/tests/test_app.py::test_orders_reject_requests_without_valid_token` | działa |
| Z1 | wykrycie: alert `PolicyDeniedConnections`, cecha ML `service:policy_drops:rate1m` | T19, T24, T27 | `tests/e2e/test_alert_flow.py::test_intruder_scan_sends_policy_denied_email` (skan intrudera jak S7 → Mailpit odbiera e-mail w ciągu 5 min), `::test_intruder_scan_sends_incident_confirmed_email` (ten sam skan → flaga ML orders razem z alertem regułowym) | działa |
| Z1 | overlay `cloud` (T29) ma te same NetworkPolicy co bieżący `deploy/base` | T29 | wymagany job CI `manifests` (`make manifests`, `check_cloud` w `scripts/manifests.sh`: wynik `kustomize build` overlayu `cloud` po cofnięciu typu LoadBalancer frontendu i przypięcia obrazów projektu jest identyczny z bieżącym `deploy/base`; to kontrola manifestów, nie egzekwowania polityk przez CNI) | działa |
| Z2 Eksfiltracja | default-deny egress: pody w shop, loadgen i aiops nie łączą się z internetem | T12 | `tests/security/test_network_policies.py::test_egress_to_internet_is_denied` (pomijany bez wyjścia klastra do internetu) | działa |
| Z2 | wychodzący ruch poda jako cecha ML (`service:network_tx_bytes:rate1m`) | T16, T23, T30 | W eksportach Parquet obu [przebiegów T30](detekcja.md#ewaluacja-na-klastrze-t30) cecha `network_tx_bytes_rate1m` jest obecna w pełnych wierszach wejścia modelu dla `frontend`. Mediana z 5 min przed S6 → mediana w trakcie S6: R1 5 386 → 76 708 B/s (14,24×), R2 1 542 → 59 315 B/s (38,47×). Osobno: `aiops.evaluate` wykazał, że ml wykrył S6 w 2 z 2 przebiegów, ale nie wskazuje, która cecha przesądziła o wykryciu. S1–S7 nie symulują eksfiltracji i nie mierzą jej wykrycia. | działa |
| Z3 Eskalacja uprawnień | każdy własny workload na własnym ServiceAccount z `automountServiceAccountToken: false` i bez Role ani bindingów | T11 | `tests/security/test_rbac.py::test_service_account_does_not_automount_token`, `::test_own_pods_have_no_service_account_token`, `::test_service_accounts_have_no_rbac_bindings`, `::test_own_deployments_use_their_service_account` | działa |
| Z3 | role `developer` i `sre-readonly`: tylko get, list, watch; bez secrets, exec, attach, port-forward, proxy i `nodes/proxy` | T11 | `tests/security/test_rbac.py::test_permission_matrix`, `::test_team_roles_are_read_only`, `::test_sre_reads_every_listable_resource_except_secrets` | działa |
| Z3 | konto `monitoring/alloy` (T17): Role tylko z get, list, watch na pods i events w shop, loadgen, aiops i intruder, bez domyślnej ClusterRole chartu (odczyt secrets i configmaps w całym klastrze) | T17 | `tests/security/test_rbac.py::test_alloy_has_only_namespaced_read_rules` (reguły Role w czterech namespace'ach i brak ClusterRoleBinding konta), `::test_permission_matrix` (wiersze `sa:monitoring/alloy-…`) | działa |
| Z3 | PSA `restricted` (`enforce`, `warn`, `audit`) w shop, loadgen, aiops i intruder | T04, T13 | `tests/security/test_pod_security.py::test_privileged_pod_is_rejected` (`kubectl apply --dry-run=server` uprzywilejowanego poda kończy się błędem) | działa |
| Z3 | overlay `cloud` (T29) zachowuje etykiety PSA, konta usług i role zespołu z `deploy/base`; pody intruder i fault-runner nie dostają tokenu API przez automount ani przez wolumen projektowany | T29 | wymagany job CI `manifests` (`check_cloud`: PSA i RBAC porównuje z bieżącym `deploy/base` jak w wierszu Z1 dla `cloud`; niezależnie od bazy wymaga `automountServiceAccountToken: false` i braku projektowanego `serviceAccountToken` w szablonach `intruder/intruder` i `loadgen/fault-runner`) | działa |
| Z3 | securityContext: UID 10001, `readOnlyRootFilesystem`, `allowPrivilegeEscalation: false`, `drop: [ALL]`, `RuntimeDefault` | T05, T13 | `tests/security/test_pod_security.py::test_own_containers_are_hardened`; `trivy config deploy/` bez HIGH i CRITICAL (`scripts/trivy.sh config`, wymagany job CI `manifests`) | działa |
| Z3 | ruleset `main`: PR z jedną recenzją, bez force-push i usuwania, wymagane kontrole `lint`, `unit`, `secrets`, `manifests`, `images` | T06, T10 | wymagane kontrole CI (zablokowały PR #45, #46 i #50) | działa |
| Z4 Wyciek sekretu | sekrety z `openssl rand -hex 32` tworzone przez `make secrets`, bez zapisu na dysk i wypisywania | T04, T14 | `tests/security/test_secrets.py::test_deploy_files_have_no_secret_values`, `::test_overlays_render_no_secret_values`: w plikach `deploy/` i w wyniku `kustomize build` nie ma `kind: Secret` z `data` ani `stringData` | działa |
| Z4 | gitleaks na całej historii osiągalnej z HEAD | T06, T14 | wymagany job CI `secrets` (`make gitleaks`); `tests/security/test_secrets.py::test_history_has_no_leaks` | działa |
| Z4 | gitleaks w pre-commit blokuje commit lokalnie | T14 | — (ręcznie: commit z fałszywym kluczem, kryterium T14) | działa |
| Z4 | role zespołu bez dostępu do secrets | T11 | `tests/security/test_rbac.py::test_permission_matrix` | działa |
| Z5 Podatny lub złośliwy obraz | bramka Trivy dla obrazów budowanych w projekcie, wyniki SARIF w code scanning | T15 | `scripts/trivy.sh image` w jobach `build` i `push` w `images.yml`, job `sarif` (code scanning); testowy PR z `FROM python:3.8-slim` zablokowany (PR #62, zamknięty bez scalania) | działa |
| Z5 | obrazy bazowe (`python:3.13.16-slim`, `uv`) i BuildKit przypięte po digeście (pakiety Debiana aktualizuje budowa: `apt-get upgrade`, pip usunięty z obrazu); akcje przypięte po SHA (wymaga tego repozytorium); charty Helm po digeście; narzędzia z `mise.lock` z sumami kontrolnymi | T03, T06, T10, T15 | wymagane kontrole `images` i `unit` (`uv run --locked`); Helm przerywa instalację przy innym digeście | działa |
| Z5 | Dependabot z 7-dniowym cooldownem dla akcji i `uv.lock` | T06 | — (PR Dependabota przechodzi te same wymagane kontrole) | działa |
| Z5 | publikacja tylko z `main`; `packages: write` ma wyłącznie job `push` | T10 | wymagana kontrola `images` | działa |
| Z5 | overlay `cloud` (T29) przypina każdy obraz digestem, a obrazy projektu korzystają z wpisów `images:` z jednym tagiem `sha-<7 znaków>`, więc nadpisany tag w GHCR nie zmienia wdrożenia. Wspólny tag ma wskazywać jeden commit `main`, ale nie dowodzi pochodzenia obrazu: ten dowód ma dać podpisana atestacja (R6, T33) | T29 | wymagany job CI `manifests` (`check_cloud`: niezależnie od bazy każdy wyrenderowany obraz musi mieć digest SHA-256; wpisy `images:` muszą mieć wspólny `newTag` `sha-<7 znaków>` i digest, po jednym wpisie na obraz projektu z bieżącego `deploy/base`; po cofnięciu przypięć obrazy muszą odpowiadać bazie) | działa |
| Z6 Nadużycie awarii | `FAULTS_ENABLED=false` w `base`: `/faults/*` zwracają 404 | T08 | `services/orders/tests/test_faults.py::test_faults_are_404_when_disabled` | działa |
| Z6 | overlay `cloud` (T29) zostawia `FAULTS_ENABLED=false` z `deploy/base` | T29 | wymagany job CI `manifests` (`check_cloud`: niezależnie od porównania z bazą sprawdza, czy kontener orders w wyrenderowanym Deploymencie `shop/orders` ma dokładnie jeden wpis `FAULTS_ENABLED` o wartości `"false"`) | działa |
| Z6 | `X-Fault-Token` porównywany w stałym czasie; inny token niż do API zamówień | T08 | `services/orders/tests/test_faults.py::test_faults_reject_requests_without_valid_fault_token` | działa |
| Z6 | do orders łączy się z loadgen tylko pod z `role: fault-runner` | T12 | `tests/security/test_network_policies.py::test_allowed_flow` (fault-runner → orders), `::test_intruder_to_orders_is_denied` | działa |
| Z7 Zakłócenie detekcji | etykiety `method` i `route` z zamkniętego zbioru (`OTHER`, `unmatched`) | T05 | `libs/observability/tests/test_observability.py::test_unknown_methods_share_one_label`, `::test_unknown_paths_share_one_label` | działa |
| Z7 | magazyn orders ograniczony `MAX_ORDERS`, najstarsze zamówienia wypadają | T05 | `services/orders/tests/test_app.py::test_store_evicts_oldest_orders_over_limit` | działa |
| Z7 | alert krytyczny `IncidentConfirmed` tylko przy zgodzie reguł i ML | T25, T27 | `tests/rules/incident-confirmed.test.yaml` (`promtool test rules` w `make manifests`: alert `pending`, alert innej usługi ani nieświeża flaga ML nie dają incydentu); `tests/e2e/test_alert_flow.py::test_intruder_scan_sends_incident_confirmed_email` (skan intrudera po powrocie orders do stanu bazowego → Mailpit odbiera e-mail `[KRYTYCZNY]` w ciągu 5 min, w treści `PolicyDeniedConnections`) | działa |

## Ryzyka szczątkowe

| # | Ryzyko | Dlaczego akceptujemy | Kiedy wracamy |
|---|---|---|---|
| R1 | Namespace monitoring nie ma default-deny i ma PSA `privileged`. Loki (T17) przyjmuje zapisy i zapytania bez uwierzytelnienia (`auth_enabled: false`), więc każdy pod spoza shop, loadgen i aiops (intruder, monitoring, kube-system i inne namespace'y bez polityk egress) oraz anomaly-detector (`anomaly-detector-egress`, tylko :3100) może czytać logi i zdarzenia z shop, loadgen, aiops i intruder albo dopisać fałszywe wpisy. Pozostałe pody shop, loadgen i aiops nie sięgają Lokiego (default-deny egress, T12). Bezpośredni push (`/loki/api/v1/push`) z tysiącami różnych wartości etykiet wyczerpuje też limit 5000 aktywnych strumieni jedynego tenanta, a Loki odrzuca wtedy nowe strumienie wszystkich namespace'ów (np. pierwszy strumień `level="ERROR"` orders). Ten sam port :3100 obsługuje też `/ingester/shutdown` (zatrzymanie `loki-0`, a back-off kubeleta zostawia luki w zapisie) i `/flush`, a port memberlist :7946 nie ma uwierzytelnienia. API usuwania (`/loki/api/v1/delete`) jest wyłączone (`deletion_mode: disabled`), bo bez uwierzytelnienia pozwalałoby ukryć logi; retencja 72 h działa bez niego. Port klastra Alloy :12345 (protokół klastra, UI i endpointy debug) też nie ma TLS ani uwierzytelnienia. Każdy namespace zdarzeń czyta tylko jeden peer, więc obcy peer, który dołączy do klastra (np. z poda intruder), może przejąć zbieranie zdarzeń wybranych namespace'ów i zdarzenia (np. `BackOff`) nie trafią do Lokiego. | Charty z T16–T19 łączą się z wieloma celami w klastrze, a node-exporter i Alloy potrzebują dostępu do hosta. W monitoring nie ma własnego kodu projektu. Logi z kontraktu (`libs/observability`) nie zawierają tokenów ani treści zamówień; detektor (T24) bierze z Lokiego tylko kontekst do logu analizy, a alerty liczy z metryk. Przejęcie zbierania zdarzeń wymaga klienta protokołu klastra Alloy, a pod intruder ma limit pamięci 32 Mi. | wdrożenie w chmurze (T33): ingress NetworkPolicy dla :12345 tylko z podów Alloy albo TLS klastra (`--cluster.enable-tls`); polityka zablokuje też sprawdzanie peerów przez proxy API serwera, więc plan sprawdzania wymaga wtedy zmiany |
| R2 | node-exporter i Alloy działają z uprawnieniami do hosta. Ucieczka z ich kontenera daje węzeł. | Bez tego nie ma metryk węzła ani logów kontenerów. Wersje chartów są przypięte w `platform/versions.env`. node-exporter (T16): `hostNetwork`, `hostPID`, hostPath `/`, `/proc` i `/sys` tylko do odczytu, UID 65534, bez eskalacji uprawnień i bez capabilities (`deploy/observability/values/kube-prometheus-stack.yaml`). Alloy (T17): jedyny wolumen hosta to `/var/log` tylko do odczytu, bez `hostNetwork` i `hostPID`; UID 473 z grupą 0 zamiast roota (logi w `/var/log/pods` mają `0640 root:root` w katalogu `0750`), bez eskalacji uprawnień i bez capabilities, system plików kontenera tylko do odczytu; RBAC tylko na pods i events w czterech namespace'ach z logami (`deploy/observability/values/alloy.yaml`). | wdrożenie w chmurze (T33) |
| R3 | kind to nie produkcja. Wszystkie węzły to kontenery Dockera na jednym hoście, więc dostęp do Dockera to root w klastrze. Każdy członek zespołu ma lokalnie kubeconfig administratora z kind; role zespołu sprawdzamy tylko impersonacją. Ruch między podami nie jest szyfrowany (Cilium bez transparent encryption), a API nie zapisuje logów audytu. | Platforma demonstracyjna na laptopie, porty tylko na `127.0.0.1`. | wdrożenie w chmurze (T33) |
| R4 | Agent i operator Cilium działają w sieci hosta, więc NetworkPolicy ich nie obejmuje. Metryki na portach 9962, 9963 i 9965 są czytelne z każdego poda. | Metryki ujawniają nazwy namespace'ów i workloadów oraz liczniki przepływów. Nie zawierają danych zamówień ani tokenów. Ograniczenie wymagałoby polityk hosta Cilium (CRD), a używamy tylko `networking.k8s.io/v1`. | wdrożenie w chmurze (T33) |
| R5 | Obrazy dostawców (Cilium 1.20.3 z Envoy i Hubble UI, `kindest/node:v1.36.4`) mają podatności HIGH i CRITICAL bez nowszego wydania upstream (Trivy 0.76.0, 21.10.2026). `locustio/locust:2.47.0` (T18) ma podatności HIGH i CRITICAL poprawione w zależnościach, ale bez stabilnego wydania Locusta z tymi poprawkami (Trivy 0.76.0, 11.11.2026). | Klaster słucha tylko na `127.0.0.1`. Bramka Trivy (T15) obejmuje obrazy budowane w projekcie. Pod locust nie przyjmuje połączeń i łączy się tylko z frontendem (T12). | wydanie Cilium 1.20.4, nowszego obrazu `kindest/node` 1.36 albo stabilnego Locusta z poprawkami |
| R6 | Tag `sha-<7 znaków>` w GHCR jest mutowalny i niepodpisany. Osoba z uprawnieniem zapisu albo skradziony PAT może go nadpisać bez review ([Obrazy](architektura.md#obrazy)). Overlay `cloud` (T29) przypina digest, więc nadpisany tag go nie zmienia. Blok podbicia z README (ręcznie; `make manifests` nie odpytuje GHCR) sprawdza anonimowy dostęp do obrazu i odczytuje digest wskazywany przez tag, a wpisany digest sprawdza tylko review; nic nie weryfikuje, że obraz zbudował workflow z `main`. | Lokalnie wdrażamy obrazy `:dev` zbudowane z drzewa roboczego, nie z GHCR, a overlayu `cloud` nic jeszcze nie wdraża. | wdrożenie w chmurze (T33): podpisana atestacja (`actions/attest-build-provenance`) i `gh attestation verify` przed wdrożeniem |
| R7 | DNS to możliwy kanał eksfiltracji. Polityka `allow-dns` pozwala każdemu podowi pytać kube-dns, a CoreDNS przekazuje zapytania o domeny zewnętrzne dalej. | Filtrowanie nazw (`toFQDNs`) wymaga CRD Cilium, a używamy tylko `networking.k8s.io/v1`, żeby te same manifesty działały w chmurze (T29). | jeśli zespół zgodzi się na polityki specyficzne dla Cilium |
| R8 | Frontend nie ma uwierzytelnienia ani limitu żądań. W wyrenderowanych manifestach `cloud` (T29) jest jedynym Service typu `LoadBalancer`. Nie ma w nich usług typu `NodePort` ani jawnego `spec.ports[].nodePort`, ale API przydzieli port węzła dla LoadBalancera po wdrożeniu. Skok ruchu (S6) widzi tylko ML. | To demo sklepu. Orders ogranicza magazyn (`MAX_ORDERS`), więc ruch nie zjada pamięci bez końca. | wdrożenie w chmurze (T33): wybór adresu publicznego albo wewnętrznego, terminacja TLS przed frontendem (certyfikat na LoadBalancerze albo Gateway API z cert-manager) i weryfikacja, że frontend jest dostępny dla klientów tylko przez HTTPS; limit żądań przed LoadBalancerem i sprawdzenie, czy ruch bezpośrednio na port węzła nie omija jego ograniczeń; osobny port metryk poza Service `LoadBalancer` (Service `ClusterIP` dla `ServiceMonitor`) albo Gateway lub Ingress przekazujący z LoadBalancera tylko ścieżki aplikacji. Odbiór T33 potwierdza, że `/metrics` frontendu jest niedostępne przez LoadBalancer, a Prometheus nadal pobiera metryki z podów wewnątrz klastra. |
| R9 | Overlay `local` włącza `/faults/*`. Kto ma `fault-token` albo `exec` w podzie fault-runner, może wywołać awarię orders. | Awarie są potrzebne do uczenia i ewaluacji. Role zespołu nie mają `pods/exec`; w kind jest to uprawnienie administratora klastra. Overlay `cloud` (T29) zostawia `FAULTS_ENABLED=false` z `deploy/base`, więc `/faults/*` zwraca tam 404. `check_cloud` w `make manifests` wymaga `FAULTS_ENABLED=false` w `shop/orders` niezależnie od bazy. | gdy awarie miałyby działać poza overlayem `local` |
| R10 | Tokeny są statyczne i nie wygasają. `fault-token` ma tę samą wartość w shop i loadgen. | Klaster jest krótkotrwały (`make down && make up`). Rotacja to usunięcie Secretu, `make secrets` i restart podów. | wdrożenie w chmurze (T33) |
| R11 | Overlay `cloud` (T29) zawiera te same workloady co `local`, także intrudera (`curlimages/curl` w namespace intruder bez NetworkPolicy) i fault-runnera. W chmurze osoba z `exec` w podzie intrudera może użyć go do skanowania sieci klastra i połączeń z internetem. | Pody intruder i fault-runner są potrzebne do scenariuszy S6 i S7 (sam przebieg, z Grafaną dla `chaos/run.py`, należy do T33); `/faults/*` zwraca tam 404 (`FAULTS_ENABLED=false`). `check_cloud` niezależnie od bazy wymaga, by oba pody nie dostawały tokenu API przez automount ani przez wolumen projektowany. Role zespołu z `deploy/base/rbac` nie mają `pods/exec`; kontrakt porównuje je z bieżącą bazą. Kto ma `exec` w klastrze dostawcy, zależy od jego IAM, którego repozytorium nie opisuje. | wdrożenie w chmurze (T33), przed `kubectl apply` overlayu: przegląd, kto ma `pods/exec` w intruder i loadgen, i zasięgu sieciowego intrudera w tym klastrze |

## Przegląd

- Recenzja dokumentu: druga osoba z zespołu w PR (kryterium T07).
- [Raport testów](raport-testow.md) (T31, tag v1.0) mapuje kryteria odbioru i wymogi W1–W4 na testy z tej macierzy i ich wyniki w CI. Wiersz ze stanem „Tnn” zmienia się na „działa” w PR, który dodaje test.
- Odbiór T33: overlay wymaga CNI egzekwującego NetworkPolicy, ale obecny test telemetrii z [`tests/security/test_network_policies.py`](../tests/security/test_network_policies.py) wymaga też `svc/hubble-relay` w `kube-system`. Używamy Cilium z Hubble Relay albo jawnie dostosowujemy test telemetrii do wybranego CNI, zachowując testy odmowy połączeń.
- `tests/security/mutation_check.sh` usuwa politykę `shop/default-deny` w klastrze wskazanym przez `KUBE_CONTEXT`. Uruchamiamy go tylko na jednorazowym klastrze kind, nie do odbioru chmury. W T33 przeprowadzamy oddzielny przebieg testów bezpieczeństwa bez usuwania polityki; ewentualna mutacja wymaga osobnej zgody i izolowanego klastra.
