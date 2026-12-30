# secure-k8s-aiops

Bezpieczna platforma Kubernetes z obserwowalnością AI — projekt zespołowy.

Lokalny klaster kind z Cilium i Hubble, dwie usługi (frontend, orders), RBAC, NetworkPolicy, Pod Security, skan obrazów, metryki, logi i dashboardy oraz detekcja anomalii ML z alertami.

**Status:** zamknięte 20 z 36 zadań (platforma, bezpieczeństwo, metryki, logi); w toku eksport cech dla detektora (T20). Szczegóły: [docs/backlog.md](docs/backlog.md).

- Karta projektu: [docs/karta-projektu.md](docs/karta-projektu.md)
- Architektura i kontrakty (z diagramem): [docs/architektura.md](docs/architektura.md#diagram)
- Model zagrożeń i macierz kontroli: [docs/bezpieczenstwo.md](docs/bezpieczenstwo.md)
- Detekcja anomalii (metoda, próg, wyniki prototypu): [docs/detekcja.md](docs/detekcja.md)
- Raport testów i mapa kryteriów odbioru (v1.0): [docs/raport-testow.md](docs/raport-testow.md)
- Zadania: [Issues](https://github.com/l3x1cn/secure-k8s-aiops/issues), sprinty: [Milestones](https://github.com/l3x1cn/secure-k8s-aiops/milestones)
- Backlog (migawka Issues według sprintów): [docs/backlog.md](docs/backlog.md)
- Tablica: [GitHub Project](https://github.com/users/l3x1cn/projects/1)

## Wymagania

- Docker z co najmniej 8 GB pamięci:
  - **Linux:** Docker Engine. Dostęp bez sudo: `sudo usermod -aG docker $USER`, potem wyloguj się i zaloguj ponownie. `make images` wymaga Docker Buildx: pakiet `docker-buildx` (Arch, Ubuntu) albo `docker-buildx-plugin` (repozytorium Dockera).
  - **macOS:** Docker Desktop z co najmniej 8 GB RAM (Settings → Resources).
  - **Windows:** WSL2 z dystrybucją Linuksa (np. Ubuntu) i Docker Desktop z backendem WSL2. Pamięć dla WSL2 ustawia `memory=8GB` (lub więcej) w sekcji `[wsl2]` pliku `%UserProfile%\.wslconfig`. Repozytorium klonuj i wszystkie polecenia uruchamiaj w WSL.
- Linux i WSL2: limity inotify dla kind: `fs.inotify.max_user_watches` ≥ 524288, `fs.inotify.max_user_instances` ≥ 512. `make doctor` podaje polecenie naprawy.
- [mise](https://mise.jdx.dev/getting-started.html) 2026.10.25 lub nowsze, git, GNU make, bash, openssl.

## Przygotowanie środowiska

```bash
mise install                  # narzędzia w wersjach z mise.toml
make doctor                   # narzędzia, Docker bez sudo, pamięć Dockera, Docker Buildx, openssl, limity inotify
uv sync                       # Python 3.13 i zależności w .venv
uvx pre-commit@4.7.0 install  # hook gitleaks przed commitem (T14), raz po klonie
```

`make` używa narzędzi z `mise.toml` także bez aktywacji mise w powłoce. Poza `make` (np. `kubectl`, `uv sync`) aktywuj mise według [instrukcji](https://mise.jdx.dev/getting-started.html) albo poprzedzaj polecenia `mise exec --`.

Hook z `.pre-commit-config.yaml` przy każdym commicie uruchamia gitleaksa z `mise.toml` (`mise exec`) na zmianach w indeksie. Gdy znajdzie sekret, commit nie powstaje, a log pokazuje plik, linię i regułę z wartością `REDACTED`. Commit wymaga więc `mise` w PATH. Skrypt hooka wskazuje Pythona z cache uv: po `uv cache clean` hook kończy się błędem „`pre-commit` not found” i blokuje commit; wtedy powtórz `uvx pre-commit@4.7.0 install`. Całą historię i tak skanuje job CI `secrets` (`make gitleaks`).

## Klaster lokalny

```bash
make up      # cała platforma: kind z Cilium i Hubble, namespace'y, sekrety, Prometheus, Grafana, Loki i Alloy, obrazy :dev, aplikacje
make status  # węzły, release'y Helm i pody
make urls    # adresy usług na hoście
make down    # usuwa klaster razem ze wszystkim, co w nim działa
```

`make up` od zera trwa ok. 4 min (maszyna R3: 4 CPU, 7 GB RAM, obrazy bazowe w cache Dockera, obrazy kube-prometheus-stack pobierane do węzłów; przed T16 na maszynie R1 ok. 3 min). Ponowne `make up` na działającym klastrze niczego nie zmienia. Klaster kind `secure-k8s-aiops` ma kontekst kubectl `kind-secure-k8s-aiops`. Porty 8080, 3000 i 8025 na `127.0.0.1` muszą być wolne. Frontend: http://localhost:8080.

Kroki `make up` w tej kolejności; każdy działa też osobno:

```bash
make cluster        # kind (control-plane + 2 workery) z Cilium i Hubble
make secrets        # namespace'y i brakujące sekrety; wartości nie trafiają na dysk ani na ekran
make observability  # w monitoring (najpierw make secrets): kube-prometheus-stack (Prometheus, Alertmanager, Grafana), Loki i Alloy
make images         # obrazy :dev frontend, orders, fault-runner i anomaly-detector, załadowane do kind
make deploy         # overlay deploy/overlays/local (z ServiceMonitorami, regułami i Mailpit); czeka na gotowość Deploymentów
```

Grafana: http://localhost:3000, użytkownik `admin`, hasło wypisuje `make grafana-password` (losowe, z Secretu `monitoring/grafana-admin`, który tworzy `make secrets`).

Tag `:dev` się nie zmienia, więc po zmianie kodu usługi: `make images`, potem `kubectl -n <namespace> rollout restart deployment/<nazwa>`.

Port-forward (Ctrl+C kończy):

```bash
make hubble-ui     # Hubble UI: http://localhost:12000
make hubble-relay  # Hubble Relay na localhost:4245; w drugim terminalu: hubble observe --last 20
make prometheus    # Prometheus (od T16): http://localhost:9090
make alertmanager  # Alertmanager (od T16): http://localhost:9093
```

Testy na działającym klastrze (`make test`, `make test-security` i `tests/security/mutation_check.sh` same biorą narzędzia z mise; `uv run … pytest` potrzebuje kubectl, kustomize i hubble z mise w PATH); `tests/security/test_secrets.py` działa też bez klastra:

```bash
make test                                   # wszystkie testy na dedykowanym lokalnym klastrze kind (T27); odrzuca KUBE_CONTEXT bez prefiksu kind-; e2e, obserwowalność i bezpieczeństwo w jednym przebiegu, w tej kolejności; po rozgrzewce detektora, kolejny pełny przebieg najwcześniej 30 min po końcu poprzedniego (inaczej e2e pada z godziną ponowienia); wyniki w reports/junit-test.xml i reports/test.html
make test-security                          # testy z markerem security: RBAC (T11), NetworkPolicy (T12, T26), Pod Security (T13), sekrety (T14); wyniki w reports/junit-security.xml i reports/security.html
bash tests/security/mutation_check.sh       # test mutacyjny (T26, ok. 3–4 min): bez shop/default-deny musi paść test poda bez reguły; polityka wraca na końcu, logi w reports/mutation-check/
uv run --locked pytest tests/security       # te same testy bez raportów: konta usług, role zespołu, przepływy, pod bez reguły, odrzucenie poda uprzywilejowanego, securityContext podów, brak wartości sekretów w deploy/, gitleaks na historii HEAD
uv run --locked pytest tests/observability  # metryki (T16, T27): każdy aktywny cel Prometheusa w stanie up, cele aplikacji, Hubble, reguły service:* (ok. 1 min, ruch z fault-runner spike); logi i zdarzenia (T17, T27): źródło Loki w Grafanie, logi JSON frontend, orders i detektora, ERROR orders po fault errors, BackOff po dwóch fault crash (ok. 1 min; orders restartuje się dwa razy, e-mail PodRestarts); Alertmanager (T27): trasy do Mailpit lub odbiorcy null bez integracji, temat [KRYTYCZNY] dla IncidentConfirmed orders; ruch Locust (T18): okres ok. 30 min, pomijany przez pierwsze 65 min Locusta; dashboardy (T22): trzy dashboardy z tagiem secure-k8s-aiops, zapytania paneli bez błędu, dane paneli Platformy (do 3 min po make up); detektor (T24): etykieta service metryk aiops_*, gotowość po rozgrzewce (ten test pomijany przez TRAIN_WINDOW + 2 min od startu kontenera), zapytanie Lokiego o zdarzenia Warning
uv run --locked pytest tests/e2e            # przepływ alertu (T27): S1 → e-mail AnomalyDetected orders, potem skan intrudera jak S7 → e-maile PolicyDeniedConnections i [KRYTYCZNY] IncidentConfirmed orders; Mailpit musi odebrać każdy w ciągu 5 min od pierwszego polecenia; test nie uruchamia S1 ani skanu, jeśli model orders nie jest gotowy lub odpowiedni alert orders był niedawno aktywny
```

## Usługi

`frontend` i `orders` (FastAPI) słuchają na porcie 8080 i wymagają zmiennej `ORDERS_API_TOKEN`. Wspólny kod metryk i logów jest w `libs/observability`.

```bash
uv run pytest                                         # testy jednostkowe usług
docker build -f services/orders/Dockerfile -t ghcr.io/l3x1cn/secure-k8s-aiops/orders:dev .
ORDERS_API_TOKEN=dev uv run python -m frontend        # uruchomienie lokalne
```

Manifesty są w `deploy/base/{frontend,orders,fault-runner,locust,intruder,anomaly-detector}`, konta usług i role zespołu (RBAC) w `deploy/base/rbac`, a NetworkPolicy w `deploy/base/networkpolicies`; tag obrazów budowanych w projekcie ustawia overlay. Do klastra obrazy `:dev` buduje i ładuje `make images` (krok `make up`).

### Ruch (Locust)

`make deploy` uruchamia w loadgen Locusta bez interfejsu WWW. Ruch do frontendu rośnie i maleje z okresem 30 min (2–18 użytkowników, 70% `GET /`, 30% `POST /order`; szczegóły w [docs/architektura.md](docs/architektura.md#ruch-locust)). Profil jest w `deploy/base/locust/locustfile.py`; po zmianie wystarczy `make deploy`.

```bash
kubectl -n loadgen logs deploy/locust   # zmiany liczby użytkowników
```

W Prometheusie albo w Grafanie (Explore): `service:http_requests:rate1m{service="frontend"}`.

### Awarie (fault-runner)

`orders` przy `FAULTS_ENABLED=true` i `FAULT_TOKEN` udostępnia `/faults/*` (scenariusze S1–S5 w [docs/architektura.md](docs/architektura.md#scenariusze-awarii)). Klient `fault-runner` działa jako pod w namespace `loadgen`:

```bash
docker build -f chaos/Dockerfile -t ghcr.io/l3x1cn/secure-k8s-aiops/fault-runner:dev .
FR="kubectl -n loadgen exec deploy/fault-runner -- fault-runner"
$FR fault errors --seconds 180 --param ratio=0.5   # S3
$FR fault memory --param target_ratio=0.9          # S2, domyślnie 180 s
$FR stop                                           # koniec bieżącej awarii
$FR spike --users 50 --seconds 180                 # S6: skok ruchu na frontend
```

### Scenariusze awarii (chaos/run.py)

Orkiestrator uruchamia scenariusze S1–S7 przez `kubectl exec` w `loadgen/fault-runner` i `intruder/intruder` i zapisuje ich okna (etykiety prawdy do ewaluacji detekcji) w `reports/runs/<run-id>/` (poza git). Kontrakt: [docs/architektura.md](docs/architektura.md#scenariusze-awarii).

```bash
uv run --locked python chaos/run.py                                    # S1–S7, przerwa 10 min: ok. 1 h 41 min
uv run --locked python chaos/run.py --scenarios S1,S3,S7 --gap 4m --run-id e2e
cat reports/runs/e2e/labels.jsonl reports/runs/e2e/run.json            # okna i commit przebiegu
```

Przerwa `--gap` trwa przed każdym scenariuszem i po ostatnim. Każde okno dostaje w Grafanie adnotację z tagiem `scenario`, którą dashboardy Platforma, Bezpieczeństwo i AIOps pokazują jako czerwony region (podsekcja „Dashboardy (Grafana)” niżej). Ctrl+C zatrzymuje bieżący scenariusz (`fault-runner stop`, w S6 i S7 także proces w podzie), zamyka jego okno i kończy przebieg kodem 130.

### Alerty (Mailpit)

Alertmanager wysyła każdy alert e-mailem do Mailpit: http://localhost:8025 (UI, NodePort 30825). Alerty regułowe są w `deploy/observability/alert-rules.yaml`, a `AnomalyDetected` i alerty stanu detektora w `deploy/observability/ml-alert-rules.yaml`. Routing jest w `alertmanager.config` w `deploy/observability/values/kube-prometheus-stack.yaml` (zmiana: `make observability`). Opis i progi: [docs/architektura.md](docs/architektura.md#alerty). Cały przepływ do e-maila (S1 → `AnomalyDetected`, skan intrudera → `PolicyDeniedConnections` i `[KRYTYCZNY] … IncidentConfirmed` z `deploy/observability/hybrid-alert-rules.yaml`) sprawdza `tests/e2e/test_alert_flow.py` w `make test`.

```bash
# PolicyDeniedConnections: 2 min prób intruder → orders; e-mail po ok. 2 min
kubectl -n intruder exec deploy/intruder -- sh -c 'end=$(($(date +%s)+120)); while [ $(date +%s) -lt $end ]; do curl -s -o /dev/null -m 1 http://orders.shop.svc:8080/healthz; sleep 1; done'
# HighErrorRate: S3; wymaga ruchu HTTP (Locust z T18 albo fault-runner spike); e-mail po ok. 3–4 min
kubectl -n loadgen exec deploy/fault-runner -- fault-runner fault errors --seconds 180 --param ratio=0.5
curl -s 'localhost:8025/api/v1/search?query=subject:HighErrorRate'   # e-maile przez API Mailpit
# AnomalyDetected: S1 po rozgrzewce detektora (30 min od startu poda); e-mail po ok. 3 min (zmierzone 172–194 s)
uv run --locked python chaos/run.py --scenarios S1 --gap 1m
```

### Logi i zdarzenia (Loki)

Grafana Alloy (DaemonSet w monitoring) wysyła do Lokiego logi kontenerów i zdarzenia Kubernetes z shop, loadgen, aiops i intruder; Loki trzyma je 72 h. Przegląd w Grafanie: Explore, źródło Loki. Etykiety i pola: [docs/architektura.md](docs/architektura.md#kontrakt-metryk-i-logów).

- `{namespace="shop", container="orders"} | json | level="ERROR"`: błędy orders, np. po S3 (`fault errors`);
- `{job="loki.source.kubernetes_events", namespace="shop"} | json | type="Warning"`: zdarzenia Warning, np. `BackOff` po drugim `fault crash` w ciągu 10 min.

### Dashboardy (Grafana)

Po `make up` Grafana ma bez ręcznej konfiguracji trzy dashboardy (T22) z tagiem `secure-k8s-aiops`:

- [Platforma](http://localhost:3000/d/platforma): pody Ready, CPU i pamięć względem limitu, restarty, żądania/s, udział 5xx i p95 frontend i orders z progami alertów;
- [Bezpieczeństwo](http://localhost:3000/d/bezpieczenstwo): odrzucenia Hubble według powodu, źródła i celu, tempo `POLICY_DENIED` oraz odpowiedzi 403 serwera API: odmowy autoryzacji (np. odmowa RBAC dla `kubectl --as=dev --as-group=team:developers -n shop get secrets`) i odrzucenia przy obsłudze żądania (np. `kubectl apply --dry-run=server` poda z `privileged: true` w shop, odrzuconego przez Pod Security);
- [AIOps](http://localhost:3000/d/aiops): wynik anomalii względem progu i stan detektora (od T24), aktywne alerty, logi detektora, zdarzenia Warning.

Pliki JSON są w `deploy/observability/dashboards/`, a do Grafany trafiają przez `make deploy`. Zmian z UI Grafana w nich nie zapisuje, więc dashboard zmienia się w pliku JSON. Opis paneli: [docs/architektura.md](docs/architektura.md#dashboardy).

### Dane i cechy (aiops)

Pakiet `aiops` pobiera z Prometheusa 9 cech z reguł nagrywających `service:*` dla `frontend` i `orders` co 30 s i zapisuje je do Parquet w `aiops/data/` (poza git). Kontrakt ramki: [docs/architektura.md](docs/architektura.md#kontrakt-metryk-i-logów).

```bash
make prometheus   # drugi terminal: Prometheus na localhost:9090
uv run python -m aiops.export --from 2026-11-23T08:00:00Z --to 2026-11-23T10:00:00Z --out aiops/data/baseline.parquet
uv run jupyter nbconvert --to notebook --execute --inplace aiops/notebooks/02-eda.ipynb   # EDA (T20) na aiops/data/baseline.parquet, co najmniej 2 h ruchu
```

Eksport wypisuje JSON z zakresem, liczbą kroków na usługę, liczbą cech i najdłuższą luką (`max_gap_seconds`, w sekundach). Bez ruchu HTTP cechy `http_*` mają 0, a brak ewaluacji pozostałych reguł to NaN. Inny adres Prometheusa: `--prometheus-url`. Testy pakietu (`aiops/tests`: nagrane odpowiedzi Prometheusa, model i ewaluacja na danych syntetycznych) uruchamia `make unit`.

Model (T23) uczy się na pierwszych `TRAIN_WINDOW` danych każdej usługi (zmienna środowiska `<N>s` albo `<N>m`, domyślnie `30m`) i nie zapisuje modelu. `--detector zscore` wybiera kroczący z-score zamiast IsolationForest, a `--percentile` zmienia próg (domyślnie 99,5. percentyl wyników z rozgrzewki). Ocena przebiegu `chaos/run.py` potrzebuje eksportu od 30 min przed `start` z `reports/runs/<run-id>/run.json` do jego `end`; `aiops.score` wypisuje JSON z liczbą wykrytych scenariuszy (`detected`), fałszywymi alarmami na godzinę (`false_alarms_per_hour`), recall, precision, F1 i średnim opóźnieniem (`mean_delay_seconds`), odsetkiem kroków z flagą, opóźnieniem każdego wykrycia i trzema cechami o największym |z| każdego alertu. Wyniki na klastrze: [docs/detekcja.md](docs/detekcja.md#wyniki-na-klastrze-t23).

```bash
make prometheus   # drugi terminal: Prometheus na localhost:9090
uv run python -m aiops.export --from <start z run.json − 30 min> --to <end z run.json> --out aiops/data/<run-id>.parquet
uv run python -m aiops.train --data aiops/data/<run-id>.parquet   # okno rozgrzewki i próg każdej usługi
uv run python -m aiops.score --data aiops/data/<run-id>.parquet --labels reports/runs/<run-id>/labels.jsonl   # wykrycia, fałszywe alarmy na godzinę, cechy o największym |z|
```

### Detektor anomalii (anomaly-detector)

Po 30 min rozgrzewki od startu poda detektor w `aiops` ocenia co 30 s najnowszy punkt `frontend` i `orders`. Deployment domyślnie ustawia `DETECTOR=zscore` (kroczący z-score); `DETECTOR=isolation-forest` wybiera IsolationForest. Po zmianie flagi anomalii z 0 na 1 detektor loguje trzy cechy o największym |z| i ostatnie zdarzenia Warning. Metryki i konfiguracja: [docs/architektura.md](docs/architektura.md#kontrakt-metryk-i-logów).

```bash
kubectl -n aiops logs deploy/anomaly-detector
```

W Grafanie (Explore, źródło Loki): `{namespace="aiops", container="anomaly-detector"} | json | target="orders"`.

### Ewaluacja detekcji (aiops.evaluate)

Po przebiegu `chaos/run.py` (podsekcja „Scenariusze awarii”) `aiops.evaluate` (T30) ocenia na alertach z Prometheusa (`ALERTS`) cztery detektory: `rules` (alerty regułowe), `ml` (`AnomalyDetected`), `hybrid-or` (reguły lub ML) i `hybrid-and` (`IncidentConfirmed`). Dla każdego podaje wykrycie i opóźnienie każdego scenariusza, recall, precision, F1, średnie opóźnienie i fałszywe alarmy na godzinę, a przy niewykrytym scenariuszu wymienia alerty usługi docelowej, które były tylko w stanie `pending`. Raporty zapisuje w katalogu przebiegu jako `detection-report.md` i `detection-report.json`; Markdown wypisuje też na stdout. Definicje: [docs/detekcja.md](docs/detekcja.md#jak-to-sprawdziliśmy), pola raportu: [docs/architektura.md](docs/architektura.md#alerty). Wyniki dwóch przebiegów S1–S7: [docs/detekcja.md](docs/detekcja.md#ewaluacja-na-klastrze-t30).

Przy wykryciu raport wymienia tylko źródła, których epizody zaczęły się wraz z alertem detektora (`detections[].alertnames` w JSON). Lista alertów detektorów (`alerts[].alertnames`) oraz informacja o alercie trwającym już na starcie okna (`detections[].active_at_start.alertnames`) podają pełny skład scalonego alertu, także źródła dołączające później.

```bash
make prometheus   # drugi terminal: Prometheus na localhost:9090
uv run --locked python -m aiops.evaluate --run reports/runs/<run-id>   # raport Markdown; pliki w reports/runs/<run-id>/
```

Ocena potrzebuje danych Prometheusa od 5 min przed startem przebiegu do jego końca. Próbki alertu Watchdog nie mogą mieć luki dłuższej niż 2 min, także na brzegach tego zakresu. Sprawdza to dostępność danych Prometheusa, ale nie potwierdza ewaluacji grup reguł ocenianych detektorów. Prometheus trzyma dane 3 dni, więc przebieg trzeba ocenić na tym samym klastrze, zanim od chwili 5 min przed jego startem miną 3 dni. Przy luce w danych (np. po `make down && make up`) `aiops.evaluate` kończy się kodem 1.

## E2E w CI

Workflow E2E (`.github/workflows/e2e.yml`, T28) po każdym pushu na `main` stawia całą platformę na czystym runnerze GitHuba (`ubuntu-24.04`: 4 vCPU, 16 GB RAM). Uruchamia te same testy co lokalne `make test`, ale w dwóch przebiegach pytest. Przebieg trwa ok. 1 h 15 min (pomiar 2026-12-21: 73 min; limit 90 min). Workflow nie jest wymaganą kontrolą PR.

```bash
make doctor && make up
# Ustawia TRAIN_WINDOW=10m; po rolloucie czeka na aiops_model_ready = 1 dla frontend i orders na aktualnym podzie detektora.
bash scripts/warmup.sh kind-secure-k8s-aiops 10m
KUBE_CONTEXT=kind-secure-k8s-aiops uv run --locked pytest \
  tests/e2e/test_alert_flow.py::test_s1_sends_anomaly_detected_email \
  --junitxml=reports/junit-test-s1.xml --html=reports/test-s1.html --self-contained-html
sleep 1500  # 25 min ciszy po S1
KUBE_CONTEXT=kind-secure-k8s-aiops uv run --locked pytest tests/e2e tests/observability tests/security \
  --deselect tests/e2e/test_alert_flow.py::test_s1_sends_anomaly_detected_email \
  --junitxml=reports/junit-test.xml --html=reports/test.html --self-contained-html
uv run --locked python chaos/run.py --scenarios S1,S3,S7 --gap 4m --run-id e2e
make prometheus  # w drugim terminalu; w CI port-forward działa w tle
uv run --locked python -m aiops.evaluate --run reports/runs/e2e
```

Na runnerze z 4 vCPU test S1 może wyzwolić `HighCPU` i wraz z flagą ML także `IncidentConfirmed` dla `orders`. Testy skanu wymagają 21 min od ostatniej aktywności `IncidentConfirmed` lub `PolicyDeniedConnections` dla `orders`. Przerwa 25 min po S1 daje dodatkowe 4 min na wygaśnięcie alertu; obserwowalność i bezpieczeństwo idą dopiero po skanie, bo same mogą generować alerty. W `reports/` zostają dwa zestawy raportów: `junit-test-s1.xml` i `test-s1.html` dla S1 oraz `junit-test.xml` i `test.html` dla pozostałych testów.

Testy idą przed scenariuszami, bo test S1 wymaga 30 min bez `AnomalyDetected` dla `orders`. Raport ewaluacji trafia też do podsumowania przebiegu (Actions → przebieg → Summary). Wyniki detekcji nie są bramką jakości: przy przerwie 4 min okno S7 kończy się po końcu przebiegu (`truncated_windows`), a alerty z testów mogą jeszcze trwać na starcie scenariusza S1.

Po błędzie kroku `bash scripts/diagnostics.sh kind-secure-k8s-aiops` zapisuje w `reports/diagnostics/` węzły, pody, zdarzenia i logi podów (także kontenerów sprzed restartu). Lokalnie katalog wyników można zmienić przez `DIAGNOSTICS_DIR`. Artefakt `e2e-reports` (cały katalog `reports/`, retencja 30 dni) jest wysyłany także po błędzie kroku; anulowanie całego joba nie gwarantuje artefaktu.

Ręcznie, gdy workflow jest już na `main`: Actions → E2E → Run workflow albo `gh workflow run e2e.yml --ref <gałąź>`. Przebieg bierze plik workflow z wybranej gałęzi, więc tak sprawdza się przed scaleniem zmiany samego E2E.

Przy ponownym przebiegu lokalnym zacznij od świeżego klastra (`make down`, potem `make up`). `make down` nie usuwa wyników, a `chaos/run.py` odrzuca istniejący katalog przebiegu. Przenieś poprzedni katalog pod wolną nazwę (np. `mv reports/runs/e2e reports/runs/e2e-poprzedni`) albo podaj nowy `--run-id` w `chaos/run.py` i odpowiadającą mu ścieżkę `--run reports/runs/<run-id>` w `aiops.evaluate`. Na tym samym klastrze ponowne `make test` pada na testach e2e, dopóki od ostatniego `AnomalyDetected` dla `orders` (także z S1, S3 i S7 w `chaos/run.py`) nie minie 30 min.

## Raport testów

`make report` (T31) składa raport testów z mapą kryteriów odbioru z artefaktów GitHub Actions jednego commitu i zapisuje go w `reports/raport-testow.md` (poza git). Klaster nie jest potrzebny. Potrzebny jest [GitHub CLI](https://cli.github.com/) zalogowany do GitHuba (`gh auth login`); `gh` nie należy do narzędzi z `mise.toml`.

```bash
make report                        # najnowszy zielony przebieg E2E na main
make report E2E_RUN=123456789      # wskazany przebieg E2E (zastąp liczbą z adresu …/actions/runs/<id>)
```

`scripts/report.py` bierze przebieg workflow E2E, a dla jego commitu najnowsze przebiegi CI i Images z pushu. Do `reports/ci/<artefakt>/` pobiera:

- `e2e-reports`: testy na klastrze i ewaluacja detekcji;
- `unit-reports`: JUnit z `make unit`, który zapisuje `reports/junit-unit.xml`;
- `trivy-config` i `trivy-image-<nazwa>`.

Przed pobraniem usuwa katalog `reports/ci/`, ale tylko utworzony przez siebie (plik `.report-artifacts`). Raport zawiera:

- tabelę pięciu kryteriów odbioru z [karty projektu](docs/karta-projektu.md#kryteria-odbioru--dowód) i czterech wymogów bezpieczeństwa z [modelu zagrożeń](docs/bezpieczenstwo.md#wymogi-bezpieczeństwa-mvp): testy z wynikiem, joby CI, zrzuty ekranu i inne dowody;
- wyniki pytest według pakietów z listą niezaliczonych i pominiętych testów;
- znaleziska Trivy według ważności dla każdego obrazu i dla `deploy/`;
- raport ewaluacji detekcji z przebiegu e2e;
- tabelę „Przegląd” dla ról R1–R4.

Raport służy jako dowód odbioru tylko wtedy, gdy artefakty są kompletne. Puste lub ucięte artefakty są zgłaszane jako problemy, np. JUnit bez przypadków testowych, raport detekcji bez wymaganych sekcji lub skan Trivy bez wyników wymaganej klasy.

Skrypt kończy się kodem 0, gdy wszystkie kryteria są spełnione i nie ma problemów. Kod 1 to obcy katalog `reports/ci/`, brak przebiegu E2E, wskazanie innego workflow, przebieg, który jeszcze trwa, błąd `gh` albo raport z problemami. Kod 2 to zła wartość `E2E_RUN` lub błędne opcje skryptu. `make report` zgłasza wtedy błąd receptury. Raport z problemami też trafia do pliku, a sekcja „Problemy” podaje przyczyny: nieudane pobranie albo brak artefaktu, niezaliczony test, znalezisko HIGH albo CRITICAL lub przebieg bez `success`. GitHub trzyma artefakt `e2e-reports` 30 dni, a pozostałe 90 dni. Wersję końcową kopiuje się do `docs/raport-testow.md` i oznacza tagiem `v1.0`.

## Wdrożenie w chmurze

Overlay `deploy/overlays/cloud` (T29) to te same manifesty co overlay `local`, gotowe dla zarządzanego Kubernetes. `make manifests` (wymagany job `manifests` w CI) waliduje go tak samo jak `local`: `kubeconform -strict` ze schematami Kubernetes 1.36, `promtool` dla reguł i testów alertów. Do tego kontrakt overlayu (`check_cloud` w `scripts/manifests.sh`): poza typem `LoadBalancer` usługi `shop/frontend` i obrazami projektu przypiętymi w `images:` wynik `kustomize build` musi być identyczny z bieżącym `deploy/base`. Tak sprawdzana jest m.in. zgodność PSA, RBAC i NetworkPolicy z bazą. Niezależnie od bazy kontrakt sprawdza typy usług i brak jawnych `nodePort`, przypięcie wszystkich obrazów digestem, `FAULTS_ENABLED=false` oraz to, że pody intruder i fault-runner nie montują tokenu API (ani automatycznie, ani przez wolumen projektowany). Brak overlayu `cloud` jest błędem. Nic go jeszcze nie wdraża: klaster w chmurze, stos obserwowalności i jednorazowe wdrożenie to rozszerzenie T33.

| | `local` (kind) | `cloud` (zarządzany Kubernetes) |
|---|---|---|
| Obrazy projektu | `:dev` z `make images`, załadowane do węzłów kind, `imagePullPolicy: IfNotPresent` | z GHCR, `sha-<7 znaków>@sha256:<digest>` z jednego przebiegu workflow Images na `main`; pakiety są publiczne, więc bez `imagePullSecrets` |
| frontend | NodePort 30080: http://localhost:8080 (`extraPortMappings` tylko na `127.0.0.1`) | jedyny Service `LoadBalancer`, port 8080. W wyrenderowanych manifestach nie ma usług typu `NodePort` ani jawnego `spec.ports[].nodePort`, ale API przydzieli port węzła dla LoadBalancera po wdrożeniu. Adres nadaje kontroler dostawcy (kolumna `EXTERNAL-IP` w `kubectl -n shop get service frontend`) |
| Mailpit UI | NodePort 30825: http://localhost:8025 | `ClusterIP`: `kubectl -n monitoring port-forward service/mailpit-ui 8025:8025` |
| Awarie `/faults/*` | włączone (`FAULTS_ENABLED=true`), scenariusze S1–S7 | wyłączone (`FAULTS_ENABLED=false` z `deploy/base`, odpowiedź 404): S1–S5 nie działają; pody fault-runner i intruder zostają dla S6 i S7, ale `chaos/run.py` wymaga Grafany pod `127.0.0.1:3000`, więc przebieg scenariuszy w chmurze należy do T33 |
| Workloady, namespace'y z PSA, RBAC, NetworkPolicy | z `deploy/base` | z `deploy/base` bez zmian, także intruder i fault-runner |
| CNI | Cilium z Hubble (`make cluster`) | dowolny CNI, który egzekwuje NetworkPolicy `networking.k8s.io/v1` dla ruchu przychodzącego i wychodzącego |
| Klaster, CRD, charty Helm, sekrety | `make up` | poza overlayem (T33) |

Wymagania wobec klastra:

- CNI egzekwujący NetworkPolicy, np. Cilium (jak w kind) albo Calico. Bez niego serwer API przyjmuje polityki z `deploy/base/networkpolicies`, ale same polityki nie blokują ruchu do orders ani do internetu. Testy odmowy z `tests/security/test_network_policies.py` nie przejdą.
- Kontroler LoadBalancera (zwykle cloud controller manager dostawcy): bez niego `EXTERNAL-IP` frontendu zostaje `<pending>`. W T33 wybieramy adres publiczny albo wewnętrzny (adnotacje dostawcy) i zapewniamy terminację TLS przed frontendem (certyfikat na LoadBalancerze albo Gateway API z cert-manager). Sprawdzamy, czy frontend jest dostępny dla klientów tylko przez HTTPS i czy ruch bezpośrednio na port węzła nie omija ograniczeń LoadBalancera. Metryki wystawiamy na osobnym porcie kontenera, którego Service `LoadBalancer` nie udostępnia (Service `ClusterIP` dla `ServiceMonitor`), albo kierujemy ruch z LoadBalancera przez Gateway lub Ingress, który przekazuje tylko ścieżki aplikacji. Przy odbiorze T33 sprawdzamy, czy `/metrics` frontendu jest niedostępne przez LoadBalancer i czy Prometheus nadal pobiera metryki z podów wewnątrz klastra.
- DNS klastra w podach z etykietą `k8s-app: kube-dns` w kube-system: tylko do nich polityka `allow-dns` przepuszcza zapytania z shop, loadgen i aiops.
- CRD prometheus-operator (ServiceMonitor, PrometheusRule) przed `kubectl apply` overlayu; w kind instaluje je `make cluster`.
- Sekrety `orders-api-token`, `fault-token` i `grafana-admin` przed startem podów: `bash scripts/secrets.sh <kontekst kubectl>` po utworzeniu namespace'ów, jak `make secrets`.
- Węzły linux/amd64: obrazy projektu mają tylko tę platformę.
- Wartości chartów z `deploy/observability/values/` zakładają kind (m.in. Grafana na NodePort 30300, StorageClass `standard`); ich wersja dla chmury należy do T33.

Telemetria odrzuceń wymaga Cilium z metrykami Hubble. Bez Hubble CNI nadal może egzekwować polityki, ale alert `PolicyDeniedConnections` nie widzi odrzuceń, cecha ML `service:policy_drops:rate1m` ma zastępcze 0, a panele odrzuceń w dashboardzie Bezpieczeństwo nie mają danych. Panele odpowiedzi 403 serwera API nie potrzebują Hubble.

Odbiór T33 ma dodatkowe wymagania: obecny test telemetrii z `tests/security/test_network_policies.py` zgłasza błąd, gdy nie może połączyć się z `svc/hubble-relay` w `kube-system`. Trzeba użyć Cilium z Hubble Relay albo jawnie dostosować test telemetrii do wybranego CNI, zachowując testy odmowy połączeń. Test mutacyjny `tests/security/mutation_check.sh` usuwa politykę `shop/default-deny` w klastrze wskazanym przez `KUBE_CONTEXT`: uruchamiaj go tylko na jednorazowym klastrze kind, nie do odbioru chmury. W T33 uruchom testy bezpieczeństwa osobno, bez usuwania polityki; ewentualna mutacja wymaga osobnej zgody i izolowanego klastra.

Podbicie obrazów: uruchom poniższy blok z korzenia repozytorium z `curl` i `yq` (wersja z mise) w `PATH`. Blok wybiera commit z najnowszego zielonego przebiegu Images po pushu na `main`, pobiera listę obrazów z `images:` i sprawdza w GHCR bez logowania tag, digest indeksu, manifest linux/amd64 oraz dostępność konfiguracji i warstw. Wypisuje zestaw do podbicia dopiero, gdy wszystkie obrazy przejdą sprawdzenie. Wpisz podany tag jako `newTag`, a digest każdego obrazu jako `digest` w `deploy/overlays/cloud/kustomization.yaml`, potem uruchom `make manifests`. Sprawdza ono przypięcia i wspólny tag, ale nie odpytuje GHCR.

```bash
(
  set -euo pipefail
  die() { printf '%s\n' "$*" >&2; exit 1; }

  sha=$(curl -qfsS 'https://api.github.com/repos/l3x1cn/secure-k8s-aiops/actions/workflows/images.yml/runs?branch=main&event=push&status=success&per_page=1' |
    yq -p json '.workflow_runs[0].head_sha // ""')
  [[ "$sha" =~ ^[0-9a-f]{40}$ ]] || die "Brak zielonego przebiegu Images po pushu na main."
  tag=sha-${sha:0:7}
  images=$(yq -N '.images[].name' deploy/overlays/cloud/kustomization.yaml)
  [[ -n "$images" ]] || die "Brak obrazów w images: overlayu cloud."

  index_type=application/vnd.oci.image.index.v1+json
  manifest_type=application/vnd.oci.image.manifest.v1+json
  sha256='^sha256:[0-9a-f]{64}$'
  pins=()
  while IFS= read -r image; do
    name=${image##*/}
    [[ "$image" == "ghcr.io/l3x1cn/secure-k8s-aiops/$name" && "$name" =~ ^[a-z0-9][a-z0-9._-]*$ ]] ||
      die "$image: nieprawidłowa nazwa obrazu projektu."
    repo=${image#ghcr.io/}
    url="https://ghcr.io/v2/$repo"
    token=$(curl -qfsS "https://ghcr.io/token?scope=repository:$repo:pull" | yq -p json '.token // ""') &&
      [[ -n "$token" ]] || die "$image: nie udało się uzyskać anonimowego dostępu do pakietu."
    auth=(-H "Authorization: Bearer $token")

    digest=$(curl -qfsSI "${auth[@]}" -H "Accept: $index_type" "$url/manifests/$tag" |
      awk 'tolower($1) == "docker-content-digest:" { sub(/\r$/, "", $2); print $2 }') ||
      die "$image:$tag: nie można odczytać indeksu."
    [[ "$digest" =~ $sha256 ]] || die "$image:$tag: brak poprawnego digestu indeksu."
    platform=$(curl -qfsS "${auth[@]}" -H "Accept: $index_type" "$url/manifests/$digest" |
      yq -p json '.manifests[] | select(.platform.os == "linux" and .platform.architecture == "amd64") | .digest') ||
      die "$image@$digest: nie można odczytać indeksu."
    [[ "$platform" =~ $sha256 ]] || die "$image@$digest: brak jednego poprawnego digestu manifestu linux/amd64."

    blobs=$(curl -qfsS "${auth[@]}" -H "Accept: $manifest_type" "$url/manifests/$platform" |
      yq -p json 'select(.layers | tag == "!!seq") | (.config.digest, .layers[].digest)') ||
      die "$image@$platform: nie można odczytać manifestu linux/amd64."
    while IFS= read -r blob; do
      [[ "$blob" =~ $sha256 ]] || die "$image@$platform: brak poprawnego digestu konfiguracji lub warstwy."
      curl -qfsSIL -o /dev/null "${auth[@]}" "$url/blobs/$blob" ||
        die "$image: konfiguracja lub warstwa $blob niedostępna."
    done <<< "$blobs"
    pins+=("$name $tag $digest")
  done <<< "$images"

  printf '%s\n' "${pins[@]}"
)
```

## Jak pracujemy

- Każde zadanie to issue `Txx`. Gałąź `txx-krotki-opis`, PR z `Closes #N`.
- PR wymaga zielonego CI i jednej recenzji (od T06).
- Przed PR: `make lint unit gitleaks manifests trivy-config` (te same kontrole co CI).
- Obrazy: PR je buduje (wymagana kontrola `images`), a push na `main` publikuje `ghcr.io/l3x1cn/secure-k8s-aiops/<nazwa>:sha-<7 znaków SHA commita>` ([docs/architektura.md](docs/architektura.md#obrazy)).
- Push na `main` uruchamia też workflow E2E na kind (ok. 1 h 15 min, [„E2E w CI”](#e2e-w-ci)); nie blokuje PR.
- Wspólne kontrakty (porty, nazwy metryk, alerty, sekrety, scenariusze) zmieniamy tylko PR-em do `docs/architektura.md`.
