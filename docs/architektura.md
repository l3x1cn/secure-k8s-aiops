# Architektura i kontrakty

Ten dokument to wspólny kontrakt dla zadań T01–T36. Zmiana kontraktu wymaga PR, który aktualizuje ten plik i opis zadań, których dotyczy.

## Diagram

Stan na 6.12.2026 (`main` po T23, T24 w PR). Szczegóły przepływów, portów i alertów są w sekcjach niżej, granice zaufania w [modelu zagrożeń](bezpieczenstwo.md#aktorzy).

```mermaid
flowchart LR
    team["Zespół"] -->|"PR"| ci["GitHub Actions: lint, unit, gitleaks, manifests + Trivy, images"]
    ci -->|"push z main po bramce Trivy"| ghcr[("GHCR")]
    user["Użytkownik / przeglądarka"]
    feat["eksport cech do Parquet (T20)"]

    subgraph kind["Klaster kind (3 węzły) · Cilium + Hubble · Kubernetes 1.36"]
        subgraph shop["ns shop · PSA restricted · default-deny"]
            fe["frontend"] -->|"Bearer token :8080"| ord["orders"]
        end
        subgraph loadgen["ns loadgen · PSA restricted · default-deny"]
            locust["locust"]
            fr["fault-runner"]
        end
        subgraph intruder["ns intruder"]
            intr["intruder (curl)"]
        end
        subgraph aiops["ns aiops · PSA restricted · default-deny"]
            det["anomaly-detector (z-score / IsolationForest, T24)"]
        end
        subgraph monitoring["ns monitoring"]
            prom["Prometheus"] -->|"alerty"| am["Alertmanager"] -->|"SMTP :1025"| mail["Mailpit"]
            alloy["Alloy (DaemonSet)"] -->|"logi, zdarzenia K8s"| loki["Loki"]
            graf["Grafana"]
        end
        subgraph ksys["ns kube-system"]
            hubble["Cilium + Hubble"]
        end
    end

    user -->|"localhost:8080 (NodePort 30080)"| fe
    team -->|"localhost:3000"| graf
    team -->|"localhost:8025"| mail
    locust -->|"ruch"| fe
    fr -->|"X-Fault-Token: awarie /faults/*"| ord
    fr -->|"skok ruchu"| fe
    intr -.->|"POLICY_DENIED"| ord
    prom -->|"scrape /metrics :8080"| fe
    prom -->|"scrape /metrics :8080"| ord
    hubble -->|"hubble_drop_total"| prom
    prom -->|"cechy (zapytania, :9090)"| det
    loki -->|"zdarzenia Warning (:3100)"| det
    det -->|"aiops_anomaly"| prom
    graf --> prom
    graf --> loki
    feat -.->|"query_range"| prom
```

## Komponenty i wersje

| Komponent | Wersja | Namespace | Zadanie |
|---|---|---|---|
| kind, obraz węzła `kindest/node:v1.36.4@sha256:099e049362a1526b2db71494e1947aae99bd16290d7c895f2b7ea312e3cbfaed` (`KIND_NODE_IMAGE` w `platform/versions.env`) | 0.33.0 | — | T03, T04 |
| Cilium + Hubble (relay, UI, metryki) | 1.20.3 | kube-system | T03 |
| prometheus-operator-crds | przypięta w `platform/versions.env` | — | T03 |
| kube-prometheus-stack (Prometheus, Alertmanager, Grafana) | przypięta w `versions.env` | monitoring | T16 |
| Loki (chart `loki` z `grafana-community/helm-charts`, OCI `ghcr.io/grafana-community/helm-charts`; SingleBinary, w chartcie `deploymentMode: Monolithic`) | przypięta w `versions.env` | monitoring | T17 |
| Grafana Alloy (chart `alloy` z `grafana/helm-charts`, OCI `ghcr.io/grafana/helm-charts`; DaemonSet) | przypięta w `versions.env` | monitoring | T17 |
| Mailpit (`docker.io/axllent/mailpit`) | v1.33.0, przypięta po digest w `deploy/observability/mailpit/deployment.yaml` | monitoring | T19 |
| frontend, orders (Python 3.13, FastAPI) | — | shop | T05 |
| locust (`docker.io/locustio/locust`) | 2.47.0, przypięta po digest w `deploy/base/locust/deployment.yaml` | loadgen | T18 |
| fault-runner | — | loadgen | T08 |
| anomaly-detector (pandas, scikit-learn) | — | aiops | T24 |
| intruder (`docker.io/curlimages/curl`) | 8.23.0, przypięta po digest w `deploy/base/intruder/deployment.yaml` | intruder | T12 |

Narzędzia CLI w `mise.toml` (T02): Python 3.13.16, kind 0.33.0, kubectl 1.37.1, helm 4.3.1, kustomize 5.8.3, cilium-cli 0.20.1, hubble 1.20.2 (`github:cilium/hubble`), trivy 0.76.0, gitleaks 8.30.1, kubeconform 0.8.0, promtool 3.15.0, uv 0.13.7, ruff 0.17.3 (T06), yq 4.54.1 (T19); opentofu 1.13.1 dla rozszerzenia T33.

Wersje oznaczone „przypięta” wybiera się w dniu realizacji zadania (najnowsza stabilna) i wpisuje do `platform/versions.env`, gdy czyta je Makefile; obraz zewnętrzny używany tylko w manifeście z `deploy/` (intruder, locust) przypina się tagiem i digestem w tym manifeście. Trivy nigdy w wersji 0.69.4 (złośliwe wydanie, CVE-2026-33634). Charty Helm z rejestrów OCI przypina się wersją i digestem manifestu (`*_CHART_DIGEST` w `platform/versions.env`): `make cluster` instaluje `<chart>@<digest>` z `--version`, a Helm przerywa instalację, gdy tag wersji wskazuje inny digest. Tak samo `make observability` instaluje kube-prometheus-stack (T16) oraz Loki i Alloy (T17); oba charty T17 pochodzą z rejestrów OCI.

Kubernetes 1.36 zamiast 1.37 to świadomy downgrade o jedną wersję (T03). kind 0.33.0 domyślnie stawia Kubernetes 1.37.0, ale Cilium 1.20 deklaruje testy e2e tylko dla Kubernetes 1.33–1.36 ([wymagania Cilium 1.20](https://docs.cilium.io/en/v1.20/network/kubernetes/requirements/)), więc węzły używają obrazu `kindest/node:v1.36.4`, zbudowanego dla kind 0.33.0. kubectl 1.37.1 z `mise.toml` zostaje, bo odchylenie o jedną wersję jest dozwolone. Na 1.37 przechodzimy, gdy przypięta wersja Cilium obejmie ją testami.

Obrazy dostawców w przypiętych wersjach (Cilium 1.20.3 z Envoy i Hubble UI, `kindest/node:v1.36.4`) mają znane podatności HIGH i CRITICAL bez nowszego wydania upstream (Trivy 0.76.0, 21.10.2026). To zaakceptowane ryzyko szczątkowe R5 ([model zagrożeń](bezpieczenstwo.md#ryzyka-szczątkowe), T07): klaster kind słucha tylko na `127.0.0.1`, a bramka Trivy w CI (T15) obejmuje obrazy budowane w projekcie. Piny podbijamy, gdy wyjdzie Cilium 1.20.4 albo nowszy obraz `kindest/node` 1.36.

`locustio/locust:2.47.0` (T18) też należy do R5: Trivy 0.76.0 (11.11.2026, `--ignore-unfixed`) zgłasza 2 CRITICAL i 9 HIGH w pakietach Debiana i Pythona (m.in. brotli, certifi, msgpack, urllib3). Poprawki istnieją w pakietach, ale nie ma jeszcze stabilnego wydania Locusta, które by je zawierało (2.46.7 ma ich więcej, a obrazy `2.47.1.devN` są przedpremierowe). Pod locust nie przyjmuje połączeń (default-deny, bez polityki ingress) i łączy się tylko z frontendem. Pin podbijamy przy następnym stabilnym wydaniu Locusta.

## Obrazy

Obrazy budowane w projekcie nazywają się `ghcr.io/l3x1cn/secure-k8s-aiops/<nazwa>` (`IMAGE_REPO` w `Makefile`) i powstają z korzenia repozytorium (workspace uv): `docker build -f <Dockerfile> .`. Manifesty w `deploy/base` podają obraz bez tagu, a tag ustawia overlay. Każdy Dockerfile kopiuje przed `uv sync --frozen` plik `pyproject.toml` każdego członka workspace'u, więc nowy pakiet workspace'u (np. `aiops`, T20) dopisuje linię `COPY` we wszystkich Dockerfile'ach.

| Obraz | Dockerfile | Zadanie |
|---|---|---|
| frontend | `services/frontend/Dockerfile` | T05 |
| orders | `services/orders/Dockerfile` | T05, T08 |
| fault-runner | `chaos/Dockerfile` | T08 |
| anomaly-detector | `aiops/Dockerfile` | T24 |

- Lokalnie `make images` buduje tag `:dev` i ładuje go do węzłów kind (overlay `local`).
- CI, workflow Images (`.github/workflows/images.yml`, T10, T15):
  - PR: job `build` buduje każdy obraz bez publikacji tokenem tylko do odczytu, ładuje go do Dockera runnera i skanuje bramką Trivy (niżej). Zbiorczy job `images` jest wymaganą kontrolą rulesetu `main` i jest zielony tylko wtedy, gdy wszystkie obrazy zbudowały się i przeszły bramkę;
  - push na `main`: job `push`, jedyny z `packages: write`, buduje obraz, skanuje go tą samą bramką, a dopiero po zielonej bramce loguje się do GHCR i publikuje tag `sha-<7 znaków SHA commita>`. Tagu `latest` nie ma. Publikowany obraz pochodzi z drugiej budowy w tym jobie (`push: true`, z atestacją provenance), która korzysta z cache buildera po budowie skanowanej: tożsamości warstw z obrazem po skanie nic nie wymusza, więc przy chybieniu cache publikacja mogłaby zawierać pakiety Debiana spoza skanu (świadoma decyzja T15);
  - komplet obrazów commita istnieje, gdy wszystkie joby `push` jego przebiegu są zielone. Overlay `cloud` (T29) przypina `sha-<7 znaków>@sha256:<digest>` z jednego przebiegu `main` (`newTag` i `digest` każdego wpisu `images:` w `deploy/overlays/cloud/kustomization.yaml`; digest indeksu OCI z obrazem linux/amd64 i atestacją provenance), więc digest przechodzi review, jak digesty chartów Helm. `make manifests` odrzuca w tym overlayu obraz bez digestu, brakujący albo nadmiarowy wpis `images:` względem obrazów projektu z `deploy/base`, różne tagi i każdą inną różnicę względem `deploy/base` poza typem `LoadBalancer` frontendu i przypięciami obrazów projektu. Podbicie opisuje [README („Wdrożenie w chmurze”)](../README.md#wdrożenie-w-chmurze);
  - etykiety OCI nadaje `docker/metadata-action`, m.in. `org.opencontainers.image.source` (adres repozytorium) i `org.opencontainers.image.revision` (pełny SHA commita).
- Bramka Trivy (T15): `scripts/trivy.sh` uruchamia Trivy 0.76.0 z `mise.toml` (bez `aquasecurity/trivy-action`). Obraz skanuje się z `--ignore-unfixed`, więc blokuje podatność HIGH albo CRITICAL z dostępną poprawką. Lokalnie: `bash scripts/trivy.sh image <nazwa> <obraz>`.
  - Wyniki ze wszystkimi poziomami (JSON i SARIF) trafiają do artefaktu `trivy-image-<nazwa>` (`reports/trivy/`, retencja 90 dni, raport testów T31), także po czerwonej bramce.
  - Job `sarif`, jedyny z `security-events: write`, wysyła SARIF do GitHub code scanning (kategoria `trivy-image-<nazwa>`). Nie uruchamia kodu z repozytorium i nie należy do rulesetu.
  - Końcowy etap każdego Dockerfile'a robi `apt-get upgrade` (poprawki z `trixie-security`, których obraz bazowy jeszcze nie ma) i usuwa pip: runtime go nie potrzebuje, a pakiety dołączone do pip (`pip/_vendor`) mają podatności HIGH i CRITICAL. Wersje pakietów Debiana zależą więc od dnia budowy, a digest obrazu bazowego zostaje przypięty.
  - Wyjątek wolno dodać tylko w `.trivyignore`: komentarz z uzasadnieniem nad wpisem i datą przeglądu `exp:RRRR-MM-DD`. `scripts/trivy.sh` przerywa skan, gdy wpis tego nie ma, a po tej dacie Trivy przestaje stosować wpis. Trivy w `scripts/trivy.sh` nie czyta `trivy.yaml` ani `trivy-secret.yaml` (`--config ''`, `--secret-config ''`), a komentarz `trivy:ignore` w `deploy/` przerywa bramkę.
- Manifesty: wymagany job `manifests` w `ci.yml` uruchamia też `make trivy-config` (`trivy config deploy/`, HIGH i CRITICAL blokują; ta sama reguła `.trivyignore`). Wynik trafia do artefaktu `trivy-config`, a job `sarif` w `ci.yml` wysyła go do code scanning (kategoria `trivy-config`).
- E2E (T28, `.github/workflows/e2e.yml`): push na `main` i `workflow_dispatch`, jeden job `e2e` na `ubuntu-24.04` (4 vCPU, 16 GB RAM), ok. 1 h 15 min (limit 90 min). Kroki: wszystkie narzędzia z `mise.toml` → limity inotify z `scripts/doctor.sh` → `make doctor` → `make up` → `scripts/warmup.sh` (ustawia `TRAIN_WINDOW=10m` w Deploymencie `aiops/anomaly-detector` i po rolloucie czeka na `aiops_model_ready = 1` dla obu usług, `frontend` i `orders`, na aktualnym podzie detektora) → test S1 → 25 min ciszy (21 min od ostatniej aktywności `IncidentConfirmed` lub `PolicyDeniedConnections` dla `orders`, z zapasem na wygaśnięcie alertu po S1) → pozostałe testy (`tests/e2e` bez S1, `tests/observability`, `tests/security`) → `chaos/run.py --scenarios S1,S3,S7 --gap 4m --run-id e2e` → `aiops.evaluate` (T30, [„Alerty”](#alerty)). Po błędzie kroku `scripts/diagnostics.sh` zapisuje `reports/diagnostics/`. Artefakt `e2e-reports` to cały `reports/` (`junit-test-s1.xml` i `test-s1.html` dla S1, `junit-test.xml` i `test.html` dla pozostałych testów, `runs/e2e/` z `labels.jsonl`, `run.json` i `detection-report.*`, diagnostyka). Artefakt powstaje także po błędzie kroku (retencja 30 dni); anulowanie joba go nie gwarantuje. Workflow nie jest kontrolą PR ani rulesetu `main`.
- Raport testów (T31, `make report`, `scripts/report.py`): przebieg workflow E2E (domyślnie najnowszy zielony na `main`, `make report E2E_RUN=<id>`) oraz najnowsze przebiegi CI i Images z pushu jego commitu (`gh run list --commit <sha> --event push`). Artefakty trafiają do `reports/ci/<artefakt>/`: `e2e-reports`, `unit-reports` (job `unit` w `ci.yml` wysyła `reports/junit-unit.xml` z `make unit`, także po czerwonych testach), `trivy-config` i `trivy-image-<nazwa>` dla każdego joba `push (<nazwa>)` w Images. Wynik: `reports/raport-testow.md`. Pakiet w tabeli pytest to część ścieżki pliku testów przed pierwszym katalogiem `tests`, a dla plików z `tests/<katalog>/` właśnie `tests/<katalog>`. Kryterium wymaga co najmniej jednego zaliczenia na selektor, żadnego błędu ani niezaliczenia i `success` każdego wskazanego joba. Liczą się tylko wyniki JUnit z jobów wskazanych w kryterium: `unit` z `unit-reports`, `e2e` z `e2e-reports`. Dla selektora funkcji parametryzowanej każdy zebrany wariant musi być zaliczony, bez błędów, niezaliczeń ani pominięć. Wszystkie wymagane warianty wskazane w W1 i W4 muszą być obecne i zaliczone. W3 wymaga też zielonej bramki Trivy w każdym skanie obrazu i manifestów: lista `Results` w JSON z `scripts/trivy.sh` musi zawierać wynik klasy `os-pkgs` dla obrazu lub `config` dla manifestów, a żadne znalezisko objęte bramką nie może mieć poziomu HIGH ani CRITICAL. KO4 wymaga trzech opóźnień `email_delay_seconds:<alert>`, a KO5 kompletu artefaktów. Problemy z dowodami, także nieudane pobranie artefaktu, dają kod 1, ale raport i tak powstaje. Zmiana nazw jobów `push (<nazwa>)`, `unit`, `secrets`, `manifests` i `e2e`, artefaktów albo plików JUnit wymaga zmiany `scripts/report.py`.
- Pakiety w GHCR są publiczne, więc obraz pobiera się bez logowania. Pierwsza publikacja nowego obrazu tworzy pakiet prywatny, a API GitHuba nie zmienia widoczności. Właściciel repozytorium przełącza więc pakiet ręcznie w UI (Package settings → Danger Zone → Change visibility → Public). Tej zmiany nie da się cofnąć.
- Ryzyko szczątkowe R6 ([model zagrożeń](bezpieczenstwo.md#ryzyka-szczątkowe), T07): tag `sha-<7 znaków>` jest mutowalny i niepodpisany, a pakiet połączony z repozytorium dziedziczy jego uprawnienia. Publikację tylko z `main` wymusza więc wyłącznie workflow, nie rejestr: współpracownik z uprawnieniem zapisu albo skradziony PAT może nadpisać tag obrazem z backdoorem bez review. Atestacja provenance (BuildKit) nie jest podpisana i nikt jej nie weryfikuje przy wdrożeniu. Dlatego overlay `cloud` (T29) przypina digest, nie sam tag; podpisaną atestację (`actions/attest-build-provenance` z weryfikacją `gh attestation verify`) rozważymy przy pierwszym wdrożeniu w chmurze (T33).
- Nowy obraz dopisuje się w siedmiu miejscach: matrixy jobów `build`, `push` i `sarif` w `images.yml`, cel `images` w `Makefile`, lista `images:` (`newTag: dev`) w `deploy/overlays/local/kustomization.yaml`, lista `images:` (`newTag` i `digest`) w `deploy/overlays/cloud/kustomization.yaml` i tabela powyżej. Overlay `cloud` przypina tylko obrazy opublikowane w GHCR, a `make manifests` wymaga w nim wpisu z digestem dla każdego obrazu projektu z `deploy/base`, więc nowy obraz wchodzi dwoma PR-ami. Pierwszy dodaje Dockerfile, matrixy, cel `images` i wiersz tabeli. Po scaleniu i zielonym przebiegu Images na `main` właściciel musi zdecydować o upublicznieniu nowego pakietu, a przed otwarciem drugiego PR trzeba potwierdzić anonimowy dostęp do nowego obrazu z tego przebiegu. Drugi PR dodaje Deployment w `deploy/base`, wpisy `images:` w obu overlayach i podbija wszystkie wpisy overlayu `cloud` do tego commita. Blok podbicia w [README](../README.md#wdrożenie-w-chmurze) pobiera nazwy z `images:` overlayu `cloud`, więc sprawdza też nowy obraz po dopisaniu go do listy, bez zmiany README. Końcowy etap jego Dockerfile'a ma `apt-get upgrade` i usunięcie pip jak w `services/frontend/Dockerfile`, bo bez nich obraz nie przejdzie bramki. Ruleset się nie zmienia.

## Namespace'y i Pod Security

| Namespace | Zawartość | PSA (`enforce`, `warn`, `audit`) |
|---|---|---|
| shop | frontend, orders | restricted |
| loadgen | locust, fault-runner | restricted |
| aiops | anomaly-detector | restricted |
| intruder | intruder | restricted |
| monitoring | kube-prometheus-stack, Loki, Alloy, Mailpit | privileged; wyjątek: node-exporter i Alloy potrzebują dostępu do hosta |
| kube-system | Cilium, Hubble, CoreDNS | bez zmian |

Namespace'y opisuje `deploy/base/namespaces.yaml` (T04, T13); `make up` stosuje go przed sekretami i chartami. Każdy namespace z tabeli poza kube-system ma trzy etykiety `pod-security.kubernetes.io/<tryb>` z poziomem z tabeli:
- `enforce` odrzuca pod, który łamie poziom;
- `warn` dodaje ostrzeżenie `would violate PodSecurity` do odpowiedzi na `kubectl apply` Deploymentu, którego szablon poda łamie poziom. `enforce` sprawdza tylko pody, więc taki Deployment powstaje, a odrzucone pody widać dopiero w zdarzeniach ReplicaSetu;
- `audit` dopisuje naruszenie do zdarzenia w logu audytu serwera API; kind nie ma logu audytu.

Bez etykiety PSA bierze `warn` z `enforce`, a `audit` z konfiguracji serwera API (w kind privileged). Jawne etykiety dają te same poziomy w każdym klastrze, także w overlayu cloud (T29).

PSA działa na cały namespace, więc w monitoring każdy pod może być uprzywilejowany. Wymagają tego node-exporter (T16: `hostNetwork`, `hostPID`, hostPath `/`, `/proc` i `/sys`) i Alloy (T17: logi z węzła), a zabrania już poziom baseline. `warn` i `audit` mają tam też privileged, bo ostrzeżenia o zamierzonych wyjątkach przy każdym `make up` byłyby szumem. Pody w monitoring tworzą tylko charty z `make up` i ich operatory oraz Mailpit z `make deploy` (T19); zespół ma w RBAC tylko odczyt (T11).

Kontenery własnych workloadów (tabela w sekcji „RBAC”) mają securityContext (T13) według wzoru `deploy/base/frontend/deployment.yaml`:
- pod: `runAsNonRoot: true`, `runAsUser` i `runAsGroup` 10001, `seccompProfile.type: RuntimeDefault`;
- kontener: `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `capabilities.drop: [ALL]` bez `add`;
- jedyny zapisywalny katalog to `/tmp` z wolumenu `emptyDir` z `sizeLimit: 16Mi` (Mailpit: 64Mi na bazę SQLite z najwyżej 1000 wiadomości).

Obrazy budowane w projekcie mają `USER 10001:10001`. Obraz zewnętrzny, który działa z dowolnym UID, też dostaje 10001 (intruder: obraz curl ma użytkownika `curl_user`, uid 100). Obraz zewnętrzny, który z UID 10001 nie działa, dostaje swój domyślny UID bez roota, wpisany liczbą: kubelet nie uruchomi kontenera z `runAsNonRoot: true`, gdy obraz podaje użytkownika nazwą. PSA restricted nie wymaga `readOnlyRootFilesystem`, UID 10001 ani `/tmp`; pilnuje ich test.

Test: `tests/security/test_pod_security.py` (marker `security`); na działającym klastrze `uv run --locked pytest tests/security/test_pod_security.py`. Sprawdza:
- `kubectl apply --dry-run=server` poda z `privileged: true` w shop, loadgen, aiops i intruder kończy się błędem `violates PodSecurity "restricted:latest"`;
- każdy kontener podów z etykietą `app.kubernetes.io/part-of=secure-k8s-aiops` (poza usuwanymi) ma `runAsNonRoot: true`, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]` bez `add`, `seccompProfile.type: RuntimeDefault` i `/tmp` z wolumenu `emptyDir`. Kontener z obrazem projektu ma też `runAsUser` 10001.

Nowy workload z tą etykietą test obejmuje bez zmian w kodzie testu. `runAsGroup`, UID obrazów zewnętrznych, `sizeLimit` i brak innych zapisywalnych montowań sprawdza tylko review.

## RBAC

Żaden własny pod (workloady z tabeli poniżej) nie rozmawia z API klastra, a członkowie zespołu dostają tylko odczyt (T11). Zakaz nie obejmuje komponentów platformy z kube-system (Cilium, Hubble, CoreDNS) ani chartów z T16 i T17: mają własne konta i RBAC. Alloy (T17) ma zamiast domyślnej ClusterRole chartu (m.in. odczyt secrets i configmaps w całym klastrze) Role `alloy` w shop, loadgen, aiops i intruder: get, list, watch na pods i events (`rbac` w `deploy/observability/values/alloy.yaml`); pilnują tego wiersze `sa:monitoring/alloy` w `test_permission_matrix`. Klaster nie odrzuca poda z tokenem API, więc złamanie zakazu wykrywa dopiero `tests/security/test_rbac.py` na działającym klastrze. Manifesty są w `deploy/base/rbac/`; `make deploy` stosuje je razem z aplikacjami.

Każdy własny workload działa na własnym ServiceAccount o swojej nazwie, z `automountServiceAccountToken: false` i bez Role ani bindingów. Deployment podaje `serviceAccountName: <nazwa>` i powtarza `automountServiceAccountToken: false` w specyfikacji poda, bo ustawienie poda ma pierwszeństwo przed ustawieniem konta. W żadnym własnym podzie nie ma więc katalogu `/var/run/secrets/kubernetes.io/serviceaccount`.

| ServiceAccount | Namespace | Workload z zadania |
|---|---|---|
| frontend | shop | T05 |
| orders | shop | T05 |
| locust | loadgen | T18 |
| fault-runner | loadgen | T08 |
| anomaly-detector | aiops | T24 |
| intruder | intruder | T12 |
| mailpit | monitoring | T19 |

Nowy workload dopisuje konto w trzech miejscach: `deploy/base/rbac/serviceaccounts.yaml`, `SERVICE_ACCOUNTS` w `tests/security/test_rbac.py` i tabela powyżej.

Ludzie dostają uprawnienia przez grupy. W kind nie ma kont osób, więc test sprawdza grupy impersonacją (`kubectl --as=<użytkownik> --as-group=<grupa>`).

| Grupa | Rola | Zakres | Uprawnienia |
|---|---|---|---|
| `team:developers` | Role `developer` (kopia w każdym namespace) | shop, loadgen, aiops | get, list, watch na pods, pods/log, services, deployments, configmaps i events (core i `events.k8s.io`); bez secrets, pods/exec i zapisu |
| `team:sre` | ClusterRole `sre-readonly` | cały klaster | get, list, watch na wszystkich zasobach poza secrets; z podzasobów tylko pods/log, bez exec, attach, port-forward i proxy |

RBAC nie ma reguł odmowy, więc `sre-readonly` wylicza zasoby po grupach API: zasoby GA Kubernetes 1.36 oraz CRD z Cilium (`cilium.io`) i prometheus-operator (`monitoring.coreos.com`). Bez `resources: ["*"]`: Trivy (KSV-0046, CRITICAL) odrzuca taką ClusterRole, a `trivy config` blokuje `deploy/` (T13, T15). Bez `nodes/proxy`: `get` na nim pozwala wykonać polecenie w dowolnym podzie przez API kubeletu. Zadanie, które dodaje zasób z nowej grupy API albo nowe CRD (np. chart w T16–T19), dopisuje go do `deploy/base/rbac/sre-readonly.yaml`; brakujące zasoby wypisuje test `test_sre_reads_every_listable_resource_except_secrets`.

Test: `tests/security/test_rbac.py` (marker `security`); na działającym klastrze `uv run --locked pytest tests/security/test_rbac.py`.

## Dostęp z hosta

Klaster kind `secure-k8s-aiops` (kontekst kubectl `kind-secure-k8s-aiops`) tworzy `make cluster` (T03). Całą platformę stawia `make up`, a usuwa `make down` (T04); `make urls` wypisuje adresy z tabeli.

Nie ma kontrolera Ingress (Ingress NGINX wycofano w marcu 2026); w demo wystarcza NodePort. Mapowania `extraPortMappings` w kind nasłuchują tylko na `127.0.0.1`. W wyrenderowanych manifestach `cloud` (T29) nie ma usług typu `NodePort` ani jawnego `spec.ports[].nodePort`: frontend jest jedynym Service typu `LoadBalancer` (port 8080), a Mailpit UI zostaje `ClusterIP`. API przydzieli port węzła dla LoadBalancera po wdrożeniu. W T33 wybierzemy adres publiczny albo wewnętrzny u dostawcy i sprawdzimy, czy ruch bezpośrednio na port węzła nie omija ograniczeń LoadBalancera ([README, „Wdrożenie w chmurze”](../README.md#wdrożenie-w-chmurze)).

| Adres | Usługa | Mechanizm |
|---|---|---|
| http://localhost:8080 | frontend | NodePort 30080 |
| http://localhost:3000 | Grafana | NodePort 30300 |
| http://localhost:8025 | Mailpit UI | NodePort 30825 |
| `make hubble-ui`, `make hubble-relay`, `make prometheus`, `make alertmanager` | Hubble UI (localhost:12000), Hubble CLI (relay, localhost:4245), Prometheus (localhost:9090), Alertmanager (localhost:9093) | port-forward |

`make prometheus` i `make alertmanager` łączą się z usługami `prometheus-operated` i `alertmanager-operated` w monitoring, które prometheus-operator (T16) tworzy niezależnie od nazwy release'u.

## Przepływy sieciowe

Wszystkie kontenery aplikacyjne słuchają na porcie 8080 (HTTP, `/metrics`, `/healthz`). W namespace'ach shop, loadgen i aiops obowiązuje default-deny dla ruchu przychodzącego i wychodzącego. Dozwolone są tylko te przepływy:

| Źródło | Cel | Port | Po co |
|---|---|---|---|
| dowolne | shop/frontend | 8080 | frontend dla Locusta, fault-runnera i intrudera; dostęp z hosta: NodePort w `local`, LoadBalancer w `cloud` (bez usług typu `NodePort` i jawnego `spec.ports[].nodePort` w wyrenderowanych manifestach; port węzła przydziela API po wdrożeniu, adres publiczny albo wewnętrzny wybiera T33, zob. [Dostęp z hosta](#dostęp-z-hosta)) |
| shop/frontend | shop/orders | 8080 | API zamówień |
| loadgen/fault-runner | shop/orders | 8080 | wstrzykiwanie awarii (z tokenem) |
| loadgen/locust, loadgen/fault-runner | shop/frontend | 8080 | ruch i skok ruchu |
| monitoring/Prometheus | shop/*, aiops/* | 8080 | pobieranie `/metrics` |
| aiops/anomaly-detector | monitoring/Prometheus :9090, monitoring/Loki :3100 | — | cechy i kontekst zdarzeń |
| każdy pod w shop, loadgen, aiops | kube-system/kube-dns | 53 UDP/TCP | DNS |

Manifesty są w `deploy/base/networkpolicies/` (T12); każdy obiekt podaje swój namespace:
- `default-deny.yaml`: polityka `default-deny` w shop, loadgen i aiops (wszystkie pody, Ingress i Egress, bez reguł);
- `dns.yaml`: polityka `allow-dns` w tych samych namespace'ach (wszystkie pody → kube-dns, 53 UDP/TCP);
- `shop.yaml`, `loadgen.yaml`, `aiops.yaml`: reguły allow z tablicy, po jednej polityce na workload i kierunek (`<workload>-ingress`, `<workload>-egress`).

Polityki się sumują: pod przyjmuje i wysyła tylko ruch dopuszczony przez którąś z nich. Namespace intruder nie ma polityk: pod `intruder` (`curlimages/curl`, czeka na `kubectl exec`) gra atakującego z wnętrza klastra, a jego ruch do orders odrzuca polityka `orders-ingress`. Overlay `cloud` (T29) też go zawiera, żeby scenariusz S7 miał pod także w chmurze po wdrożeniu (ryzyko szczątkowe R11 w [modelu zagrożeń](bezpieczenstwo.md#ryzyka-szczątkowe)). Cilium wpuszcza do poda ruch z jego węzła niezależnie od polityk (`allow-localhost`), więc sondy kubeleta działają.

Reguły wskazują pody etykietami, a namespace'y etykietą `kubernetes.io/metadata.name`. Zmiana etykiety albo portu workloadu wymaga zmiany reguły:

| Etykieta poda | Namespace | Nadaje ją |
|---|---|---|
| `app.kubernetes.io/name`: `frontend`, `orders`, `fault-runner`, `locust`, `anomaly-detector` | shop, loadgen, aiops | Deploymenty (T05, T08, T18, T24) |
| `role: fault-runner` | loadgen | Deployment fault-runner (T08); jedyny klient `/faults/*` w orders |
| `app.kubernetes.io/name: prometheus` | monitoring | prometheus-operator (T16) |
| `app.kubernetes.io/name: loki` | monitoring | chart Loki (T17) |

Nowy workload w shop, loadgen albo aiops dopisuje wiersz w tablicy przepływów i reguły w `deploy/base/networkpolicies/`; bez nich ma tylko DNS.

Test: `tests/security/test_network_policies.py` (marker `security`). Sonda w podzie źródłowym trwa najwyżej 5 s; Cilium porzuca odrzucony pakiet bez odpowiedzi, więc odrzucenie to przekroczenie czasu. Test sprawdza:
- dozwolone: frontend → orders (`POST /order` frontendu), fault-runner → orders `/healthz`, fault-runner → frontend, locust → frontend, intruder → frontend, anomaly-detector → Prometheus (`/-/ready`), anomaly-detector → Loki (`/ready`);
- odrzucane: intruder → orders, orders → frontend, locust → orders, anomaly-detector → Grafana (monitoring bez polityk ingress, odrzuca polityka egress detektora), orders, frontend, fault-runner, locust i anomaly-detector → internet (1.1.1.1:443; bez wyjścia klastra do internetu przypadki z internetem są pomijane);
- politykę default-deny w shop, loadgen i aiops oraz jej skutek: pod bez własnej reguły (`t26-unlisted`, tworzony na czas testu z obrazem orders i `python -m http.server 8080`) nie przyjmuje połączenia od intrudera;
- odrzucenie intruder → orders z powodem `POLICY_DENIED` w Hubble.

Bez `default-deny` w shop testy odmowy do frontend i orders dalej przechodzą: oba pody mają własne polityki ingress, a `allow-dns` izoluje egress każdego poda. Polityka chroni pod bez własnej reguły i pilnuje jej test mutacyjny `tests/security/mutation_check.sh` (T26). Skrypt usuwa `shop/default-deny` i wymaga porażki dokładnie `test_intruder_to_unlisted_pod_is_denied[shop]` i `test_namespace_has_default_deny[shop]`. Potem przywraca politykę i wymaga zielonego przebiegu. Wszystkie testy z markerem `security` uruchamia `make test-security` (wyniki w `reports/junit-security.xml` i `reports/security.html`).

Ręcznie: `make hubble-relay`, w drugim terminalu `hubble observe --verdict DROPPED --from-namespace intruder`. Bufor Hubble ma 4095 przepływów na węzeł (w spokojnym klastrze kilkanaście minut), więc przepływ trzeba wywołać tuż przed odczytem. W Hubble UI (`make hubble-ui`) adres `http://localhost:12000/?namespace=intruder&verdicts=2` pokazuje tylko odrzucone przepływy:

![Hubble UI: przepływ intruder → orders odrzucony przez NetworkPolicy](img/hubble-intruder-orders-dropped.png)

Używamy wyłącznie `networking.k8s.io/v1` NetworkPolicy, żeby te same manifesty działały w chmurze (T29).

W kube-system NetworkPolicy `hubble-relay-ui-ingress` (T03, `platform/cilium/hubble-networkpolicy.yaml`, stosuje ją `make cluster`) dopuszcza do Hubble Relay tylko ruch z Hubble UI na porcie 4245, a do Hubble UI nie dopuszcza ruchu z podów. Dostęp z hosta zostaje przez port-forward (`make hubble-ui`, `make hubble-relay`). Nowy klient Hubble Relay w klastrze wymaga reguły w tej polityce. Agent i operator Cilium działają w sieci hosta, więc NetworkPolicy ich nie obejmuje: metryki na portach 9962, 9963 i 9965 są czytelne z każdego poda (ryzyko szczątkowe R4 w [modelu zagrożeń](bezpieczenstwo.md#ryzyka-szczątkowe), T07).

## Kontrakt metryk i logów

- **Aplikacje.** `http_requests_total{method,route,status}`, histogram `http_request_duration_seconds{method,route}` (kubełki z granicą 0.3 s, progiem HighLatency) i domyślne metryki procesu z `prometheus_client`. `route` to szablon trasy (`/orders/{order_id}`), dla nieznanych ścieżek `unmatched`. `method` to `GET`, `HEAD`, `POST`, `PUT`, `PATCH`, `DELETE`, `OPTIONS`, a każda inna metoda to `OTHER`. Żądania `/healthz` i `/metrics` nie trafiają do metryk ani logów żądań. ServiceMonitor nadaje etykiety `namespace` i `service`. Implementacja: pakiet `libs/observability` (T05).
- **Logi.** Jedna linia JSON na zdarzenie na stdout, pola: `ts`, `level` (`DEBUG`, `INFO`, `WARNING`, `ERROR`), `service`, `route`, `status`, `duration_ms`, `msg`. Pola spoza żądania (`route`, `status`, `duration_ms`) mają wartość `null`; wyjątek dodaje pole `exc` ze śladem stosu. Żądania z odpowiedzią 4xx mają `level` = `WARNING`, 5xx = `ERROR`. Pola spoza kontraktu dodaje `extra={"fields": {...}}` (log analizy detektora, T24); klucze kontraktu, także `exc`, są zarezerwowane.
- **Zbieranie (T16).** kube-prometheus-stack w monitoring (`make observability`, krok `make up`; wartości w `deploy/observability/values/kube-prometheus-stack.yaml`). Prometheus zbiera wszystkie ServiceMonitory, PodMonitory i PrometheusRule w klastrze (bez selektora release'u), także Cilium i Hubble z kube-system. Scrape co 15 s, retencja 3 dni (najwyżej 4 GB) na PVC 5 Gi, więc dane przeżywają restart poda. W kind kube-controller-manager, kube-scheduler, etcd i kube-proxy wystawiają metryki tylko na `127.0.0.1` węzła, więc chart ich nie monitoruje (bez celów stale `down` i fałszywych alertów). ServiceMonitory `frontend` i `orders` leżą obok Service (`deploy/base/<usługa>/servicemonitor.yaml`).
- **Reguły nagrywające (T16).** PrometheusRule `recording-rules` (`deploy/observability/recording-rules.yaml`), etykiety `namespace="shop"` i `service` ∈ {frontend, orders}, krok 30 s. To jedyne wejście dla alertów regułowych i cech ML. `service` dla metryk kontenera to nazwa kontenera aplikacji, dla sieci poda złączenie z `kube_pod_container_info`, dla Hubble `source_workload`/`destination_workload`. Reguły `http_*` mają serie od pierwszego obsłużonego żądania; bez ruchu `http_errors_ratio` i `http_latency_p95_seconds` mają wartość NaN. `policy_drops` bez odrzuceń ma 0. Nowe odrzucenie tworzy serię `hubble_drop_total` od wartości z pierwszego scrape'u, więc `rate` liczy dopiero kolejne odrzucenia:

| Reguła | Znaczenie |
|---|---|
| `service:cpu_usage_ratio_of_limit` | zużycie CPU / limit CPU |
| `service:memory_working_set_ratio_of_limit` | working set pamięci / limit pamięci |
| `service:network_rx_bytes:rate1m` | ruch przychodzący poda (B/s) |
| `service:network_tx_bytes:rate1m` | ruch wychodzący poda (B/s) |
| `service:http_requests:rate1m` | żądania na sekundę |
| `service:http_errors_ratio:rate1m` | udział odpowiedzi 5xx |
| `service:http_latency_p95_seconds:1m` | p95 czasu odpowiedzi |
| `service:restarts:increase5m` | przyrost restartów kontenera w 5 min |
| `service:policy_drops:rate1m` | odrzucenia `POLICY_DENIED`, w których usługa jest celem lub źródłem (Hubble) |

Test: `tests/observability/test_metrics.py` (marker `observability`); na działającym klastrze `uv run --locked pytest tests/observability/test_metrics.py`. Sprawdza `up` = 1 dla frontend i orders, stan `up` każdego aktywnego celu scrape'u (`GET /api/v1/targets?state=active`, do 2 min na pierwszy scrape) wraz z obecnością zadań `frontend`, `orders`, `anomaly-detector`, `hubble-metrics`, `kube-state-metrics` i `apiserver` (T27), obecność `hubble_flows_processed_total` i skończoną wartość każdej reguły z tabeli dla obu usług przy ruchu z `fault-runner spike`.

- **Logi i zdarzenia (T17).** Loki i Grafana Alloy w monitoring (`make observability`, krok `make up`; wartości w `deploy/observability/values/loki.yaml` i `alloy.yaml`):
  - Loki (release `loki`): tryb SingleBinary (w chartcie `deploymentMode: Monolithic`), jeden pod `loki-0` z danymi w systemie plików na PVC 5 Gi, retencja 72 h (compactor), bez gatewaya, memcached i canary. Usługa `loki.monitoring.svc:3100` bez uwierzytelnienia (`auth_enabled: false`, jeden tenant): zapisuje Alloy (`/loki/api/v1/push`), czytają Grafana i anomaly-detector (T24).
  - Logi (Alloy, release `alloy`, DaemonSet na workerach): pliki `/var/log/pods` podów z shop, loadgen, aiops i intruder z węzła danej instancji (hostPath `/var/log` tylko do odczytu). Etykiety strumienia: `namespace`, `pod`, `container`, `stream` (`stdout`, `stderr`) i `level`; `level` dostaje tylko wartość z kontraktu wyżej (`DEBUG`, `INFO`, `WARNING`, `ERROR`) z pola `level` linii JSON, bo każda inna wartość tworzyłaby nowy strumień (Loki ma jeden tenant i limit 5000 aktywnych strumieni). Linia spoza JSON albo z inną wartością `level` nie ma etykiety `level`; wartość zostaje w treści linii i jest wyszukiwalna przez `| json`. Loki sam dodaje do strumienia etykietę `service_name` (nie wpływa na zapytania z kryteriów). Logów z monitoring i kube-system Alloy nie zbiera.
  - Zdarzenia Kubernetes z tych samych namespace'ów (`loki.source.kubernetes_events`, `log_format = "json"`): etykiety `job="loki.source.kubernetes_events"`, `namespace` (obiektu zdarzenia) i `instance`, linia JSON z polami m.in. `name`, `kind`, `reason`, `type`, `count`, `msg`, `sourcecomponent`, `sourcehost`; czas wpisu to ostatnie wystąpienie zdarzenia. Instancje Alloy tworzą klaster, więc każdy namespace czyta jedna z nich, a zdarzenie trafia do Lokiego raz.
  - Grafana: źródło `Loki` (uid `loki`, `http://loki.monitoring.svc:3100`) z `grafana.additionalDataSources` w wartościach kube-prometheus-stack.
  - Zapytania: `{namespace="shop", container="orders"} | json | level="ERROR"` (błędy orders), `{job="loki.source.kubernetes_events", namespace="shop"} | json | reason="BackOff"` (zdarzenia `BackOff`). Kubelet zapisuje `BackOff` dopiero przy drugim crashu kontenera w ciągu 10 min: po pierwszym restartuje od razu, potem czeka 10 s, 20 s, 40 s… (do 5 min).

Test: `tests/observability/test_logs.py` (marker `observability`); na działającym klastrze `uv run --locked pytest tests/observability/test_logs.py`. Sprawdza źródło Loki w Grafanie (`/api/datasources/uid/loki/health`), logi JSON z polami kontraktu (T27): frontend i orders z ostatnich 5 min (ruch Locusta) i anomaly-detector od startu kontenera (pomijany, gdy kontener działa dłużej niż 71 h, bo Loki trzyma logi 72 h), logi `level="ERROR"` orders po `fault-runner fault errors` (zapytanie z kryterium T17 i etykieta `level`) oraz zdarzenie `BackOff` po dwóch `fault-runner fault crash`. Test restartuje orders dwa razy, jak S5, więc alert PodRestarts wysyła e-mail.

- **Cechy ML (T20).** Pakiet `aiops` (`aiops/src/aiops/`): `aiops.prometheus.PrometheusClient(url)` pyta `GET /api/v1/query_range` (z hosta `http://localhost:9090` przez `make prometheus`, w klastrze `http://prometheus-operated.monitoring.svc:9090`), a `aiops.features.fetch_features(client, start, end)` (czasy ze strefą) zwraca ramkę wspólną dla eksportu, treningu (T23) i detektora (T24):
  - indeks `MultiIndex` (`service`, `timestamp`): `service` ∈ {frontend, orders}, `timestamp` w UTC co 30 s od `start` do `end` (ułamki sekund obcięte), pełna siatka kroków dla każdej usługi;
  - 9 kolumn float64 w kolejności tabeli reguł; kolumna to nazwa reguły bez `service:` z `:` zamienionym na `_` (np. `network_rx_bytes_rate1m`, `http_latency_p95_seconds_1m`), jak w `aiops/notebooks/01-prototyp.ipynb`;
  - wartość w kroku t to ostatnia ewaluacja reguły w (t − 30 s, t]: `last_over_time(<reguła>{namespace="shop"}[30s])`. Brak ewaluacji (np. restart Prometheusa) daje NaN, a nie wartość sprzed kilku minut z 5-minutowego lookbacku, poza trzema cechami `http_*`, w których każda brakująca wartość (brak serii, NaN, brak ewaluacji) to 0, więc lukę widać w pozostałych cechach;
  - `http_requests_rate1m`, `http_errors_ratio_rate1m` i `http_latency_p95_seconds_1m` bez serii (przed pierwszym żądaniem usługi) albo z NaN (bez ruchu) mają 0;
  - luka to kolejne kroki z NaN w którejkolwiek cesze; `aiops.features.max_gap_seconds(frame)` podaje najdłuższą lukę każdej usługi w sekundach.
  - klient zgłasza `PrometheusError` również dla odpowiedzi `success` o złej strukturze.

  Eksport: `uv run python -m aiops.export --from <ISO> --to <ISO> --out aiops/data/<nazwa>.parquet [--prometheus-url <URL>]` (czasy ISO 8601 ze strefą). Zapisuje ramkę do Parquet (pyarrow; `pd.read_parquet` przywraca indeks) i wypisuje JSON z polami `out`, `from`, `to`, `rows`, `features`, `max_gap_seconds`. Błąd Prometheusa albo brak połączenia: kod 1 bez pliku. EDA ruchu bazowego: `aiops/notebooks/02-eda.ipynb`.

Test: `aiops/tests` (bez klastra, `make unit`) na odpowiedziach `query_range` nagranych przez `aiops/tests/fixtures/record.py` do `aiops/tests/fixtures/query_range.json`; zmiana zapytania wymaga nowego nagrania. Sprawdza siatkę, kolumny i wartości ramki, zera bez ruchu, luki, plik Parquet, podsumowanie JSON i błędy CLI.

- **Model (T23).** `aiops.model` uczy osobny detektor dla `frontend` i `orders` na rozgrzewce i ocenia ramkę cech z punktu wyżej (wynik ≥ 0, większy = bardziej anomalny):
  - rozgrzewka: pierwsze `TRAIN_WINDOW` danych usługi; zmienna środowiska `<N>s` albo `<N>m` (N ≥ 1), domyślnie `30m` (e2e w CI: `10m`, T28); czyta ją `train_window()`, a `train_services(frame, name, window)` zwraca wytrenowany detektor każdej usługi;
  - `isolation-forest` (model T23): `StandardScaler` + `IsolationForest(n_estimators=200, random_state=42)`, wynik = −`score_samples`; `zscore` (próba poprawy): max |z| po cechach względem poprzednich 30 min danych, niezależnie od `TRAIN_WINDOW`, z odchyleniem nie mniejszym niż `STD_FLOOR`;
  - próg = 99,5. percentyl wyników z rozgrzewki (`THRESHOLD_PERCENTILE`), flaga anomalii = wynik > próg; skala wyniku i progu zależy od detektora, więc `aiops_anomaly_score` i `aiops_anomaly_threshold` (T24), rysowane razem na dashboardzie AIOps ([„Dashboardy”](#dashboardy)), pochodzą z tego samego detektora;
  - wiersz z NaN nie ma wyniku; IsolationForest uczy się tylko na pełnych wierszach, a `zscore` nie ocenia też kroków z mniej niż 10 wcześniejszymi wartościami którejkolwiek cechy; rozgrzewka z mniej niż 10 wynikami to błąd;
  - `zscores(frame)` daje z każdej cechy (IsolationForest: względem rozgrzewki, z tym samym `STD_FLOOR`); trzy cechy o największym |z| trafiają do raportu `aiops.score` na początku alertu, a do logu detektora (T24) przy przejściu w anomalię.

  Ocena offline: `uv run python -m aiops.train --data <plik>.parquet [--detector zscore] [--percentile <p>]` wypisuje JSON z oknem rozgrzewki (`from`, `to`), liczbą wyników (`rows`) i progiem każdej usługi; modelu nie zapisuje. `uv run python -m aiops.score --data <plik>.parquet --labels reports/runs/<id>/labels.jsonl [te same opcje]` uczy tak samo, liczy alerty `for: 1m` na całej siatce i uwzględnia te, które zaczynają się po rozgrzewce, i wypisuje raport JSON: progi, `scored_share` i `flagged_share` (odsetki ocenianych kroków z wynikiem i z flagą), oceniany zakres (`scored`), `detected` z `scenarios`, `false_alarms`, `false_alarms_per_hour`, `recall`, `precision`, `f1`, `mean_delay_seconds`, `detections` (alert, opóźnienie i `scored_share` okna wykrycia każdej etykiety) i `alerts` (usługa, początek, okno, `top_features`). Mianownikiem odsetków usług i godzin są wszystkie kroki ocenianego zakresu, także bez wyniku. Pokrycie okna wykrycia liczy się względem wszystkich kroków w tym oknie dla usługi docelowej.

  Definicje `aiops.evaluation` (T30, oba okna domknięte): wykrycie = pierwszy początek alertu usługi docelowej w [start, end + 5 min], fałszywy alarm = początek alertu poza wszystkimi oknami [start − 1 min, end + 5 min]; recall = wykryte / etykiety (`null` bez etykiet), precision = alerty w oknach / wszystkie alerty (`null` bez alertów), F1 = 2PR / (P + R) (`null` bez etykiet; w pozostałych przypadkach 0 bez alertów albo przy P + R = 0), `mean_delay_seconds` = średnie opóźnienie wykrytych scenariuszy (`null` bez wykryć). Notebook 01 (T09) liczy okna prawostronnie otwarte ([docs/detekcja.md](detekcja.md#jak-to-sprawdziliśmy)). Liczą się alerty zaczynające się po rozgrzewce. Kod 1: brak pliku, ramka inna niż z `aiops.export` (inne usługi lub kolumny, czas spoza jednej siatki UTC z krokiem 30 s), za mało danych w rozgrzewce, brak kroków po rozgrzewce, błędna linia `labels.jsonl` albo etykieta, która zaczyna się przed pierwszym ocenianym krokiem lub której domknięte okno wykrycia obejmuje kolejny krok siatki po końcu danych; kod 2: błędne opcje albo `TRAIN_WINDOW`.

Test: `aiops/tests/test_model.py`, `test_evaluation.py`, `test_train.py` i `test_score.py` (bez klastra, `make unit`) na syntetycznym ruchu w skali z klastra (fixtura `synthetic` w `aiops/tests/conftest.py`): potok i próg z issue T23, wykryty skok, najwyżej 1% normalnych punktów powyżej progu (IsolationForest uczony na 4 h danych, z-score na 30 min rozgrzewki), cecha stała w rozgrzewce, definicje wykrycia i fałszywego alarmu, oceniany zakres, pokrycie wynikami, błędy CLI.

- **Detektor (T24).** W namespace `aiops` działa jedna replika Deploymentu `anomaly-detector` (obraz z `aiops/Dockerfile`), z Service i ServiceMonitorem o tej samej nazwie. Port HTTP 8080: `/healthz` sprawdza proces niezależnie od gotowości modelu, `/metrics` wystawia metryki także w rozgrzewce. ServiceMonitor przyjmuje z `/metrics` tylko metryki `aiops_*` i zachowuje ich etykietę `service` (`frontend`, `orders`) dzięki `honorLabels: true`; filtr nie obejmuje serii generowanych przez Prometheusa, takich jak `up`. Seriom bez własnej etykiety `service` Prometheus nadaje `service="anomaly-detector"`.
  - Deployment ustawia `DETECTOR=zscore` (alternatywa: `isolation-forest`), `TRAIN_WINDOW=30m`, `PROMETHEUS_URL=http://prometheus-operated.monitoring.svc:9090` i `LOKI_URL=http://loki.monitoring.svc:3100`. `TRAIN_WINDOW` musi być wielokrotnością 30 s, co najmniej `10m` dla z-score albo `5m` dla IsolationForest. Błędne `DETECTOR` lub `TRAIN_WINDOW` daje log `ERROR` i kod wyjścia 2.
  - Rozgrzewka liczy się od startu procesu; restart zaczyna ją od nowa. Po `TRAIN_WINDOW` detektor uczy osobny model każdej usługi na przedziale [teraz − `TRAIN_WINDOW`, teraz). Nieudane pobranie cech lub za mało wyników opóźnia trening danej usługi do kolejnej próby po 30 s na przesuniętym oknie. Przy `10m` z-score nie ma zapasu: brak kroku w rozgrzewce opóźnia trening. Wytrenowany IsolationForest nie jest douczany.
  - Co 30 s detektor pobiera cechy wspólne dla obu usług: z [teraz − 30 min, teraz] dla z-score, z ostatniego kroku dla IsolationForest. W kroku treningu pobiera dłuższe z okien treningu i oceny. `±inf` to brak ewaluacji, jak NaN; bez wyniku ostatniego kroku detektor publikuje NaN i flagę 0.
  - Limity operacji I/O to 1,5 s dla Prometheusa i 5 s dla Lokiego. To nie są limity całego kroku. Błąd pobrania cech zeruje flagi i usuwa wyniki bez zmiany gotowości modeli i znacznika czasu ostatniej oceny. Wyniki i flagi obu usług są publikowane przed zapytaniami do Lokiego; znacznik czasu jest ustawiany po fazie oceny, jeśli oceniono co najmniej jedną usługę.

| Metryka | Typ | Znaczenie |
|---|---|---|
| `aiops_anomaly_score{service}` | gauge | wynik ostatniego kroku, większy = bardziej anomalny; początkowo NaN |
| `aiops_anomaly_threshold{service}` | gauge | próg z rozgrzewki; NaN przed treningiem |
| `aiops_anomaly{service}` | gauge | 1 = wynik ostatniego kroku powyżej progu; początkowo 0 |
| `aiops_model_ready{service}` | gauge | 1 = model wytrenowany; początkowo 0 |
| `aiops_last_evaluation_timestamp_seconds` | gauge | czas ostatniego kroku oceny (Unix, s); 0 przed pierwszą oceną |
| `aiops_scoring_errors_total` | counter | początkowo 0; rośnie przy błędzie pobrania cech, błędzie pobrania zdarzeń i nieudanym treningu usługi |

Kontener detektora w namespace `aiops` musi mieć nazwę `anomaly-detector`. Alloy przekazuje nazwę kontenera w etykiecie Loki `container`, po której panel „Logi detektora” wybiera strumienie.

Przejście flagi 0 → 1 zapisuje jedną linię `WARNING` z `msg="anomaly detected: <usługa>"`. Oprócz pól kontraktu ma `target`, `detector`, `score`, `threshold`, `top_features` (trzy cechy o największym |z| jako `{feature, value, z}` z zachowanym znakiem `z`) i `events`. Loki zwraca najwyżej pięć najnowszych zdarzeń z poprzednich 10 min: `{job="loki.source.kubernetes_events", namespace="shop"} | json | type="Warning" | name=~"<usługa>-.*"`. Każde ma `ts`, `kind`, `name`, `reason`, `count`, `msg`. Detektor odczytuje obiekty JSON tylko z linii o długości do 16 384 znaków i zachowuje wyłącznie wartości skalarne JSON; pozostałe zastępuje `null`. Niepoprawna lub zbyt długa linia trafia do `msg` przycięta do tego limitu. Pusta lista oznacza brak zdarzeń, `null` — błąd pobrania. W Grafanie (Explore, źródło Loki): `{namespace="aiops", container="anomaly-detector"} | json | target="orders"`.

`top_features` opisują krok, w którym flaga przeszła z 0 na 1, a nie cały incydent. Analiza powstaje raz na przejście i nie jest powtarzana, gdy w trwającej anomalii dominują potem inne cechy. Przy S1 flaga może zapalić się od małego odchylenia (np. opóźnienia p95) jeszcze przed wzrostem CPU, więc `cpu_usage_ratio_of_limit` nie zawsze jest wśród trzech cech w logu. Przebieg wyniku w całym incydencie pokazują `aiops_anomaly_score` i dashboard AIOps.

Pierwsza linia analizy `orders` z przebiegu `t24-s1-20261206T034133Z` (S1 nie musi wywołać zdarzeń Warning):

```json
{
  "ts": "2026-12-06T03:43:13.516+00:00",
  "level": "WARNING",
  "service": "anomaly-detector",
  "route": null,
  "status": null,
  "duration_ms": null,
  "msg": "anomaly detected: orders",
  "target": "orders",
  "detector": "zscore",
  "score": 13.851149786232966,
  "threshold": 2.085904017314003,
  "top_features": [
    {
      "feature": "cpu_usage_ratio_of_limit",
      "value": 0.2836264748725422,
      "z": 13.851149786232966
    },
    {
      "feature": "http_latency_p95_seconds_1m",
      "value": 0.044166666666666674,
      "z": 3.9416080246913587
    },
    {
      "feature": "http_requests_rate1m",
      "value": 0.31111111111111106,
      "z": -1.4582915748534273
    }
  ],
  "events": []
}
```

Testy: `aiops/tests/test_detector.py` i `aiops/tests/test_loki.py` (`make unit`); na klastrze `tests/observability/test_anomaly_detector.py` sprawdza etykiety `service`, gotowość modeli po rozgrzewce i zapytanie do Lokiego o zdarzenia Warning.

## Alerty

| Alert | Detektor | Warunek | `for` | Etykiety |
|---|---|---|---|---|
| HighCPU | rules | `service:cpu_usage_ratio_of_limit > 0.8` | 2m | `detector=rules`, `severity=warning` |
| HighMemory | rules | `service:memory_working_set_ratio_of_limit > 0.85` | 2m | jw. |
| HighErrorRate | rules | `service:http_errors_ratio:rate1m > 0.05` | 2m | jw. |
| HighLatency | rules | `service:http_latency_p95_seconds:1m > 0.3` | 2m | jw. |
| PodRestarts | rules | `service:restarts:increase5m > 0` | 0m | jw. |
| PolicyDeniedConnections | rules (Hubble) | `service:policy_drops:rate1m > 0` | 1m | jw. |
| AnomalyDetected | ml | `max by (service) (aiops_anomaly) == 1 and on () (time() - max(aiops_last_evaluation_timestamp_seconds) < 60)` | 1m | `detector=ml`, `severity=warning` |
| AnomalyDetectorStale | — | Pod ma gotowy model, ale ostatnia ocena ma ponad 120 s lub brakuje jej znacznika czasu | 2m | `component=anomaly-detector`, `severity=warning` |
| AnomalyDetectorRestarted | — | Wzrost licznika restartów kontenera detektora w ciągu 10 min | 0m | jw. |
| AnomalyDetectorNotReady | — | W podzie co najmniej jeden model nie jest gotowy po 45 min od startu kontenera | 0m | jw. |
| AnomalyDetectorScoringErrors | — | Średnio ponad jeden błąd na minutę w oknie 5 min | 5m | jw. |
| IncidentConfirmed | hybrid | `max by (service) (aiops_anomaly) == 1` z tą samą klauzulą świeżości co AnomalyDetected `and on (service) count by (service) (ALERTS{alertstate="firing", detector="rules"})` | 0m | `detector=hybrid`, `severity=critical` |

Alerty regułowe są w PrometheusRule `rules-baseline` (`deploy/observability/alert-rules.yaml`, T19, krok 30 s). Wejściem są tylko reguły `service:*`, więc każdy alert ma etykiety `namespace="shop"` i `service`, a adnotacje `summary` i `description` są po polsku. Bez ruchu HTTP reguły `http_errors_ratio` i `http_latency_p95` mają NaN, więc HighErrorRate i HighLatency nie wystrzelą. `make manifests` (job `manifests` w CI) sprawdza `spec` każdego PrometheusRule z wyniku `kustomize build` przez `promtool check rules`; `yq` wycina `spec` do osobnego pliku.

Alert ML jest w PrometheusRule `ml-anomaly` (`deploy/observability/ml-alert-rules.yaml`, T24, krok 30 s). `max by (service)` daje jeden alert na usługę niezależnie od poda detektora. Klauzula świeżości liczy flagę tylko, gdy od oceny minęło mniej niż 60 s; bez znacznika czasu warunek alertu nie jest spełniony. Zatrzymany krok detektora może więc przedłużyć poprzednią flagę najwyżej do 60 s od ostatniej oceny: jeden dodatni wynik nie spełni `for: 1m`, dwa kolejne mogą już spełnić ten warunek.

Alert hybrydowy jest w PrometheusRule `hybrid-incident` (`deploy/observability/hybrid-alert-rules.yaml`, T25, krok 30 s). Strona ML to flaga detektora (bez `for` alertu AnomalyDetected) z tą samą klauzulą świeżości, a strona reguł to seria `ALERTS` alertu `detector="rules"` w stanie `firing` (pending się nie liczy) dla tego samego `service`. Wynik ma tylko etykietę `service`, a adnotacja `description` wymienia działające alerty regułowe po nazwie. Testy jednostkowe: `tests/rules/incident-confirmed.test.yaml` (`promtool test rules` w `make manifests`). Opis decyzji i oczekiwane alerty S1–S7: [docs/detekcja.md](detekcja.md#hybrydowość-detekcji).

Ta sama grupa ML wysyła alerty o stanie detektora dla poszczególnych podów w `aiops`. Czas startu i restarty kontenera pochodzą z kube-state-metrics; próg gotowości to `TRAIN_WINDOW=30m` z Deploymentu plus 15 min zapasu. Alerty stanu mają `component=anomaly-detector` zamiast `detector`, więc zapytania `ALERTS{detector!=""}` nie traktują ich jako detekcji. Niedostępny cel scrape nadal obejmuje alert `TargetDown` z chartu.

Odbiorca: Alertmanager → Mailpit (SMTP `mailpit.monitoring.svc:1025`). Konfiguracja Alertmanagera jest w wartościach chartu (`alertmanager.config` w `deploy/observability/values/kube-prometheus-stack.yaml`), więc zmienia ją `make observability`:
- `route`: odbiorca `mailpit`, `group_by: [alertname, service]`, `group_wait: 30s`, `group_interval: 5m` (z chartu), `repeat_interval: 4h`. Watchdog i InfoInhibitor z reguł chartu idą do odbiorcy `null`. Pozostałe alerty chartu (np. KubePodCrashLooping) też trafiają do Mailpit;
- trasa `severity="critical"` (T25: IncidentConfirmed oraz krytyczne alerty z reguł chartu) do odbiorcy `mailpit-krytyczny` z `group_wait: 0s`; grupowanie, `group_interval` i `repeat_interval` dziedziczy po trasie głównej;
- `mailpit`: e-mail od `alertmanager@platforma.local` do `zespol@platforma.local`, `require_tls: false`. Temat ma postać `[FIRING:<liczba alertów>] <alertname> <service> (<wspólne etykiety>)`, np. `[FIRING:1] PolicyDeniedConnections orders (rules shop … warning)`; treść zawiera etykiety i adnotacje. E-maila o rozwiązaniu alertu nie ma (`send_resolved` domyślnie wyłączone dla e-maili);
- `mailpit-krytyczny`: ten sam adresat i serwer, temat z prefiksem: `[KRYTYCZNY] [FIRING:1] IncidentConfirmed orders (hybrid critical)` (nagłówek `Subject` z szablonem `email.default.subject`);
- `inhibit_rules` i `global` zostają z chartu (Helm scala mapy, a listy zastępuje). Reguła chartu „critical wycisza warning” wymaga równych `namespace` i `alertname`, więc IncidentConfirmed (bez `namespace`) nie wycisza HighErrorRate ani AnomalyDetected.

Mailpit (`deploy/observability/mailpit/`, stosuje go `make deploy`) przyjmuje pocztę na porcie 1025 i pokazuje ją w UI pod http://localhost:8025 (NodePort 30825). Trzyma najwyżej 1000 wiadomości w SQLite w `/tmp` (`emptyDir`), więc poczta znika z podem. Działa jako UID 10001, z tym samym securityContext co workloady w namespace'ach restricted, choć monitoring ma PSA privileged. Usługa `mailpit` (SMTP i HTTP) jest typu ClusterIP; UI wystawia osobna usługa `mailpit-ui` (tylko port HTTP), którą overlay `local` zmienia na NodePort 30825, tak jak frontend. Szukanie po API: `curl 'localhost:8025/api/v1/search?query=subject:PolicyDeniedConnections'`.

Czas od zdarzenia do e-maila to suma: scrape (15 s), okno `rate` (1 min), krok reguł nagrywających i alertów (30 s), `for` alertu i `group_wait` (30 s). Zmierzone na kind (T19): PolicyDeniedConnections (`for: 1m`) 110–130 s od pierwszej próby intruder → orders (2 pomiary), HighErrorRate (`for: 2m`) 196 s od startu S3, osobny e-mail dla frontend i orders.

Dla ML na opóźnienie składają się: scrape cAdvisora i reguły `service:*`, pętla detektora (0–30 s), scrape detektora (0–15 s), ewaluacja alertu (0–30 s), `for: 1m` i `group_wait: 30s`. W przebiegu `t24-s1-20261206T034133Z` od startu S1 do pierwszej analizy minęło 40,516 s, do pierwszej próbki flagi 57 s, do `pending` 82 s, do pierwszej próbki `firing` 147 s, a do e-maila **172,141 s**. Flagę i alert odczytano z siatki co 5 s.

Surowe próbki Prometheusa i czasy z Mailpit pokazują, że w obu próbach na tym samym podzie od pierwszej podwyższonej próbki reguły CPU `orders` do e-maila mijało 155,5 s: krok detektora nastąpił 23,8 s po ewaluacji reguły, scrape odczytał flagę 13,7 s po kroku, alert wszedł w `pending` 28 s po scrape'ie, a następnie zadziałały `for: 1m` i `group_wait: 30s`. Różnica wynikała z fazy startu S1 względem ewaluacji reguły CPU: pierwsza podwyższona próbka pojawiła się po 38,7 s w pierwszej próbie i po 16,7 s w drugiej. Kryterium 180 s dotyczy jednego przebiegu przy gotowym modelu i bez alertu tej usługi przed S1; nie jest gwarancją dla każdego przebiegu. Obie próby opisuje [wynik T24](detekcja.md#wynik-w-klastrze-t24).

Testy (T27): `tests/observability/test_alertmanager.py` (marker `observability`) czyta konfigurację wczytaną przez Alertmanagera (`config.original` z `GET /api/v2/status`). Sprawdza trasę główną (odbiorca `mailpit`, `group_by: [alertname, service]`), brak integracji u odbiorcy `null` i to, że jedyną integracją pozostałych odbiorców tras jest e-mail na podane wyżej adresy i serwer SMTP. Sprawdza, czy istnieje dokładnie jedna trasa z samym `severity="critical"`, a dla przykładowego alertu `IncidentConfirmed` orders odtwarza wybór trasy z uwzględnieniem matcherów, `continue` oraz dziedziczenia odbiorcy i `group_wait`. Ten alert musi trafić na dokładnie jedną trasę z `group_wait: 0s` i tematem e-maila z prefiksem `[KRYTYCZNY]`. `tests/e2e/test_alert_flow.py` (marker `e2e`) sprawdza przepływ przez API Mailpit (`/api/v1/messages`). Rozpoznaje wiadomości po `alertname` i `service` w temacie. Liczą się tylko nowe wiadomości, których znacznik odbioru w Mailpit przypada w ciągu 5 min od pierwszego polecenia. S1 (`fault-runner fault cpu --seconds 240`, zatrzymany po e-mailu) daje `AnomalyDetected` orders. Skan intrudera jak S7 daje `PolicyDeniedConnections` i `[KRYTYCZNY] … IncidentConfirmed` orders; treść drugiego e-maila musi zawierać `PolicyDeniedConnections`. Skan sam wywołuje `AnomalyDetected` orders, więc w pełnym przebiegu idzie po S1. Przed S1 i skanem model orders musi być gotowy. S1 wymaga 30 min bez aktywnego `AnomalyDetected` orders (historia z-score), a skan 21 min bez aktywnego `PolicyDeniedConnections` ani `IncidentConfirmed` orders: 15 min ponawiania wysyłki rozwiązanego alertu przez Prometheusa, 5 min na `group_interval` Alertmanagera i minuta zapasu. Po S1 test czeka do 5 min na powrót orders do stanu bazowego (brak alertów regułowych i aktualna flaga ML równa 0), po czym ponownie sprawdza okna przed skanem. Jeżeli S1 sam wywoła `IncidentConfirmed`, komunikat błędu podaje godzinę ponowienia i wskazuje, żeby potem uruchomić tylko testy skanu (`uv run --locked pytest tests/e2e -k intruder_scan`), bez S1. Gdy model nie jest gotowy, komunikat podaje godzinę końca rozgrzewki. Plik sterujący skanem `/tmp/t27-scan.run.<run-id>` jest osobny dla każdego przebiegu. ConfigMap `intruder/t27-alert-flow-lock` pozwala uruchomić tylko jeden przebieg e2e T27 naraz. Test zgłasza „nie można zająć blokady T27”, jeśli nie uda się utworzyć ConfigMap, np. gdy trwa inny przebieg lub po przerwanym przebiegu została blokada. Usuń ją ręcznie tylko po upewnieniu się, że nie trwają już test, awaria CPU ani skan: `kubectl --context kind-secure-k8s-aiops -n intruder delete configmap t27-alert-flow-lock`. Opóźnienia e-maili trafiają do właściwości JUnit `email_delay_seconds:<alert>`. Wszystkie testy na klastrze uruchamia `make test`: najpierw e2e, potem obserwowalność i bezpieczeństwo, z wynikami w `reports/junit-test.xml` i `reports/test.html`.

**Ewaluacja detekcji (T30).** `uv run --locked python -m aiops.evaluate --run reports/runs/<id> [--prometheus-url <URL>]` (domyślnie `http://localhost:9090`, `make prometheus`) ocenia alerty przebiegu `chaos/run.py` ([„Scenariusze awarii”](#scenariusze-awarii)). Czyta `run.json` i `labels.jsonl` oraz surowe próbki `ALERTS{detector=~"rules|ml|hybrid"}` z zakresu obejmującego (`start` − 5 min, `end`] przebiegu (`GET /api/v1/query` z selektorem zakresu, `aiops.prometheus.PrometheusClient.query_samples`):
- epizod (`aiops.alerts`) to kolejne próbki tej samej pary (`alertname`, `service`) w jednym stanie (`pending` albo `firing`) i z tą samą etykietą `detector`, oddalone o najwyżej 45 s (grupy reguł liczą się co 30 s); dłuższa przerwa zaczyna nowy epizod;
- detektory i ich źródła (etykieta `detector`): `rules` (`rules`), `ml` (`ml`), `hybrid-or` (`rules` i `ml`), `hybrid-and` (`hybrid`, czyli `IncidentConfirmed`). Alert detektora to okres, w którym działa co najmniej jeden epizod `firing` jego źródeł dla tej samej usługi: epizod trwa od pierwszej próbki do 30 s po ostatniej, a nakładające się albo stykające epizody tworzą jeden alert. Początek alertu to pierwsza próbka, a `end` w raporcie to czas ostatniej próbki `firing`;
- liczą się alerty z początkiem w [`start`, `end`] przebiegu, więc alert, który zaczął się przed przebiegiem, się nie liczy. Wykrycie, fałszywy alarm i miary jak w `aiops.evaluation` (wyżej, „Model (T23)”); godziny = `end` − `start`;
- dostępność danych Prometheusa w (`start` − 5 min, `end`] sprawdzają próbki `ALERTS{alertname="Watchdog", alertstate="firing"}`: luka nie może przekraczać 2 min, także na brzegach zakresu. To nie potwierdza, że grupy `rules-baseline`, `ml-anomaly` i `hybrid-incident` były ewaluowane;
- wynik: `detection-report.json` i `detection-report.md` w katalogu przebiegu (nadpisywane; Markdown także na stdout). JSON: `run` (nazwa katalogu), `commit`, `scored` (`from`, `to`, `hours`), `truncated_windows` (scenariusze, których okno wykrycia kończy się po `end`) i `detectors.<nazwa>`: `sources`, `scenarios`, `detected`, `recall`, `precision`, `f1`, `mean_delay_seconds`, `false_alarms`, `false_alarms_per_hour`, `detections` (`scenario`, `name`, `target`, `start`, `end`, `alert`, `alertnames`, `delay_seconds`, `active_at_start`, `pending_only`) i `alerts` (`service`, `start`, `end`, `alertnames`, `scenario`; `scenario: null` = fałszywy alarm). `detections[].alertnames` zawiera tylko źródła, których epizody zaczęły się wraz z alertem dającym wykrycie (`DetectorAlert.start_alertnames`); `alerts[].alertnames` zawiera pełny skład scalonego alertu (`DetectorAlert.alertnames`). `detections[].active_at_start` to `null` albo `start` i `alertnames` (pełny skład) alertu detektora usługi docelowej trwającego już na starcie okna; dopóki trwa, nowy alert tej usługi nie może się zacząć. `pending_only` wymienia źródła dla usługi docelowej, których epizod `pending` nakłada się na okno wykrycia i nie przeszedł w `firing`; pomija epizody, których wynik wypada po końcu pobranych danych;
- kod 1: brak lub błąd `run.json` (także `end` = `null`, czyli przebieg trwa) albo `labels.jsonl`, etykieta poza przebiegiem, błąd zapisu raportów, błąd Prometheusa (także seria `ALERTS` bez `alertname`, `alertstate` albo `detector`) albo luka w pokryciu danymi Prometheusa. W przypadku luki komunikat na stderr to `gap in Prometheus data coverage (Watchdog samples) between <from> and <to>: the cluster may have been recreated, Prometheus may have been down or the data may be older than the 3 d retention`. Kod 2: błędne opcje;
- e2e w CI (T28, krok „Ewaluacja detekcji (T30)” w `.github/workflows/e2e.yml`): po `chaos/run.py --scenarios S1,S3,S7 --gap 4m --run-id e2e` port-forward Prometheusa i `uv run --locked python -m aiops.evaluate --run reports/runs/e2e`; raport Markdown trafia też do podsumowania przebiegu, a pliki do artefaktu `e2e-reports`. Przy `--gap` krótszym niż 5 min okno ostatniego scenariusza (w CI: S7) trafia do `truncated_windows`.

Test: `aiops/tests/test_prometheus.py`, `test_alerts.py` i `test_evaluate.py` (bez klastra, `make unit`): zapytanie o surowe próbki, epizody i przerwy, scalanie alertów detektora (także reguł i ML o różnej fazie), źródło dołączające po oknie wykrycia (jest w pełnym składzie, ale nie na liście źródeł wykrycia), alerty tylko `pending`, alarm trwający na starcie okna, dostępność danych sprawdzana próbkami Watchdog, miary czterech detektorów i raport Markdown na syntetycznych odpowiedziach Prometheusa, ucięte okno i błędy CLI. Wyniki na klastrze: [docs/detekcja.md](detekcja.md#ewaluacja-na-klastrze-t30).

## Dashboardy

Trzy dashboardy Grafany (T22) są plikami JSON w `deploy/observability/dashboards/`. `deploy/observability/kustomization.yaml` tworzy z każdego pliku ConfigMapę w namespace `monitoring` (`configMapGenerator`: `dashboard-platforma`, `dashboard-bezpieczenstwo`, `dashboard-aiops`) z etykietą `grafana_dashboard: "1"` i bez sufiksu z hasza. `make deploy` (krok `make up`) aktualizuje ConfigMapy w miejscu, a sidecar Grafany z kube-prometheus-stack (`grafana.sidecar.dashboards`) wczytuje je ze wszystkich namespace'ów bez restartu poda. Grafana nie zapisuje zmian tych dashboardów z UI (`allowUiUpdates: false` w chartcie), więc zmiany wprowadza się w plikach JSON.

| Dashboard | Adres | Panele |
|---|---|---|
| Platforma | http://localhost:3000/d/platforma | pody Ready i nie Ready w shop, loadgen, aiops, intruder, monitoring i kube-system; dla frontend i orders z reguł `service:*`: CPU i pamięć względem limitu, restarty (5 min), żądania/s, udział 5xx i p95, z przerywanymi liniami progów alertów dla CPU, pamięci, 5xx i p95, widocznymi tylko wtedy, gdy seria zbliży się do progu (oś Y dopasowuje się do danych) |
| Bezpieczeństwo | http://localhost:3000/d/bezpieczenstwo | sumy w zakresie czasu: odrzucenia `POLICY_DENIED`, wszystkie odrzucenia Hubble, „Odmowy autoryzacji API (403)” i „Odrzucenia przy obsłudze żądania (403)”; odrzucenia według powodu, tempo `POLICY_DENIED` (cały klaster i `service:policy_drops:rate1m`), tabela odrzuceń według powodu, źródła i celu, odpowiedzi 403 według `verb` i `resource` oraz seria „odmowy autoryzacji” |
| AIOps | http://localhost:3000/d/aiops | `aiops_anomaly_score` z `aiops_anomaly_threshold` dla frontend i orders, `aiops_anomaly`, `aiops_model_ready`, przyrost `aiops_scoring_errors_total`; alerty z etykietą `detector` aktywne na końcu zakresu i ich okresy aktywności; logi detektora i zdarzenia Warning z Lokiego |

- Wspólne ustawienia: uid jak w adresie, tag `secure-k8s-aiops` (łącza między dashboardami), strefa UTC, ostatnia godzina, odświeżanie co 30 s. Źródła danych po uid: `prometheus` i `loki`.
- Każdy dashboard ma w `annotations.list` zapytanie „Scenariusze” z sekcji „Scenariusze awarii”, więc okna przebiegów `chaos/run.py` są czerwonymi regionami na panelach z osią czasu.
- „Pody nie Ready” liczy pody z `kube_pod_info` bez warunku Ready = true (także Pending, który tego warunku jeszcze nie ma), z pominięciem zakończonych (`Succeeded`). Jeśli na końcu zakresu Prometheus nie ma celu `kube-state-metrics` lub któryś z tych celów jest niedostępny, panel pokazuje „No data”. Przy działającym scrape i braku niegotowych podów pokazuje 0.
- „Odmowy autoryzacji API (403)” liczą odmowy całego filtra autoryzacji: `authorization_attempts_total{result=~"denied|no-opinion"}` (bez etykiet zasobu). Przykładem jest odmowa RBAC bez pasującej reguły (`no-opinion`). Zapada przed obsługą zasobu, więc nie trafia do `apiserver_request_total`. Z kolei `apiserver_request_total{code="403"}` liczy 403 z obsługi żądania, np. pod odrzucony przez Pod Security Admission.
- Cztery liczniki Bezpieczeństwa zależą od scrape'u źródła na końcu zakresu: `hubble-metrics` dla odrzuceń Hubble, `apiserver` dla odpowiedzi 403. Jeśli Prometheus nie ma wtedy celu tego zadania lub któryś z jego celów jest niedostępny (np. agent Cilium na jednym z trzech węzłów), licznik pokazuje „No data”, nawet gdy w zakresie zapisano zdarzenia, więc „No data” nie oznacza zera. Przy działającym scrape i braku zdarzeń pokazuje 0.
- Sumy w zakresie czasu (`increase(…[$__range])`) i panele z `rate` nie liczą zdarzeń sprzed pierwszego scrape'u nowej serii licznika (scrape co 15 s; np. odrzuceń nowej pary źródło–cel albo odpowiedzi 403 z nową kombinacją etykiet), z tego samego powodu co `service:policy_drops:rate1m` w sekcji „Kontrakt metryk i logów”.
- „Alerty w czasie”: `ALERTS` ma serie `firing` tylko podczas aktywności, więc zapytanie dokłada po rozwiązaniu alertu wartość 0 (`max_over_time(…[$__range]) * 0`) i pasek kończy się w chwili rozwiązania.
- Panele `aiops_*` mają dane od startu detektora (T24); wynik i próg pojawiają się po rozgrzewce. Panele wyniku, stanu i gotowości korzystają z etykiety `service` ∈ {frontend, orders}. Przy domyślnym `honorLabels: false` Prometheus przeniósłby tę etykietę do `exported_service`; ServiceMonitor detektora zachowuje ją przez `honorLabels: true`.
- „Logi detektora” wybierają strumienie pasujące do `{namespace="aiops", container="anomaly-detector"}`. Kontrakt T24 wymaga tej nazwy kontenera, ponieważ Alloy przekazuje ją jako etykietę `container`. Zdarzenia Kubernetes nie mają tej etykiety i trafiają do osobnego panelu „Zdarzenia Kubernetes (Warning)”.

Test: `tests/observability/test_dashboards.py` (marker `observability`); na działającym klastrze `uv run --locked pytest tests/observability/test_dashboards.py`. Sprawdza, że `GET /api/search` z tagiem `secure-k8s-aiops` zwraca dokładnie trzy dashboardy z tabeli (uid i tytuł), że każde zapytanie każdego panelu wczytanego przez Grafanę wykonuje się bez błędu (`POST /api/ds/query`, ostatnia godzina) i że zapytania Platformy zwracają skończone wartości, w panelach usług dla frontend i orders (ruch Locusta; test czeka do 3 min na dane).

Zrzuty po przebiegu `chaos/run.py --scenarios S3,S5,S7 --gap 1m` (czerwone regiony to okna S3, S5 i S7). Podczas przebiegu wywołano 10 odmów RBAC (`kubectl --as=dev --as-group=team:developers -n shop get secrets`), które zwiększają licznik odmów autoryzacji, i 10 odrzuceń poda z `privileged: true` przez Pod Security (`kubectl apply --dry-run=server`). Licznik „Odrzucenia przy obsłudze żądania (403)” pokazuje na zrzucie 7 z tych 10, bo seria `apiserver_request_total` tych odrzuceń powstała przy pierwszym z nich, a odrzucenia sprzed jej pierwszego scrape'u nie są liczone (punkt o sumach w zakresie czasu wyżej):

![Dashboard Platforma: udział 5xx w oknie S3 i restarty orders w oknie S5](img/grafana-platforma.png)

![Dashboard Bezpieczeństwo: odrzucenia POLICY_DENIED intruder → orders w oknie S7, odmowy autoryzacji API i odrzucenia Pod Security (403)](img/grafana-bezpieczenstwo.png)

Zrzut AIOps pochodzi z przebiegu `chaos/run.py --scenarios S1 --gap 1m` (T24, `t24-s1-20261206T034133Z`):

![Dashboard AIOps: S1 w orders — wynik ponad progiem, AnomalyDetected dla orders i frontend oraz log analizy orders](img/grafana-aiops.png)

## Sekrety

Sekrety tworzy `make secrets` (`scripts/secrets.sh`, krok `make up`): tylko brakujące, z `openssl rand -hex 32`, bez zapisu wartości na dysk i bez wypisywania; nigdy nie trafiają do git. `orders-api-token` i `fault-token` (ta sama wartość w shop i loadgen) skrypt tworzy od T04, `grafana-admin` (użytkownik `admin`, losowe hasło) od T16, bo bez niego Grafana nie wstaje. Hasło Grafany wypisuje na żądanie `make grafana-password` (T14). Pilnują tego (T14): `tests/security/test_secrets.py` (w plikach `deploy/` i w wyniku `kustomize build` overlayów nie ma Secretu z `data` ani `stringData`, a `make gitleaks` nie ma znalezisk w historii HEAD) oraz hook pre-commit z gitleaksem (`.pre-commit-config.yaml`), który lokalnie blokuje commit z sekretem.

| Secret | Namespace | Klucze | Użycie |
|---|---|---|---|
| `orders-api-token` | shop | `token` | frontend → orders (`Authorization: Bearer`); obie usługi czytają go ze zmiennej `ORDERS_API_TOKEN` |
| `fault-token` | shop, loadgen | `token` (ta sama wartość) | fault-runner → orders (`X-Fault-Token`); orders czyta go ze zmiennej `FAULT_TOKEN`, fault-runner z pliku `/var/run/secrets/fault-token/token` |
| `grafana-admin` | monitoring | `admin-user`, `admin-password` | logowanie do Grafany |

## Ruch (Locust)

Locust (T18) daje stały ruch do frontendu, na którym uczy się detektor (T20, T23). Deployment `locust` w loadgen (`deploy/base/locust/`) uruchamia Locusta w trybie headless, bez interfejsu WWW i bez portu. Host to `http://frontend.shop.svc:8080`, a `locustfile.py` trafia do ConfigMap przez `configMapGenerator`. Nazwa ConfigMap ma sufiks z hasza treści, więc zmiana pliku i `make deploy` restartują poda.

- **Użytkownicy:** `LoadTestShape` (`SineWithNoise`) wyznacza ich liczbę jako 10 + 8·sin(2πt / 30 min) plus szum gaussowski (σ = 1,5 użytkownika, losowany raz na minutę). Wynik jest zaokrąglany i obcinany do 2–18. Sinusoida zaczyna się od startu kontenera, a test nie kończy się sam.
- **Żądania:** każdy użytkownik w 70% iteracji wysyła `GET /`, a w 30% `POST /order` z losowym produktem z katalogu frontendu i ilością 1–3. Między iteracjami czeka 1–3 s, więc ruch to ok. 1–9 żądań/s.
- **Wyniki:** ruch widać w `service:http_requests:rate1m{service="frontend"}`. Logi Locusta (`kubectl -n loadgen logs deploy/locust`) pokazują tylko zmiany liczby użytkowników (`--only-summary`).

Test: `tests/observability/test_traffic.py` (marker `observability`). Do reguły `service:http_requests:rate1m{service="frontend"}` z ostatniej godziny (krok 30 s) dopasowuje sinusoidy o okresach 10–60 min. Najlepsza ma okres 30 ± 5 min, amplitudę co najmniej 0,3 średniej i R² co najmniej 0,5. Godzina ruchu musi upłynąć od startu kontenera locust plus 5 min rozgrzewki; wcześniej test jest pomijany. W tej godzinie nie może być skoku ruchu S6 (`fault-runner spike --users 50`): kilkadziesiąt żądań/s przez 3 min psuje dopasowanie i test nie przechodzi. Krótki ruch z `fault-runner spike --users 2` w `test_metrics.py` mu nie przeszkadza. Przepływy Locusta sprawdza `tests/security/test_network_policies.py`.

## Scenariusze awarii

Wszystkie endpointy `/faults/*` należą do `orders`, są aktywne tylko przy `FAULTS_ENABLED=true` (overlay `local`; w `base` jest `false`, a endpointy zwracają wtedy 404) i wymagają nagłówka `X-Fault-Token` (brak lub zły token: 403). `POST /faults/stop` kończy bieżącą awarię.

- Naraz działa jedna awaria; nowa zastępuje bieżącą. Awaria kończy się sama po `seconds` (domyślne wartości jak w tabeli, zakres 1–3600).
- Odpowiedź: 202 i `{"fault": "<nazwa>", "ends_at": "<czas UTC>"}`; `stop` zwraca 200 i `{"stopped": "<nazwa>"}` albo `null`.
- `errors` (`ratio` ∈ (0, 1]) i `latency` (`ms` ∈ [1, 10000]) działają na trasach `/orders`. Odsetek błędów jest deterministyczny: przy `ratio=0.5` co druga odpowiedź to 500.
- `memory` (`target_ratio` ∈ (0, 0.95]) zajmuje `target_ratio × memory.max − memory.current` z cgroup v2; bez limitu pamięci kontenera zwraca 409.
- `crash` kończy proces kodem 1 zaraz po wysłaniu odpowiedzi 202; trzy crashe S5 (0, 60 i 120 s od początku okna) wysyła orkiestrator `chaos/run.py` (T21).
- Klient: `fault-runner fault <nazwa> [--seconds N] [--param k=v]`, `fault-runner stop`, `fault-runner spike --users N --seconds S` w podzie `loadgen/fault-runner` (`kubectl exec`).

| ID | Nazwa | Cel | Mechanizm | Czas | Oczekiwane alerty |
|---|---|---|---|---|---|
| S1 | cpu | orders | `POST /faults/cpu?seconds=240`: pętla obciążająca CPU | 4 min | HighCPU, AnomalyDetected |
| S2 | memory | orders | `POST /faults/memory?seconds=180&target_ratio=0.9`: alokacja do 90% limitu pamięci (odczyt z cgroup) | 3 min | HighMemory, AnomalyDetected |
| S3 | errors | orders | `POST /faults/errors?seconds=180&ratio=0.5`: 50% odpowiedzi 500 | 3 min | HighErrorRate, AnomalyDetected, IncidentConfirmed |
| S4 | latency | orders | `POST /faults/latency?seconds=180&ms=500` | 3 min | HighLatency, AnomalyDetected |
| S5 | crash | orders | `POST /faults/crash` 3 razy co 60 s | 3 min | PodRestarts, AnomalyDetected |
| S6 | spike | frontend | `fault-runner spike --users 50 --seconds 180` | 3 min | AnomalyDetected (reguły nie mają progu na skok ruchu) |
| S7 | scan | orders | intruder: `curl -m 1` na IP poda orders, porty 8080, 22, 80, 443, 5432 i 6379 naraz, co 1 s | 2 min | PolicyDeniedConnections, AnomalyDetected |

S1 trwa 4 min, bo `HighCPU` (`for: 2m`) potrzebuje 5 kolejnych ewaluacji powyżej progu, a według modelu z T21 `service:cpu_usage_ratio_of_limit` (rate z 1 min) przekracza 0,8 przez czas awarii minus ok. 36 s. W przebiegu `t21-pelny` wskaźnik spadł po 120 i 150 s poniżej 0,8 i `HighCPU` nie wystrzelił (pomiar i otwarta decyzja: [docs/detekcja.md](detekcja.md#ryzyka-dla-innych-zadań)). S7 celuje w IP poda, bo usługa `orders` wystawia tylko port 8080: odrzucenie `POLICY_DENIED` po stronie orders daje tylko połączenie, które dociera do poda.

**Orkiestrator (T21).** `uv run --locked python chaos/run.py [--scenarios S1,…,S7] [--gap 10m] [--run-id <id>]` na hoście (kubectl z `mise.toml`, kontekst ze zmiennej `KUBE_CONTEXT`, domyślnie `kind-secure-k8s-aiops`; Grafana pod http://127.0.0.1:3000):
- `--scenarios` wykonuje się w podanej kolejności (domyślnie S1–S7). `--gap` (`<N>s` albo `<N>m`, domyślnie `10m`) to przerwa przed każdym scenariuszem i po ostatnim, jak w `aiops/notebooks/01-prototyp.ipynb`; S1–S7 z `--gap 10m` trwa 101 min. `--run-id` (litery, cyfry, `.`, `_`, `-`; domyślnie czas startu UTC, np. `20261124T100000Z`) to nowy katalog `reports/runs/<run-id>/` (poza git). Nieznany albo powtórzony scenariusz, zły format i istniejący katalog: kod 2 bez poleceń w klastrze.
- S1–S4 to jedno `fault-runner fault <nazwa>` z `--seconds` i `--param` z tabeli, a S5 to `fault-runner fault crash` po 0, 60 i 120 s. Każde `fault-runner fault` ma do 5 prób co 2 s, bo po restarcie orders usługa dostaje endpoint z opóźnieniem. S6 uruchamia `fault-runner spike` przez `sh -c` z PID-em w `/tmp/chaos-s6.pid`, a S7 pętlę `sh` w intruderze z PID-em w `/tmp/chaos-s7.pid`; IP poda orders daje `kubectl get pods -n shop -l app.kubernetes.io/name=orders`.
- Okno zaczyna się tuż przed pierwszym poleceniem scenariusza i kończy po czasie z tabeli; S6 i S7 kończą się razem z poleceniem w podzie (1–3 s później). Czasy w UTC, co do sekundy.
- `labels.jsonl`: jedna linia JSON na zamknięte okno, dopisywana od razu; plik powstaje pusty na starcie przebiegu. `target` to usługa, której alerty liczą się jako wykrycie (T30):

```json
{"scenario": "S1", "name": "cpu", "target": "orders", "start": "2026-11-24T10:10:00+00:00", "end": "2026-11-24T10:14:00+00:00"}
```

- `run.json`: `{"commit": "<SHA HEAD>", "start": "<ISO 8601>", "end": "<ISO 8601>"}`; w trakcie przebiegu `end` ma wartość `null`.
- Adnotacje: po zamknięciu okna `POST /api/annotations` kontem z Secretu `grafana-admin`, z `time` i `timeEnd` okna (ms), `tags: ["scenario", "<ID>"]` i tekstem `<ID> <nazwa> → <cel>, przebieg <run-id>`. Bez `dashboardUID` adnotacja należy do całej organizacji, więc dashboardy z sekcji „Dashboardy” (T22) pokazują ją zapytaniem adnotacji po tagu, wpisem w `annotations.list` każdego z nich:

```json
{
  "name": "Scenariusze",
  "datasource": {"type": "grafana", "uid": "-- Grafana --"},
  "enable": true,
  "iconColor": "red",
  "target": {"type": "tags", "tags": ["scenario"], "matchAny": false, "limit": 100}
}
```

- Przed pierwszym scenariuszem orkiestrator czyta Secret `grafana-admin`, sprawdza `GET /api/org` i commit (`git rev-parse HEAD`); błąd: kod 1 bez katalogu przebiegu. Nieudana adnotacja w trakcie przebiegu to tylko ostrzeżenie na stderr.
- Ctrl+C: w S6 i S7 `kill` PID-u z pliku w podzie, zawsze `fault-runner stop`, zamknięcie bieżącego okna (linia w `labels.jsonl` i adnotacja), `end` w `run.json`, kod 130. Polecenie scenariusza, które zawiedzie po wszystkich próbach, kończy przebieg tym samym sprzątaniem i kodem 1.

## Struktura repozytorium

```
.
├── .github/               # workflows/ci.yml: kontrole PR (T06), bramka Trivy dla deploy/ i job sarif (T15); workflows/images.yml: obrazy i GHCR (T10), bramka Trivy i job sarif (T15); workflows/e2e.yml: e2e na kind po pushu na main (T28); dependabot.yml (T06)
├── .pre-commit-config.yaml # hook gitleaks przed commitem (T14)
├── .trivyignore           # wyjątki bramki Trivy: uzasadnienie i data przeglądu (T15)
├── mise.toml              # wersje narzędzi (T02)
├── Makefile               # doctor (T02); cluster, hubble-ui, hubble-relay (T03); up, down, namespaces, secrets, images, deploy, status, urls, prometheus, alertmanager (T04); lint, unit, gitleaks, manifests (T06); trivy-config (T15); observability (T16, T17); grafana-password (T14); test-security (T26); test (T27); report (T31)
├── pyproject.toml         # uv workspace, Python 3.13 (T02)
├── platform/              # kind, Cilium, versions.env (T03, T04)
├── deploy/
│   ├── base/              # namespace'y, aplikacje, RBAC, NetworkPolicy (T04, T11–T13)
│   ├── overlays/local/    # kind (T04)
│   ├── overlays/cloud/    # zarządzany Kubernetes (T29)
│   └── observability/     # values/ chartów Helm, reguły, dashboardy (T16–T19, T22); zasoby dołącza deploy/base
├── libs/
│   └── observability/     # wspólny kontrakt metryk i logów JSON dla usług (T05)
├── services/              # obrazy budowane z korzenia: docker build -f services/<nazwa>/Dockerfile .
│   ├── frontend/          # (T05)
│   └── orders/            # (T05, T08)
├── aiops/                 # pakiet aiops: cechy, model, detektor (aiops/Dockerfile, obraz anomaly-detector), ewaluacja (T20–T25, T30); notebooks/ (T09, T20); data/ poza git (T20)
├── chaos/                 # fault-runner i run.py (T08, T21)
├── tests/                 # security/, observability/, e2e/ (T11–T14, T16–T18, T22, T26, T27)
├── scripts/               # doctor.sh (T02), secrets.sh (T04, T14, T16), manifests.sh (T06), trivy.sh (T15), warmup.sh i diagnostics.sh (T28), report.py z testami w tests/ (T31) i skrypty pomocnicze
├── infra/                 # OpenTofu, rozszerzenie (T33)
├── reports/               # wyniki testów i przebiegów, poza git (T26–T31)
└── docs/                  # karta, architektura, bezpieczeństwo, detekcja, raport testów (T31), runbook, demo
```
