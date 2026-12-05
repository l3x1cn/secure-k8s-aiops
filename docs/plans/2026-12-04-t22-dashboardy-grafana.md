# T22 · Dashboardy Grafana: Platforma, Bezpieczeństwo, AIOps (issue #22)

## Context

Issue #22 (R3 Obserwowalność, Sprint 3; zależy od T16, T17, T19 — scalone — i T24 — otwarte): trzy dashboardy Grafany jako JSON w `deploy/observability/dashboards/`, ładowane przez sidecar Grafany z ConfigMap z etykietą `grafana_dashboard: "1"` (configMapGenerator). „Platforma”: pody Ready, CPU i pamięć względem limitów, restarty, metryki RED na usługę. „Bezpieczeństwo”: odrzucenia Hubble według powodu, źródła i celu, tempo `POLICY_DENIED`, odpowiedzi 403 serwera API (`apiserver_request_total{code="403"}`). „AIOps”: wynik anomalii względem progu na usługę, stan `aiops_anomaly`, aktywne alerty, logi detektora i zdarzenia Kubernetes z Loki, adnotacje scenariuszy. Kryteria akceptacji: (1) po świeżym `make up` trzy dashboardy są dostępne bez ręcznej konfiguracji; (2) zrzuty ekranu są w `docs/img/`.

Decyzje użytkownika (2026-12-04):
- T22 powstaje teraz, choć T24 (i T23) są otwarte, a legenda backlogu każe czekać na zależności. Panele `aiops_*` są zgodne z kontraktem detektora z `docs/architektura.md` i do wdrożenia T24 pokazują „No data”. Zrzut AIOps powstaje teraz (adnotacje, alerty regułowe, zdarzenia); odświeży go PR T24.
- T22 dostarcza test na klastrze `tests/observability/test_dashboards.py`: `/api/search` po tagu zwraca 3 dashboardy, każde zapytanie panelu wykonuje się bez błędu (`POST /api/ds/query`), a zapytania Platformy zwracają dane.
- Klaster kind `secure-k8s-aiops` jest jednorazowy: `make down && make up` wolno uruchomić w warunku wstępnym (gdy klaster nie wraca) i w weryfikacji kryterium 1, choć usuwa historię Prometheusa i stan Grafany.

Stan docelowy: `make deploy` (krok `make up`) tworzy w monitoring trzy ConfigMapy z dashboardami, które sidecar Grafany wczytuje bez restartu; nowy test dowodzi kryterium 1; nowa sekcja „Dashboardy” w `docs/architektura.md` i podsekcja w README opisują dashboardy; trzy zrzuty w `docs/img/` dowodzą kryterium 2.

### Ustalone fakty (sprawdzone 2026-12-04)

- **Repozytorium:** `main` = `origin/main` = `4e946a7` (T21), drzewo czyste. T16, T17, T19, T21 scalone; T23 i T24 otwarte, bez gałęzi i PR. Kodu detektora nie ma (`aiops/src/aiops/`: `export.py`, `features.py`, `prometheus.py`). Numery linii w planie pochodzą z `4e946a7`.
- **Klaster lokalny nie działa:** demon Dockera jest zatrzymany (`/var/run/docker.sock` nie istnieje), kontekst `kind-secure-k8s-aiops` jest w kubeconfig. Fakty o Grafanie pochodzą z chartu w cache Helma, kodu Grafany v13.3.0 i planów T17/T21.
- **kube-prometheus-stack 92.17.1** (`platform/versions.env:13`; chart w `~/.cache/helm/content/0b/0b5cdaf8…9c.chart`): podchart grafana 14.3.1 = **Grafana 13.3.0**. Wartości chartu: `grafana.sidecar.dashboards.enabled: true`, `label: grafana_dashboard`, `labelValue: "1"`, `searchNamespace: ALL`, `provider.allowUiUpdates: false`, folder dostawcy `''` (folder główny), `defaultDashboardsEnabled: true` (chart dokłada swoje dashboardy). Źródła danych: `Prometheus` uid `prometheus`, `Alertmanager` uid `alertmanager`, `Loki` uid `loki` (`deploy/observability/values/kube-prometheus-stack.yaml:79-84`). Dashboardy chartu mają `"schemaVersion":39`. Pod Grafany ma etykietę `app.kubernetes.io/name=grafana`, kontener sidecara `grafana-sc-dashboard`, Deployment `kube-prometheus-stack-grafana`.
- **Grafana 13.3.0 `POST /api/ds/query`** (`pkg/api/ds_query.go`, `toJsonStreamingResponse`): kod 400, gdy którekolwiek zapytanie ma błąd; treść to `QueryDataResponse` z `results.<refId>.error`.
- **Apiserver (Kubernetes v1.36.4):** ServiceMonitor chartu (`kubeApiServer.enabled: true`) odrzuca tylko kubełki `*_duration_seconds_bucket`. `apiserver_request_total` (etykiety m.in. `code`, `verb`, `resource`) rośnie w instrumentacji trasy zasobu (`endpoints/metrics/metrics.go`, `InstrumentRouteFunc`, `MonitorRequest`), więc liczy 403 z obsługi żądania (np. odrzucenie przez Pod Security Admission: `tests/security/test_pod_security.py:118-130`). Odmowę RBAC daje wcześniej filtr `WithAuthorization` (`endpoints/filters/authorization.go:57-97`), który zapisuje tylko `authorization_attempts_total{result}` (`endpoints/filters/metrics.go`: `allowed`, `denied`, `no-opinion`, `error`; bez przedrostka `apiserver_`); unia autoryzatorów bez zgody zwraca `no-opinion`. Grupa `team:developers` nie czyta secrets.
- **Hubble:** `hubble_drop_total` z etykietą `reason` i kontekstem `source_namespace`, `source_workload`, `destination_namespace`, `destination_workload` (`platform/cilium/values.yaml:28`).
- **Reguły** `service:*` (`deploy/observability/recording-rules.yaml`) i progi alertów (`deploy/observability/alert-rules.yaml`): HighCPU 0.8, HighMemory 0.85, HighErrorRate 0.05, HighLatency 0.3 s, PodRestarts > 0, PolicyDeniedConnections > 0. Etykieta `service` metryk aplikacji pochodzi z ServiceMonitora (`recording-rules.yaml:4`).
- **Kontrakt detektora (T24)** w `docs/architektura.md:280-301`: `aiops_anomaly_score{service}`, `aiops_anomaly_threshold{service}`, `aiops_anomaly{service}`, `aiops_model_ready{service}`, `aiops_scoring_errors_total`; alerty `AnomalyDetected` (`detector=ml`) i `IncidentConfirmed` (`detector=hybrid`); alerty regułowe mają `detector=rules`.
- **Adnotacje scenariuszy (T21):** wpis „Scenariusze” dla `annotations.list` w `docs/architektura.md:370-378`; kryterium T21 (zamknięte) mówi o adnotacjach „na dashboardach”. Orkiestrator: `chaos/run.py --scenarios … --gap … --run-id …` (kontekst ze zmiennej `KUBE_CONTEXT`, domyślnie `kind-secure-k8s-aiops`; Grafana `http://127.0.0.1:3000`), okna w `reports/runs/<run-id>/labels.jsonl`, start w `run.json`.
- **Wdrożenie:** `deploy/base/kustomization.yaml:13` dołącza `../observability`, więc ConfigMapy z `deploy/observability/kustomization.yaml` stosuje `make deploy` (`Makefile:140-145`, po `make observability`). Wzorzec configMapGenerator: `deploy/base/locust/kustomization.yaml:7-14`. Locust: Deployment `loadgen/locust`.
- **Próba na kopii `deploy/` poza repozytorium** (pliki i kustomization z Tasku 2): `kustomize build deploy/overlays/local` daje w monitoring ConfigMapy `dashboard-aiops`, `dashboard-bezpieczenstwo`, `dashboard-platforma` z etykietami `grafana_dashboard: "1"` i `app.kubernetes.io/part-of: secure-k8s-aiops`, bez sufiksu, a ConfigMapa Locusta zostaje `loadgen/locustfile-k92k7h7mgc` jak dziś; kubeconform (schematy jak w `scripts/manifests.sh`): 51 zasobów poprawnych; `trivy config deploy/` nie traktuje plików JSON dashboardów jako konfiguracji, brak HIGH i CRITICAL. Wszystkie 27 wyrażeń PromQL z dashboardów przechodzi `promtool check rules` (z `$__range` → `1h`). Szkic testu z Tasku 1 przechodzi `ruff format --check` i `ruff check` z konfiguracją repo, a `has_data` daje oczekiwane wyniki na ramkach syntetycznych (obie usługi, same NaN, pusta ramka).
- **Narzędzia do zrzutów:** `/usr/bin/chromium` i cache Playwright `~/.cache/ms-playwright/chromium-1208` na tej maszynie; wzór zrzutu w `docs/img/`: `docs/plans/2026-11-09-t12-networkpolicy.md:942-952`.
- **Konwencje:** gałąź `txx-krotki-opis`, PR z `Closes #N`; testy na klastrze w `tests/observability/` z helperami jak `tests/observability/test_logs.py:43-53,129-172`; test mutacyjny z pułapką przywracającą stan: `tests/security/mutation_check.sh`.

## Warunek wstępny (główny agent, przed startem delivery)

Użytkownik uruchamia demona Dockera (`sudo systemctl start docker`; 2026-12-04 nie działał). Potem w korzeniu repozytorium:

```bash
git status --short   # pusto
git switch main && git pull --ff-only && git switch -c t22-dashboardy-grafana
mise exec -- kubectl --context kind-secure-k8s-aiops get --raw /readyz   # ok
```

- `readyz` inne niż `ok`: `mise exec -- kind get clusters`. Bez klastra `secure-k8s-aiops` → `make up`; z klastrem, który nie odpowiada → `make down && make up` (zgoda użytkownika z 2026-12-04). Oba warianty trwają ok. 5 min i potrzebują sieci (ghcr.io, docker.io, quay.io).
- `make manifests` pobiera schematy z raw.githubusercontent.com, a skrypt zrzutów pakiet `playwright` z PyPI.
- Delivery zapisuje plan w `docs/plans/2026-12-04-t22-dashboardy-grafana.md` (commit `docs: add delivery plan t22-dashboardy-grafana`).
- Jeśli `main` ma nowsze commity w plikach z planu, przeczytaj je ponownie; edycje opisują treść, numery linii są wskazówkami.

## Approach

Kolejność 1 → 2 → 3. Task 1 (Python) dodaje test, który na klastrze bez dashboardów kończy się porażką. Task 2 (konfiguracja) dodaje dashboardy; po `make deploy` ten sam test przechodzi. Task 3 (dokumentacja) opisuje kontrakt i dodaje zrzuty z klastra z Taskiem 2.

Decyzje wspólne:
- **Nazwy (kontrakt Tasków 1–3):** uid `platforma`, `bezpieczenstwo`, `aiops`; tytuły `Platforma`, `Bezpieczeństwo`, `AIOps`; tag `secure-k8s-aiops` (jedyny tag dashboardów); pliki `deploy/observability/dashboards/<uid>.json`; ConfigMapy `dashboard-<uid>` w monitoring z etykietami `grafana_dashboard: "1"` i `app.kubernetes.io/part-of: secure-k8s-aiops`; zrzuty `docs/img/grafana-<uid>.png`.
- **Ładowanie:** sidecar z domyślnych wartości chartu, bez zmian w `deploy/observability/values/`. ConfigMapy bez sufiksu z hasza (`generatorOptions.disableNameSuffixHash: true`): sufiks zmieniałby nazwę przy każdej zmianie JSON-a, a `kubectl apply` bez `--prune` zostawiłby starą ConfigMapę i dwa pliki z tym samym uid. Dashboardy lądują w folderze głównym Grafany (bez adnotacji folderu).
- **JSON:** klasyczny model dashboardu, `schemaVersion: 39` jak dashboardy chartu (Grafana 13.3.0 migruje go przy wczytaniu), źródła danych podane uid-em (`prometheus`, `loki`), bez zmiennych szablonu. Strefa `utc`, ostatnia godzina, odświeżanie `30s`, wspólny kursor (`graphTooltip: 1`), łącze typu `dashboards` po tagu z zachowaniem zakresu czasu. Każdy dashboard ma w `annotations.list` wpis wbudowany i wpis „Scenariusze” dokładnie z kontraktu T21.
- **Zapytania:** panele usług (CPU, pamięć, restarty, RED) czytają reguły `service:*` dla frontend i orders z przerywanymi liniami progów alertów. „Pody Ready” sumuje `kube_pod_status_ready{condition="true"}`, a „Pody nie Ready” liczy pody z `kube_pod_info` bez Ready = true i bez fazy `Succeeded`, bo `kube_pod_status_ready` nie ma serii dla poda bez warunku Ready (np. Pending); oba dla shop, loadgen, aiops, intruder, monitoring i kube-system. Sumy w zakresie czasu przez `increase(…[$__range])`, tempo przez `rate(…[1m])` jak w regułach nagrywających. 403: `apiserver_request_total{code="403"}` z zakresu issue plus `authorization_attempts_total{result=~"denied|no-opinion"}` dla odmów RBAC, których `apiserver_request_total` nie liczy. AIOps: metryki `aiops_*` z kontraktu, alerty `ALERTS{alertstate="firing", detector!=""}` (tylko alerty projektu: rules, ml, hybrid) z jawnym 0 po rozwiązaniu na osi czasu, logi `{namespace="aiops"}`, zdarzenia Warning z `loki.source.kubernetes_events`.
- **Test:** marker `observability`; kontekst `KUBE_CONTEXT` (domyślnie `kind-secure-k8s-aiops`, jak `Makefile`) i Grafana `http://localhost:3000` (NodePort 30300 tego klastra) kontem z Secretu `grafana-admin`. Zapytania paneli pochodzą z `GET /api/dashboards/uid/<uid>` (dashboard wczytany przez Grafanę, nie plik z repo) i idą przez `POST /api/ds/query` dla ostatniej godziny; test podstawia w nich `$__range` → `1h` (zakres zapytania), pliki dashboardów zostają z `$__range`.
- Bez zmian: `Makefile`, `deploy/observability/values/`, CI, `pyproject.toml`, NetworkPolicy i RBAC (monitoring nie ma polityk, ConfigMapy w monitoring czyta sidecar z ClusterRole chartu).

### Task 1: Test dashboardów Grafany na klastrze
**Commit:** test(observability): dashboardy Grafany i zapytania ich paneli (T22)

**Files:**
- Test: `tests/observability/test_dashboards.py`

1. Utwórz `tests/observability/test_dashboards.py` z treścią:

```python
# Dashboardy Grafany (T22) na działającym klastrze: sidecar Grafany wczytuje ConfigMapy
# z etykietą grafana_dashboard="1" (JSON z deploy/observability/dashboards/), a Grafana
# wykonuje zapytania paneli w źródłach Prometheus i Loki (docs/architektura.md, sekcja
# „Dashboardy”). Grafanę test pyta pod http://localhost:3000 (NodePort 30300) kontem
# z Secretu grafana-admin. Zapytania paneli bierze z dashboardu wczytanego przez Grafanę
# i wykonuje przez POST /api/ds/query, więc błąd PromQL albo LogQL i złe uid źródła
# danych to porażka testu. Dane paneli Platformy daje ruch Locusta (T18), który działa
# od make deploy.
# Uruchomienie: uv run --locked pytest tests/observability/test_dashboards.py
# (kubectl z mise.toml w PATH). Kontekst: zmienna KUBE_CONTEXT, domyślnie
# kind-secure-k8s-aiops, jak w Makefile.
import base64
import json
import math
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

import pytest

pytestmark = pytest.mark.observability

KUBE_CONTEXT = os.environ.get("KUBE_CONTEXT", "kind-secure-k8s-aiops")
GRAFANA_URL = "http://localhost:3000"
# Tag, uid i tytuły z kontraktu (docs/architektura.md), nie z plików JSON.
TAG = "secure-k8s-aiops"
DASHBOARDS = {
    "platforma": "Platforma",
    "bezpieczenstwo": "Bezpieczeństwo",
    "aiops": "AIOps",
}
SERVICES = {"frontend", "orders"}
# UI Grafany podstawia $__range zakresem dashboardu; test pyta o ostatnią godzinę
# i podstawia ten sam zakres, więc wynik nie zależy od obsługi makr przez API.
QUERY_RANGE = "1h"
# Sidecar wczytuje ConfigMapę w kilka sekund, ale po make up Grafana może jeszcze startować.
SEARCH_WAIT_SECONDS = 60
# Reguły http_* mają serie od pierwszego żądania: scrape 15 s, okno 1 min, krok reguł 30 s.
DATA_WAIT_SECONDS = 180


def kubectl(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["kubectl", "--context", KUBE_CONTEXT, *args],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if check and result.returncode != 0:
        command = " ".join(args)
        pytest.fail(f"kubectl {command}: kod {result.returncode}, {result.stderr}")
    return result


@pytest.fixture(scope="module", autouse=True)
def cluster() -> None:
    if shutil.which("kubectl") is None:
        pytest.fail("Brak kubectl w PATH: aktywuj mise albo użyj `mise exec --`.")
    result = kubectl("get", "--raw", "/readyz", check=False)
    if result.returncode != 0:
        pytest.fail(f"Klaster {KUBE_CONTEXT} niedostępny (make up): {result.stderr}")
    kubectl(
        "wait",
        "-n",
        "monitoring",
        "--for=condition=Ready",
        "pod",
        "-l",
        "app.kubernetes.io/name=grafana",
        "--timeout=60s",
    )
    # Źródło ruchu dla paneli RED Platformy.
    kubectl(
        "wait",
        "-n",
        "loadgen",
        "--for=condition=Available",
        "deployment/locust",
        "--timeout=30s",
    )


@pytest.fixture(scope="module")
def auth() -> str:
    """Nagłówek Authorization (Basic) dla konta z Secretu grafana-admin."""
    data = json.loads(
        kubectl(
            "get", "secret", "grafana-admin", "-n", "monitoring", "-o", "json"
        ).stdout
    )["data"]
    user, password = (
        base64.b64decode(data[key]).decode() for key in ("admin-user", "admin-password")
    )
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()


def grafana(auth: str, path: str, body: dict | None = None) -> tuple[int, Any]:
    """Kod HTTP i odpowiedź JSON API Grafany; z body wysyła POST."""
    request = urllib.request.Request(
        f"{GRAFANA_URL}{path}",
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": auth, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        # /api/ds/query zwraca błąd zapytania w treści odpowiedzi z kodem 400.
        return error.code, json.load(error)


def search(auth: str) -> dict[str, str]:
    """uid → tytuł dashboardów z tagiem projektu."""
    query = urllib.parse.urlencode({"tag": TAG, "type": "dash-db"})
    status, body = grafana(auth, f"/api/search?{query}")
    assert status == 200, body
    return {item["uid"]: item["title"] for item in body}


def panel_targets(auth: str, uid: str) -> list[tuple[str, dict]]:
    """Pary (tytuł panelu, zapytanie ze źródłem danych panelu) z całego dashboardu."""
    status, body = grafana(auth, f"/api/dashboards/uid/{uid}")
    assert status == 200, body
    panels = body["dashboard"]["panels"]
    empty = [panel["title"] for panel in panels if not panel.get("targets")]
    assert panels and not empty, f"{uid}: brak paneli albo panele bez zapytań {empty}"
    return [
        (panel["title"], {"datasource": panel["datasource"], **target})
        for panel in panels
        for target in panel["targets"]
    ]


def run_query(auth: str, target: dict) -> tuple[int, dict]:
    """Kod HTTP i wynik zapytania panelu z POST /api/ds/query dla QUERY_RANGE."""
    query = {
        **target,
        "expr": target["expr"].replace("$__range", QUERY_RANGE),
        "intervalMs": 15000,
        "maxDataPoints": 240,
    }
    body = {"queries": [query], "from": f"now-{QUERY_RANGE}", "to": "now"}
    status, response = grafana(auth, "/api/ds/query", body)
    result = response.get("results", {}).get(target["refId"])
    if result is None:
        return status, {"error": f"brak wyniku {target['refId']}: {response}"}
    return status, result


def finite_series(result: dict) -> set[str]:
    """Etykiety service (albo "") serii z co najmniej jedną skończoną wartością."""
    found = set()
    for frame in result.get("frames", []):
        fields = frame.get("schema", {}).get("fields", [])
        columns = frame.get("data", {}).get("values", [])
        for field, column in zip(fields, columns):
            if field.get("type") == "number" and any(
                isinstance(value, (int, float)) and math.isfinite(value)
                for value in column
            ):
                found.add((field.get("labels") or {}).get("service", ""))
    return found


def has_data(target: dict, result: dict) -> bool:
    """Zapytanie z legendą {{service}} wymaga obu usług, pozostałe choć jednej serii."""
    found = finite_series(result)
    if target.get("legendFormat") == "{{service}}":
        return SERVICES <= found
    return bool(found)


def test_three_dashboards_are_provisioned(auth: str):
    deadline = time.monotonic() + SEARCH_WAIT_SECONDS
    found = search(auth)
    while found.keys() != DASHBOARDS.keys() and time.monotonic() < deadline:
        time.sleep(5)
        found = search(auth)
    assert found == DASHBOARDS


@pytest.mark.parametrize("uid", DASHBOARDS)
def test_every_panel_query_runs_without_error(auth: str, uid: str):
    errors = []
    for title, target in panel_targets(auth, uid):
        status, result = run_query(auth, target)
        if status != 200 or "error" in result:
            errors.append(f"{title} ({target['refId']}): {status} {result}")
    assert not errors, "\n".join(errors)


def test_platform_panels_have_data(auth: str):
    pending = panel_targets(auth, "platforma")
    deadline = time.monotonic() + DATA_WAIT_SECONDS
    while True:
        pending = [
            (title, target)
            for title, target in pending
            if not has_data(target, run_query(auth, target)[1])
        ]
        if not pending or time.monotonic() >= deadline:
            break
        time.sleep(10)
    assert not pending, [f"{title} ({target['refId']})" for title, target in pending]
```

2. Zachowanie (dla recenzji):
   - `test_three_dashboards_are_provisioned`: do 60 s czeka, aż `/api/search?tag=secure-k8s-aiops&type=dash-db` zwróci dokładnie uid z `DASHBOARDS`, potem porównuje uid i tytuły;
   - `panel_targets` wymaga, żeby dashboard miał panele i żeby każdy panel miał zapytania; `run_query` traktuje brak `results.<refId>` w odpowiedzi jak błąd;
   - `test_every_panel_query_runs_without_error[<uid>]`: każde zapytanie każdego panelu (ze źródłem danych panelu) idzie do `/api/ds/query`; porażka listuje panele z kodem innym niż 200 albo z polem `error`. Pusty wynik nie jest błędem (np. `aiops_*` przed T24);
   - `test_platform_panels_have_data`: do 180 s ponawia zapytania Platformy bez skończonej wartości w żadnym polu liczbowym; zapytanie z legendą `{{service}}` potrzebuje skończonych wartości dla frontend i orders. Porażka listuje tytuły paneli bez danych.
3. `make lint` przechodzi.
4. Na klastrze z warunku wstępnego (bez dashboardów T22): `KUBE_CONTEXT=kind-secure-k8s-aiops mise exec -- uv run --locked pytest tests/observability/test_dashboards.py` → `5 failed`: `test_three_dashboards_are_provisioned` po ok. 60 s z `assert {} == {'platforma': …}`, a pozostałe cztery na `assert status == 200` z `GET /api/dashboards/uid/<uid>` (404, „Dashboard not found”). Inna przyczyna (401, brak Grafany, timeout) to błąd testu albo klastra do naprawy przed Taskiem 2.

### Task 2: Dashboardy JSON i ConfigMapy dla sidecara Grafany
**Commit:** feat(observability): dashboardy Grafany Platforma, Bezpieczeństwo i AIOps (T22)

**Files:**
- Create: `deploy/observability/dashboards/platforma.json`
- Create: `deploy/observability/dashboards/bezpieczenstwo.json`
- Create: `deploy/observability/dashboards/aiops.json`
- Modify: `deploy/observability/kustomization.yaml`

1. Utwórz trzy pliki z treścią poniżej, bez zmian (UTF-8 z polskimi znakami, wcięcie 2 spacje, znak nowej linii na końcu). Układ: Platforma — dwa staty (wysokość 4), dwa wiersze po trzy wykresy (8); Bezpieczeństwo — cztery staty (4), dwa wykresy (8), tabela i wykres (9); AIOps — dwa wykresy wyniku (7), oś stanu i dwa staty (5), tabela i oś alertów (6), dwa panele logów (7). Siatka ma szerokość 24 bez nakładania się paneli, id paneli to 1…n.

`deploy/observability/dashboards/platforma.json`:

```json
{
  "uid": "platforma",
  "title": "Platforma",
  "description": "Stan platformy (T22): gotowość podów, zasoby i restarty usług, RED frontend i orders. Przerywane linie to progi alertów regułowych.",
  "tags": ["secure-k8s-aiops"],
  "timezone": "utc",
  "time": {"from": "now-1h", "to": "now"},
  "refresh": "30s",
  "graphTooltip": 1,
  "schemaVersion": 39,
  "annotations": {
    "list": [
      {
        "builtIn": 1,
        "datasource": {"type": "grafana", "uid": "-- Grafana --"},
        "enable": true,
        "hide": true,
        "iconColor": "rgba(0, 211, 255, 1)",
        "name": "Annotations & Alerts",
        "type": "dashboard"
      },
      {
        "name": "Scenariusze",
        "datasource": {"type": "grafana", "uid": "-- Grafana --"},
        "enable": true,
        "iconColor": "red",
        "target": {"type": "tags", "tags": ["scenario"], "matchAny": false, "limit": 100}
      }
    ]
  },
  "links": [{"title": "Dashboardy projektu", "type": "dashboards", "tags": ["secure-k8s-aiops"], "keepTime": true}],
  "panels": [
    {
      "id": 1,
      "type": "stat",
      "title": "Pody Ready",
      "description": "Pody z warunkiem Ready według namespace'u (kube-state-metrics).",
      "gridPos": {"x": 0, "y": 0, "w": 16, "h": 4},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "sum by (namespace) (kube_pod_status_ready{namespace=~\"shop|loadgen|aiops|intruder|monitoring|kube-system\", condition=\"true\"})",
          "legendFormat": "{{namespace}}",
          "instant": true,
          "range": false
        }
      ],
      "fieldConfig": {"defaults": {"unit": "none", "decimals": 0}, "overrides": []},
      "options": {"colorMode": "none", "graphMode": "none"}
    },
    {
      "id": 2,
      "type": "stat",
      "title": "Pody nie Ready",
      "description": "Pody z kube_pod_info bez warunku Ready = true (także Pending bez tego warunku), bez zakończonych (Succeeded), w tych samych namespace'ach.",
      "gridPos": {"x": 16, "y": 0, "w": 8, "h": 4},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "count((kube_pod_info{namespace=~\"shop|loadgen|aiops|intruder|monitoring|kube-system\"} unless on (namespace, pod) (kube_pod_status_ready{namespace=~\"shop|loadgen|aiops|intruder|monitoring|kube-system\", condition=\"true\"} == 1)) unless on (namespace, pod) (kube_pod_status_phase{namespace=~\"shop|loadgen|aiops|intruder|monitoring|kube-system\", phase=\"Succeeded\"} == 1)) or vector(0)",
          "instant": true,
          "range": false
        }
      ],
      "fieldConfig": {
        "defaults": {
          "unit": "none",
          "decimals": 0,
          "color": {"mode": "thresholds"},
          "thresholds": {
            "mode": "absolute",
            "steps": [{"color": "green", "value": null}, {"color": "red", "value": 1}]
          }
        },
        "overrides": []
      },
      "options": {"colorMode": "background", "graphMode": "none"}
    },
    {
      "id": 3,
      "type": "timeseries",
      "title": "CPU / limit",
      "description": "service:cpu_usage_ratio_of_limit; próg HighCPU: 80% limitu przez 2 min.",
      "gridPos": {"x": 0, "y": 4, "w": 8, "h": 8},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "service:cpu_usage_ratio_of_limit{namespace=\"shop\"}",
          "legendFormat": "{{service}}",
          "range": true
        }
      ],
      "fieldConfig": {
        "defaults": {
          "unit": "percentunit",
          "min": 0,
          "custom": {"thresholdsStyle": {"mode": "dashed"}},
          "thresholds": {
            "mode": "absolute",
            "steps": [{"color": "green", "value": null}, {"color": "red", "value": 0.8}]
          }
        },
        "overrides": []
      }
    },
    {
      "id": 4,
      "type": "timeseries",
      "title": "Pamięć / limit",
      "description": "service:memory_working_set_ratio_of_limit; próg HighMemory: 85% limitu przez 2 min.",
      "gridPos": {"x": 8, "y": 4, "w": 8, "h": 8},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "service:memory_working_set_ratio_of_limit{namespace=\"shop\"}",
          "legendFormat": "{{service}}",
          "range": true
        }
      ],
      "fieldConfig": {
        "defaults": {
          "unit": "percentunit",
          "min": 0,
          "custom": {"thresholdsStyle": {"mode": "dashed"}},
          "thresholds": {
            "mode": "absolute",
            "steps": [{"color": "green", "value": null}, {"color": "red", "value": 0.85}]
          }
        },
        "overrides": []
      }
    },
    {
      "id": 5,
      "type": "timeseries",
      "title": "Restarty kontenerów (5 min)",
      "description": "service:restarts:increase5m; przyrost powyżej 0 to alert PodRestarts.",
      "gridPos": {"x": 16, "y": 4, "w": 8, "h": 8},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "service:restarts:increase5m{namespace=\"shop\"}",
          "legendFormat": "{{service}}",
          "range": true
        }
      ],
      "fieldConfig": {"defaults": {"unit": "short", "min": 0, "decimals": 0}, "overrides": []}
    },
    {
      "id": 6,
      "type": "timeseries",
      "title": "Żądania/s",
      "description": "service:http_requests:rate1m (Rate).",
      "gridPos": {"x": 0, "y": 12, "w": 8, "h": 8},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "service:http_requests:rate1m{namespace=\"shop\"}",
          "legendFormat": "{{service}}",
          "range": true
        }
      ],
      "fieldConfig": {"defaults": {"unit": "reqps", "min": 0}, "overrides": []}
    },
    {
      "id": 7,
      "type": "timeseries",
      "title": "Udział odpowiedzi 5xx",
      "description": "service:http_errors_ratio:rate1m (Errors); próg HighErrorRate: 5% przez 2 min. Bez ruchu brak wartości (NaN).",
      "gridPos": {"x": 8, "y": 12, "w": 8, "h": 8},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "service:http_errors_ratio:rate1m{namespace=\"shop\"}",
          "legendFormat": "{{service}}",
          "range": true
        }
      ],
      "fieldConfig": {
        "defaults": {
          "unit": "percentunit",
          "min": 0,
          "custom": {"thresholdsStyle": {"mode": "dashed"}},
          "thresholds": {
            "mode": "absolute",
            "steps": [{"color": "green", "value": null}, {"color": "red", "value": 0.05}]
          }
        },
        "overrides": []
      }
    },
    {
      "id": 8,
      "type": "timeseries",
      "title": "p95 czasu odpowiedzi",
      "description": "service:http_latency_p95_seconds:1m (Duration); próg HighLatency: 300 ms przez 2 min. Bez ruchu brak wartości (NaN).",
      "gridPos": {"x": 16, "y": 12, "w": 8, "h": 8},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "service:http_latency_p95_seconds:1m{namespace=\"shop\"}",
          "legendFormat": "{{service}}",
          "range": true
        }
      ],
      "fieldConfig": {
        "defaults": {
          "unit": "s",
          "min": 0,
          "custom": {"thresholdsStyle": {"mode": "dashed"}},
          "thresholds": {
            "mode": "absolute",
            "steps": [{"color": "green", "value": null}, {"color": "red", "value": 0.3}]
          }
        },
        "overrides": []
      }
    }
  ]
}
```

`deploy/observability/dashboards/bezpieczenstwo.json`:

```json
{
  "uid": "bezpieczenstwo",
  "title": "Bezpieczeństwo",
  "description": "Bezpieczeństwo (T22): odrzucenia Cilium/Hubble (hubble_drop_total) i odpowiedzi 403 serwera API: odmowy RBAC (authorization_attempts_total) i odrzucenia przy obsłudze żądania (apiserver_request_total). Sumy w zakresie pomijają pierwsze zdarzenie nowej serii.",
  "tags": ["secure-k8s-aiops"],
  "timezone": "utc",
  "time": {"from": "now-1h", "to": "now"},
  "refresh": "30s",
  "graphTooltip": 1,
  "schemaVersion": 39,
  "annotations": {
    "list": [
      {
        "builtIn": 1,
        "datasource": {"type": "grafana", "uid": "-- Grafana --"},
        "enable": true,
        "hide": true,
        "iconColor": "rgba(0, 211, 255, 1)",
        "name": "Annotations & Alerts",
        "type": "dashboard"
      },
      {
        "name": "Scenariusze",
        "datasource": {"type": "grafana", "uid": "-- Grafana --"},
        "enable": true,
        "iconColor": "red",
        "target": {"type": "tags", "tags": ["scenario"], "matchAny": false, "limit": 100}
      }
    ]
  },
  "links": [{"title": "Dashboardy projektu", "type": "dashboards", "tags": ["secure-k8s-aiops"], "keepTime": true}],
  "panels": [
    {
      "id": 1,
      "type": "stat",
      "title": "Odrzucenia POLICY_DENIED",
      "description": "Suma odrzuceń z powodem POLICY_DENIED w wybranym zakresie czasu.",
      "gridPos": {"x": 0, "y": 0, "w": 6, "h": 4},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "round(sum(increase(hubble_drop_total{reason=\"POLICY_DENIED\"}[$__range]))) or vector(0)",
          "instant": true,
          "range": false
        }
      ],
      "fieldConfig": {
        "defaults": {
          "unit": "none",
          "decimals": 0,
          "color": {"mode": "thresholds"},
          "thresholds": {
            "mode": "absolute",
            "steps": [{"color": "green", "value": null}, {"color": "red", "value": 1}]
          }
        },
        "overrides": []
      },
      "options": {"colorMode": "background", "graphMode": "none"}
    },
    {
      "id": 2,
      "type": "stat",
      "title": "Odrzucenia Hubble (wszystkie powody)",
      "description": "Suma odrzuceń z dowolnym powodem w wybranym zakresie czasu.",
      "gridPos": {"x": 6, "y": 0, "w": 6, "h": 4},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "round(sum(increase(hubble_drop_total[$__range]))) or vector(0)",
          "instant": true,
          "range": false
        }
      ],
      "fieldConfig": {"defaults": {"unit": "none", "decimals": 0}, "overrides": []},
      "options": {"colorMode": "none", "graphMode": "none"}
    },
    {
      "id": 3,
      "type": "stat",
      "title": "Odmowy RBAC (403)",
      "description": "Żądania odrzucone przez autoryzację serwera API w wybranym zakresie czasu (authorization_attempts_total z wynikiem denied albo no-opinion); apiserver_request_total ich nie liczy.",
      "gridPos": {"x": 12, "y": 0, "w": 6, "h": 4},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "round(sum(increase(authorization_attempts_total{result=~\"denied|no-opinion\"}[$__range]))) or vector(0)",
          "instant": true,
          "range": false
        }
      ],
      "fieldConfig": {
        "defaults": {
          "unit": "none",
          "decimals": 0,
          "color": {"mode": "thresholds"},
          "thresholds": {
            "mode": "absolute",
            "steps": [{"color": "green", "value": null}, {"color": "orange", "value": 1}]
          }
        },
        "overrides": []
      },
      "options": {"colorMode": "background", "graphMode": "none"}
    },
    {
      "id": 4,
      "type": "stat",
      "title": "Odrzucenia przy obsłudze żądania (403)",
      "description": "Odpowiedzi 403 z obsługi żądania w wybranym zakresie czasu (apiserver_request_total), np. pod odrzucony przez Pod Security Admission.",
      "gridPos": {"x": 18, "y": 0, "w": 6, "h": 4},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "round(sum(increase(apiserver_request_total{code=\"403\"}[$__range]))) or vector(0)",
          "instant": true,
          "range": false
        }
      ],
      "fieldConfig": {
        "defaults": {
          "unit": "none",
          "decimals": 0,
          "color": {"mode": "thresholds"},
          "thresholds": {
            "mode": "absolute",
            "steps": [{"color": "green", "value": null}, {"color": "orange", "value": 1}]
          }
        },
        "overrides": []
      },
      "options": {"colorMode": "background", "graphMode": "none"}
    },
    {
      "id": 5,
      "type": "timeseries",
      "title": "Odrzucenia według powodu",
      "description": "rate(hubble_drop_total[1m]) według etykiety reason.",
      "gridPos": {"x": 0, "y": 4, "w": 12, "h": 8},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "sum by (reason) (rate(hubble_drop_total[1m]))",
          "legendFormat": "{{reason}}",
          "range": true
        }
      ],
      "fieldConfig": {"defaults": {"unit": "pps", "min": 0}, "overrides": []}
    },
    {
      "id": 6,
      "type": "timeseries",
      "title": "Tempo POLICY_DENIED",
      "description": "Cały klaster i reguła service:policy_drops:rate1m (wejście alertu PolicyDeniedConnections: powyżej 0 przez 1 min).",
      "gridPos": {"x": 12, "y": 4, "w": 12, "h": 8},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "sum(rate(hubble_drop_total{reason=\"POLICY_DENIED\"}[1m]))",
          "legendFormat": "cały klaster",
          "range": true
        },
        {
          "refId": "B",
          "expr": "service:policy_drops:rate1m{namespace=\"shop\"}",
          "legendFormat": "{{service}} (PolicyDeniedConnections)",
          "range": true
        }
      ],
      "fieldConfig": {"defaults": {"unit": "pps", "min": 0}, "overrides": []}
    },
    {
      "id": 7,
      "type": "table",
      "title": "Odrzucenia według źródła i celu",
      "description": "Odrzucenia w wybranym zakresie czasu według powodu, źródła i celu (etykiety kontekstu Hubble).",
      "gridPos": {"x": 0, "y": 12, "w": 14, "h": 9},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "round(sum by (reason, source_namespace, source_workload, destination_namespace, destination_workload) (increase(hubble_drop_total[$__range]))) > 0",
          "instant": true,
          "range": false,
          "format": "table"
        }
      ],
      "transformations": [
        {
          "id": "organize",
          "options": {
            "excludeByName": {"Time": true},
            "indexByName": {
              "reason": 0,
              "source_namespace": 1,
              "source_workload": 2,
              "destination_namespace": 3,
              "destination_workload": 4,
              "Value": 5
            },
            "renameByName": {
              "reason": "Powód",
              "source_namespace": "Źródło: namespace",
              "source_workload": "Źródło: workload",
              "destination_namespace": "Cel: namespace",
              "destination_workload": "Cel: workload",
              "Value": "Odrzucenia"
            }
          }
        }
      ],
      "fieldConfig": {"defaults": {"decimals": 0}, "overrides": []},
      "options": {"sortBy": [{"displayName": "Odrzucenia", "desc": true}]}
    },
    {
      "id": 8,
      "type": "timeseries",
      "title": "Odpowiedzi 403 serwera API",
      "description": "403 z obsługi żądania według verb i resource (apiserver_request_total) oraz odmowy RBAC (authorization_attempts_total, bez etykiet zasobu).",
      "gridPos": {"x": 14, "y": 12, "w": 10, "h": 9},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "sum by (verb, resource) (rate(apiserver_request_total{code=\"403\"}[1m]))",
          "legendFormat": "{{verb}} {{resource}}",
          "range": true
        },
        {
          "refId": "B",
          "expr": "sum(rate(authorization_attempts_total{result=~\"denied|no-opinion\"}[1m]))",
          "legendFormat": "odmowy RBAC",
          "range": true
        }
      ],
      "fieldConfig": {"defaults": {"unit": "reqps", "min": 0}, "overrides": []}
    }
  ]
}
```

`deploy/observability/dashboards/aiops.json`:

```json
{
  "uid": "aiops",
  "title": "AIOps",
  "description": "Detekcja (T22): wynik anomalii względem progu i stan detektora (T24), aktywne alerty z etykietą detector, logi detektora i zdarzenia Warning z Lokiego. Czerwone regiony to okna scenariuszy (chaos/run.py).",
  "tags": ["secure-k8s-aiops"],
  "timezone": "utc",
  "time": {"from": "now-1h", "to": "now"},
  "refresh": "30s",
  "graphTooltip": 1,
  "schemaVersion": 39,
  "annotations": {
    "list": [
      {
        "builtIn": 1,
        "datasource": {"type": "grafana", "uid": "-- Grafana --"},
        "enable": true,
        "hide": true,
        "iconColor": "rgba(0, 211, 255, 1)",
        "name": "Annotations & Alerts",
        "type": "dashboard"
      },
      {
        "name": "Scenariusze",
        "datasource": {"type": "grafana", "uid": "-- Grafana --"},
        "enable": true,
        "iconColor": "red",
        "target": {"type": "tags", "tags": ["scenario"], "matchAny": false, "limit": 100}
      }
    ]
  },
  "links": [{"title": "Dashboardy projektu", "type": "dashboards", "tags": ["secure-k8s-aiops"], "keepTime": true}],
  "panels": [
    {
      "id": 1,
      "type": "timeseries",
      "title": "Wynik anomalii: frontend",
      "description": "aiops_anomaly_score i aiops_anomaly_threshold dla frontend: anomalia, gdy wynik przekracza próg.",
      "gridPos": {"x": 0, "y": 0, "w": 12, "h": 7},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "max(aiops_anomaly_score{service=\"frontend\"})",
          "legendFormat": "wynik",
          "range": true
        },
        {
          "refId": "B",
          "expr": "max(aiops_anomaly_threshold{service=\"frontend\"})",
          "legendFormat": "próg",
          "range": true
        }
      ],
      "fieldConfig": {
        "defaults": {"unit": "none", "min": 0, "decimals": 3},
        "overrides": [
          {
            "matcher": {"id": "byName", "options": "próg"},
            "properties": [
              {"id": "color", "value": {"mode": "fixed", "fixedColor": "red"}},
              {"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [10, 10]}}
            ]
          }
        ]
      }
    },
    {
      "id": 2,
      "type": "timeseries",
      "title": "Wynik anomalii: orders",
      "description": "aiops_anomaly_score i aiops_anomaly_threshold dla orders: anomalia, gdy wynik przekracza próg.",
      "gridPos": {"x": 12, "y": 0, "w": 12, "h": 7},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {"refId": "A", "expr": "max(aiops_anomaly_score{service=\"orders\"})", "legendFormat": "wynik", "range": true},
        {
          "refId": "B",
          "expr": "max(aiops_anomaly_threshold{service=\"orders\"})",
          "legendFormat": "próg",
          "range": true
        }
      ],
      "fieldConfig": {
        "defaults": {"unit": "none", "min": 0, "decimals": 3},
        "overrides": [
          {
            "matcher": {"id": "byName", "options": "próg"},
            "properties": [
              {"id": "color", "value": {"mode": "fixed", "fixedColor": "red"}},
              {"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [10, 10]}}
            ]
          }
        ]
      }
    },
    {
      "id": 3,
      "type": "state-timeline",
      "title": "Stan aiops_anomaly",
      "description": "aiops_anomaly według usługi: 1 = anomalia.",
      "gridPos": {"x": 0, "y": 7, "w": 12, "h": 5},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {"refId": "A", "expr": "max by (service) (aiops_anomaly)", "legendFormat": "{{service}}", "range": true}
      ],
      "fieldConfig": {
        "defaults": {
          "mappings": [
            {
              "type": "value",
              "options": {
                "0": {"index": 0, "text": "norma", "color": "green"},
                "1": {"index": 1, "text": "anomalia", "color": "red"}
              }
            }
          ]
        },
        "overrides": []
      },
      "options": {"showValue": "never", "legend": {"showLegend": false}}
    },
    {
      "id": 4,
      "type": "stat",
      "title": "Model gotowy",
      "description": "aiops_model_ready według usługi: 0 = rozgrzewka, 1 = model wytrenowany.",
      "gridPos": {"x": 12, "y": 7, "w": 6, "h": 5},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "max by (service) (aiops_model_ready)",
          "legendFormat": "{{service}}",
          "instant": true,
          "range": false
        }
      ],
      "fieldConfig": {
        "defaults": {
          "unit": "none",
          "decimals": 0,
          "mappings": [
            {
              "type": "value",
              "options": {
                "0": {"index": 0, "text": "rozgrzewka", "color": "orange"},
                "1": {"index": 1, "text": "gotowy", "color": "green"}
              }
            }
          ]
        },
        "overrides": []
      },
      "options": {"colorMode": "background", "graphMode": "none"}
    },
    {
      "id": 5,
      "type": "stat",
      "title": "Błędy oceny",
      "description": "Przyrost aiops_scoring_errors_total w wybranym zakresie czasu.",
      "gridPos": {"x": 18, "y": 7, "w": 6, "h": 5},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "round(sum(increase(aiops_scoring_errors_total[$__range])))",
          "instant": true,
          "range": false
        }
      ],
      "fieldConfig": {
        "defaults": {
          "unit": "none",
          "decimals": 0,
          "color": {"mode": "thresholds"},
          "thresholds": {
            "mode": "absolute",
            "steps": [{"color": "green", "value": null}, {"color": "red", "value": 1}]
          }
        },
        "overrides": []
      },
      "options": {"colorMode": "background", "graphMode": "none"}
    },
    {
      "id": 6,
      "type": "table",
      "title": "Aktywne alerty",
      "description": "Alerty z etykietą detector (rules, ml, hybrid) aktywne na końcu zakresu czasu.",
      "gridPos": {"x": 0, "y": 12, "w": 8, "h": 6},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "count by (alertname, service, detector, severity) (ALERTS{alertstate=\"firing\", detector!=\"\"})",
          "instant": true,
          "range": false,
          "format": "table"
        }
      ],
      "transformations": [
        {
          "id": "organize",
          "options": {
            "excludeByName": {"Time": true, "Value": true},
            "indexByName": {"alertname": 0, "service": 1, "detector": 2, "severity": 3},
            "renameByName": {"alertname": "Alert", "service": "Usługa", "detector": "Detektor", "severity": "Ważność"}
          }
        }
      ],
      "options": {"sortBy": [{"displayName": "Alert", "desc": false}]}
    },
    {
      "id": 7,
      "type": "state-timeline",
      "title": "Alerty w czasie",
      "description": "Okresy aktywności alertów z etykietą detector według alertu i usługi; po rozwiązaniu alert ma wartość 0 do końca zakresu, więc pasek kończy się w chwili rozwiązania.",
      "gridPos": {"x": 8, "y": 12, "w": 16, "h": 6},
      "datasource": {"type": "prometheus", "uid": "prometheus"},
      "targets": [
        {
          "refId": "A",
          "expr": "max by (alertname, service) (ALERTS{alertstate=\"firing\", detector!=\"\"}) or max by (alertname, service) (max_over_time(ALERTS{alertstate=\"firing\", detector!=\"\"}[$__range]) * 0)",
          "legendFormat": "{{alertname}} · {{service}}",
          "range": true
        }
      ],
      "fieldConfig": {
        "defaults": {
          "mappings": [
            {
              "type": "value",
              "options": {
                "0": {"index": 0, "text": "nieaktywny", "color": "transparent"},
                "1": {"index": 1, "text": "aktywny", "color": "red"}
              }
            }
          ]
        },
        "overrides": []
      },
      "options": {"showValue": "never", "legend": {"showLegend": false}}
    },
    {
      "id": 8,
      "type": "logs",
      "title": "Logi detektora",
      "description": "Logi podów z namespace'u aiops (anomaly-detector, T24).",
      "gridPos": {"x": 0, "y": 18, "w": 12, "h": 7},
      "datasource": {"type": "loki", "uid": "loki"},
      "targets": [{"refId": "A", "expr": "{namespace=\"aiops\"}", "queryType": "range"}],
      "options": {"showTime": true, "wrapLogMessage": true, "sortOrder": "Descending"}
    },
    {
      "id": 9,
      "type": "logs",
      "title": "Zdarzenia Kubernetes (Warning)",
      "description": "Zdarzenia Warning z shop, loadgen, aiops i intruder (loki.source.kubernetes_events).",
      "gridPos": {"x": 12, "y": 18, "w": 12, "h": 7},
      "datasource": {"type": "loki", "uid": "loki"},
      "targets": [
        {
          "refId": "A",
          "expr": "{job=\"loki.source.kubernetes_events\"} | json | type=\"Warning\" | line_format `{{.namespace}} {{.kind}}/{{.name}} {{.reason}}: {{.msg}}`",
          "queryType": "range"
        }
      ],
      "options": {"showTime": true, "wrapLogMessage": true, "sortOrder": "Descending"}
    }
  ]
}
```

2. `deploy/observability/kustomization.yaml`: zastąp cały plik (zasoby bez zmian, dochodzi generator ConfigMap):

```yaml
# Zasoby obserwowalności w monitoring (T16; reguły alertów i Mailpit T19, dashboardy T22). Dołącza je deploy/base,
# więc stosuje je make deploy, a waliduje make manifests. Wartości chartów Helm są w values/ i nie są zasobami.
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: monitoring
resources:
  - recording-rules.yaml
  - alert-rules.yaml
  - mailpit
# Dashboardy Grafany (T22, docs/architektura.md, „Dashboardy”): po jednej ConfigMapie na plik z dashboards/.
# Sidecar Grafany z kube-prometheus-stack (etykieta grafana_dashboard="1", wszystkie namespace'y) wczytuje je
# bez restartu poda. Bez sufiksu z hasza: zmiana pliku i make deploy podmieniają ConfigMapę w miejscu, a nowa
# nazwa zostawiłaby starą ConfigMapę w klastrze (kubectl apply bez --prune) i dwa dashboardy z tym samym uid.
configMapGenerator:
  - name: dashboard-platforma
    files:
      - dashboards/platforma.json
  - name: dashboard-bezpieczenstwo
    files:
      - dashboards/bezpieczenstwo.json
  - name: dashboard-aiops
    files:
      - dashboards/aiops.json
generatorOptions:
  disableNameSuffixHash: true
  labels:
    grafana_dashboard: "1"
    app.kubernetes.io/part-of: secure-k8s-aiops
```

3. Sprawdzenia w korzeniu repozytorium:
   - `for f in deploy/observability/dashboards/*.json; do uv run --locked python -m json.tool "$f" >/dev/null || echo "BŁĄD $f"; done` → brak wyjścia;
   - `mise exec -- kustomize build deploy/overlays/local | mise exec -- yq 'select(.kind == "ConfigMap" and .metadata.namespace == "monitoring") | .metadata.name'` → `dashboard-aiops`, `dashboard-bezpieczenstwo`, `dashboard-platforma` (rozdzielone `---`, bez sufiksów);
   - `make manifests` → `Wszystkie overlaye poprawne (1).`; `make trivy-config` → `Bramka Trivy: deploy/ bez znalezisk HIGH i CRITICAL.`;
   - `make deploy`, `sleep 15`, potem `KUBE_CONTEXT=kind-secure-k8s-aiops mise exec -- uv run --locked pytest tests/observability/test_dashboards.py -v` → `5 passed` (do ok. 3 min, jeśli reguły `http_*` nie mają jeszcze serii).

### Task 3: Kontrakt dashboardów w architekturze, README i zrzuty ekranu
**Commit:** docs: dashboardy Grafany w architekturze i README, zrzuty ekranu (T22)

**Files:**
- Modify: `docs/architektura.md`
- Modify: `README.md`
- Create: `docs/img/grafana-platforma.png`
- Create: `docs/img/grafana-bezpieczenstwo.png`
- Create: `docs/img/grafana-aiops.png`

1. `docs/architektura.md`: między końcem sekcji „Alerty” (akapit kończący się „…osobny e-mail dla frontend i orders.”, linia 312) a nagłówkiem `## Sekrety` (linia 314) wstaw sekcję poniżej, z pustą linią przed i po niej:

```markdown
## Dashboardy

Trzy dashboardy Grafany (T22) są plikami JSON w `deploy/observability/dashboards/`. `deploy/observability/kustomization.yaml` robi z każdego pliku ConfigMapę w monitoring (`configMapGenerator`: `dashboard-platforma`, `dashboard-bezpieczenstwo`, `dashboard-aiops`) z etykietą `grafana_dashboard: "1"` i bez sufiksu z hasza, więc zmiana pliku i `make deploy` podmieniają ConfigMapę w miejscu. Stosuje je `make deploy` (krok `make up`), a sidecar Grafany z kube-prometheus-stack (`grafana.sidecar.dashboards`: etykieta `grafana_dashboard: "1"`, wszystkie namespace'y) wczytuje je bez restartu poda. Grafana nie zapisuje zmian tych dashboardów z UI (`allowUiUpdates: false` w chartcie), więc dashboard zmienia się tylko w pliku JSON.

| Dashboard | Adres | Panele |
|---|---|---|
| Platforma | http://localhost:3000/d/platforma | pody Ready i nie Ready w shop, loadgen, aiops, intruder, monitoring i kube-system; dla frontend i orders z reguł `service:*`: CPU i pamięć względem limitu, restarty (5 min), żądania/s, udział 5xx i p95, z przerywanymi liniami progów alertów |
| Bezpieczeństwo | http://localhost:3000/d/bezpieczenstwo | sumy w zakresie czasu: odrzucenia `POLICY_DENIED`, wszystkie odrzucenia Hubble, odmowy RBAC i odpowiedzi 403 z obsługi żądania; odrzucenia według powodu, tempo `POLICY_DENIED` (cały klaster i `service:policy_drops:rate1m`), tabela odrzuceń według powodu, źródła i celu, odpowiedzi 403 według `verb` i `resource` z odmowami RBAC |
| AIOps | http://localhost:3000/d/aiops | `aiops_anomaly_score` z `aiops_anomaly_threshold` dla frontend i orders, `aiops_anomaly`, `aiops_model_ready`, przyrost `aiops_scoring_errors_total`; alerty z etykietą `detector` aktywne na końcu zakresu i ich okresy aktywności; logi z namespace'u aiops i zdarzenia Warning z Lokiego |

- Wspólne ustawienia: uid jak w adresie, tag `secure-k8s-aiops` (łącza między dashboardami), strefa UTC, ostatnia godzina, odświeżanie co 30 s. Źródła danych po uid: `prometheus` i `loki`.
- Każdy dashboard ma w `annotations.list` zapytanie „Scenariusze” z sekcji „Scenariusze awarii”, więc okna przebiegów `chaos/run.py` są czerwonymi regionami na panelach z osią czasu.
- „Pody nie Ready” liczy pody z `kube_pod_info` bez warunku Ready = true (także Pending, który tego warunku jeszcze nie ma), z pominięciem zakończonych (`Succeeded`).
- Odpowiedzi 403 serwera API mają dwa źródła. Odmowa RBAC zapada w filtrze autoryzacji przed obsługą zasobu, więc nie trafia do `apiserver_request_total`; liczy ją `authorization_attempts_total{result=~"denied|no-opinion"}` (bez etykiet zasobu; RBAC bez pasującej reguły daje `no-opinion`). `apiserver_request_total{code="403"}` liczy 403 z obsługi żądania, np. pod odrzucony przez Pod Security Admission.
- Sumy w zakresie czasu (`increase(…[$__range])`) i panele z `rate` nie liczą pierwszego zdarzenia nowej serii licznika (np. pierwszego odrzucenia nowej pary źródło–cel), tak jak `service:policy_drops:rate1m`.
- „Alerty w czasie”: `ALERTS` ma serie tylko podczas aktywności, więc zapytanie dokłada po rozwiązaniu alertu wartość 0 (`max_over_time(…[$__range]) * 0`) i pasek kończy się w chwili rozwiązania.
- Panele `aiops_*` pokazują „No data”, dopóki detektor (T24) nie działa. Filtrują po etykiecie `service` ∈ {frontend, orders} z kontraktu detektora. ServiceMonitor nadaje celowi etykietę `service` z nazwą Service, a przy domyślnym `honorLabels: false` Prometheus przenosi etykietę `service` metryki do `exported_service`; etykieta z kontraktu musi więc przetrwać scrape (np. `honorLabels: true` w ServiceMonitorze detektora, T24).

Test: `tests/observability/test_dashboards.py` (marker `observability`); na działającym klastrze `uv run --locked pytest tests/observability/test_dashboards.py`. Sprawdza, że `GET /api/search` z tagiem `secure-k8s-aiops` zwraca dokładnie trzy dashboardy z tabeli (uid i tytuł), że każde zapytanie każdego panelu wczytanego przez Grafanę wykonuje się bez błędu (`POST /api/ds/query`, ostatnia godzina) i że zapytania Platformy zwracają skończone wartości, w panelach usług dla frontend i orders (ruch Locusta; do 3 min po `make up`).

Zrzuty po przebiegu `chaos/run.py --scenarios S3,S5,S7 --gap 1m` (czerwone regiony to okna S3, S5 i S7), 10 odmowach RBAC (`kubectl --as=dev --as-group=team:developers -n shop get secrets`) i 10 odrzuceniach poda z `privileged: true` przez Pod Security (`kubectl apply --dry-run=server`):

![Dashboard Platforma: udział 5xx w oknie S3 i restarty orders w oknie S5](img/grafana-platforma.png)

![Dashboard Bezpieczeństwo: odrzucenia POLICY_DENIED intruder → orders w oknie S7, odmowy RBAC i odrzucenia Pod Security (403)](img/grafana-bezpieczenstwo.png)

![Dashboard AIOps: alerty regułowe i zdarzenia Warning w oknach scenariuszy; panele aiops_* czekają na detektor (T24)](img/grafana-aiops.png)
```

2. `docs/architektura.md`, punkt „Adnotacje” w „Scenariusze awarii” (linia 368): zdanie „Bez `dashboardUID` adnotacja należy do całej organizacji, więc dashboard pokazuje ją zapytaniem adnotacji po tagu (T22, wpis w `annotations.list` dashboardu):” zamień na „Bez `dashboardUID` adnotacja należy do całej organizacji, więc dashboardy z sekcji „Dashboardy” (T22) pokazują ją zapytaniem adnotacji po tagu, wpisem w `annotations.list` każdego z nich:”. Blok JSON pod nim zostaje.
3. `docs/architektura.md`, „Struktura repozytorium” (linia 406): w komentarzu `tests/` zamień `(T11–T14, T16–T18, T26, T27)` na `(T11–T14, T16–T18, T22, T26, T27)`.
4. `README.md`:
   - linia 79, komentarz po `uv run --locked pytest tests/observability`: na końcu dopisz `; dashboardy (T22): trzy dashboardy z tagiem secure-k8s-aiops, zapytania paneli bez błędu, dane paneli Platformy (do 3 min po make up)`;
   - linia 127: zdanie „Każde okno dostaje w Grafanie adnotację z tagiem `scenario`; dashboard pokazuje ją zapytaniem adnotacji ze źródłem `-- Grafana --` i filtrem po tagu `scenario` (ustawienia dashboardu → Annotations).” zamień na „Każde okno dostaje w Grafanie adnotację z tagiem `scenario`, którą dashboardy Platforma, Bezpieczeństwo i AIOps pokazują jako czerwony region (podsekcja „Dashboardy (Grafana)” niżej).”. Reszta akapitu zostaje;
   - po podsekcji „Logi i zdarzenia (Loki)” (kończy ją linia 146), przed `### Dane i cechy (aiops)` (linia 148) wstaw, z pustą linią przed i po:

```markdown
### Dashboardy (Grafana)

Po `make up` Grafana ma bez ręcznej konfiguracji trzy dashboardy (T22) z tagiem `secure-k8s-aiops`:

- [Platforma](http://localhost:3000/d/platforma): pody Ready, CPU i pamięć względem limitu, restarty, żądania/s, udział 5xx i p95 frontend i orders z progami alertów;
- [Bezpieczeństwo](http://localhost:3000/d/bezpieczenstwo): odrzucenia Hubble według powodu, źródła i celu, tempo `POLICY_DENIED`, odpowiedzi 403 serwera API: odmowy RBAC (np. `kubectl --as=dev --as-group=team:developers -n shop get secrets`) i odrzucenia przy obsłudze żądania (np. `kubectl apply --dry-run=server` poda z `privileged: true` w shop, które odrzuca Pod Security);
- [AIOps](http://localhost:3000/d/aiops): wynik anomalii względem progu i stan detektora (od T24), aktywne alerty, logi detektora, zdarzenia Warning.

Pliki JSON są w `deploy/observability/dashboards/`, a do Grafany trafiają przez `make deploy`. Zmian z UI Grafana w nich nie zapisuje, więc dashboard zmienia się w pliku JSON. Opis paneli: [docs/architektura.md](docs/architektura.md#dashboardy).
```

5. Zrzuty z działającego klastra z Taskiem 2 (`make deploy` wykonany). Wszystkie polecenia w jednej powłoce w korzeniu repozytorium, po definicjach:

```bash
export KUBE_CONTEXT=kind-secure-k8s-aiops
K="mise exec -- kubectl --context $KUBE_CONTEXT"
# Wynik zapytania natychmiastowego Prometheusa (proxy API serwera, jak w tests/observability): [(etykiety, wartość)].
q() {
  $K get --raw "/api/v1/namespaces/monitoring/services/prometheus-operated:9090/proxy/api/v1/query?query=$(uv run --locked python -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$1")" \
    | uv run --locked python -c 'import json, sys; print([(s["metric"], s["value"][1]) for s in json.load(sys.stdin)["data"]["result"]])'
}
```

   1. Przebieg danych w tle (ok. 12 min, kod 0): `mise exec -- uv run --locked python chaos/run.py --scenarios S3,S5,S7 --gap 1m --run-id t22-zrzuty`. Istniejący `reports/runs/t22-zrzuty` daje kod 2: użyj wtedy `--run-id t22-zrzuty-2` i tej nazwy w skrypcie zakresu niżej.
   2. W trakcie przebiegu odpowiedzi 403 obu rodzajów, z kontrolą każdej odpowiedzi i licznika w Prometheusie (ok. 1,5 min):

```bash
POD='{"apiVersion":"v1","kind":"Pod","metadata":{"name":"t22-privileged","namespace":"shop"},"spec":{"containers":[{"name":"probe","image":"ghcr.io/l3x1cn/secure-k8s-aiops/orders:dev","securityContext":{"privileged":true}}]}}'
for i in $(seq 1 10); do
  $K --as=dev --as-group=team:developers -n shop get secrets 2>&1 | grep -q 'Forbidden' || echo "odmowa RBAC $i: brak Forbidden"
  echo "$POD" | $K apply --dry-run=server -f - 2>&1 | grep -q 'violates PodSecurity' || echo "Pod Security $i: brak odrzucenia"
  sleep 5
done   # brak wyjścia: 10 odmów RBAC i 10 odrzuceń 403 przez Pod Security
sleep 30
q 'sum by (verb, resource) (increase(apiserver_request_total{code="403"}[15m]))'   # wpis z verb POST, resource pods i wartością > 0
q 'sum(increase(authorization_attempts_total{result=~"denied|no-opinion"}[15m]))'   # wartość > 0
```

   3. Po przebiegu zakres czasu w ms, od startu przebiegu − 60 s do końca okna S7 (ostatnia linia `labels.jsonl`) + 30 s:

```bash
RANGE=$(uv run --locked python - <<'EOF'
import datetime, json, pathlib
run = pathlib.Path("reports/runs/t22-zrzuty")
start = json.loads((run / "run.json").read_text())["start"]
end = json.loads((run / "labels.jsonl").read_text().splitlines()[-1])["end"]
def ms(iso, shift):
    return int((datetime.datetime.fromisoformat(iso).timestamp() + shift) * 1000)
print(f"from={ms(start, -60)}&to={ms(end, 30)}")
EOF
)
echo "$RANGE"   # from=<ms>&to=<ms>
```

   4. Utwórz poza repozytorium skrypt jednorazowy `/tmp/t22-zrzuty.py` (Playwright z systemowym Chromium `/usr/bin/chromium`, bez pobierania przeglądarek):

```python
# Zrzuty dashboardów T22: skrypt jednorazowy poza repozytorium, uruchamiany z korzenia repozytorium.
import os
import sys

from playwright.sync_api import sync_playwright

GRAFANA = "http://localhost:3000"
time_range = sys.argv[1]  # from=<ms>&to=<ms>
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium")
    context = browser.new_context(viewport={"width": 1600, "height": 1150})
    # POST /login (jak formularz logowania) ustawia ciasteczko sesji w kontekście przeglądarki.
    login = context.request.post(
        f"{GRAFANA}/login",
        data={"user": "admin", "password": os.environ["GRAFANA_PASSWORD"]},
    )
    if not login.ok:
        sys.exit(f"logowanie do Grafany: {login.status}")
    page = context.new_page()
    for uid in ("platforma", "bezpieczenstwo", "aiops"):
        page.goto(f"{GRAFANA}/d/{uid}?{time_range}", wait_until="load")
        page.wait_for_timeout(8000)
        page.screenshot(path=f"docs/img/grafana-{uid}.png")
        print(f"docs/img/grafana-{uid}.png")
    browser.close()
```

   5. `GRAFANA_PASSWORD="$(make -s grafana-password)" uv run --no-project --with playwright python /tmp/t22-zrzuty.py "$RANGE"` → wypisuje trzy ścieżki `docs/img/grafana-<uid>.png` (viewport 1600×1150). Hasło jest tylko w zmiennej środowiskowej procesu; nie wypisuj go i nie zapisuj w plikach.
   6. Otwórz każdy PNG (`read`) i sprawdź:
      - wszystkie: trzy czerwone regiony adnotacji (S3, S5, S7), żaden panel nie ma ikony błędu zapytania, w kadrze nie ma hasła, tokenu ani okna dialogowego Grafany;
      - Platforma: wartości w 8 panelach, udział 5xx orders nad przerywaną linią 5% w oknie S3, przyrost restartów orders w oknie S5;
      - Bezpieczeństwo: „Odrzucenia POLICY_DENIED” > 0 na czerwonym tle, „Odmowy RBAC (403)” > 0 i „Odrzucenia przy obsłudze żądania (403)” > 0, w tabeli wiersz z `POLICY_DENIED`, źródłem z namespace'u `intruder` i celem `orders`, na wykresie 403 serie `POST pods` i `odmowy RBAC`;
      - AIOps: „Alerty w czasie” ma co najmniej `HighErrorRate · orders` i `PodRestarts · orders`; pasek `HighErrorRate · orders` kończy się przed regionem S7, a nie na prawej krawędzi; „Zdarzenia Kubernetes (Warning)” zawiera `BackOff` poda orders; panele `aiops_*` mają „No data” (detektor T24 nie istnieje).
   7. Okno dialogowe albo baner zasłania panele: w skrypcie przed `page.screenshot` dodaj `page.keyboard.press("Escape")` i `page.wait_for_timeout(1000)`, uruchom go ponownie. Plik powinien mieć mniej niż 1 MB; większy zostaje, a jego rozmiar trafia do opisu PR. Na końcu `rm /tmp/t22-zrzuty.py`.
6. `make lint` przechodzi (ruff sprawdza też Markdown).

## Critical files & anchors

- `deploy/observability/kustomization.yaml`: `namespace: monitoring` obejmuje też ConfigMapy z generatora; `generatorOptions` działa tylko w tym kustomization (ConfigMapa Locusta z `deploy/base/locust` zachowuje sufiks).
- `deploy/observability/values/kube-prometheus-stack.yaml:70-84`: wartości Grafany; sidecar dashboardów i uid źródeł pochodzą z domyślnych wartości chartu i z `additionalDataSources`, bez zmian.
- `tests/observability/test_logs.py:43-53,129-172`: wzorzec `kubectl()`, fixture `cluster` i uwierzytelnienia w Grafanie, który powtarza Task 1.
- `docs/architektura.md:290-314,368,406`: sekcja „Alerty”, granica z „Sekrety”, zdanie o adnotacjach, drzewo repozytorium.
- `README.md:79,127,141-148`: opis testów obserwowalności, akapit o adnotacjach, podsekcje Loki i aiops.

## Verification

Wszystkie kroki w jednej powłoce w korzeniu repozytorium, z definicjami `KUBE_CONTEXT`, `K` i `q` z kroku 5 Tasku 3.

1. **Statyczne:** `make lint` → zielone; `make manifests` → `Wszystkie overlaye poprawne (1).`; `make trivy-config` → `Bramka Trivy: deploy/ bez znalezisk HIGH i CRITICAL.`
2. **Kryterium 1 na świeżej platformie** (po Tasku 3; usuwa klaster za zgodą użytkownika): `make down && make up`, zaraz potem, bez innych poleceń: `mise exec -- uv run --locked pytest tests/observability/test_dashboards.py -v` → `5 passed`: `test_three_dashboards_are_provisioned`, `test_every_panel_query_runs_without_error[platforma]`, `[bezpieczenstwo]`, `[aiops]`, `test_platform_panels_have_data`.
3. **Test wykrywa zepsuty dashboard:** dwie osobne mutacje ConfigMapy `dashboard-platforma` w klastrze (plik w repo bez zmian), każda zbudowana od nowa z repozytorium; pułapka przywraca dashboard `make deploy` także po błędzie i Ctrl+C, a `wait_for` czeka na wczytanie zmiany przez Grafanę zamiast stałego `sleep`:

```bash
T=tests/observability/test_dashboards.py
GA="admin:$(make -s grafana-password)"
# Czeka (do 2 min), aż dashboard platforma w Grafanie zawiera tekst $1.
wait_for() {
  for _ in $(seq 60); do
    curl -sf -u "$GA" http://localhost:3000/api/dashboards/uid/platforma | grep -qF -- "$1" && return 0
    sleep 2
  done
  echo "Grafana nie wczytała zmiany: $1" >&2
  return 1
}
# ConfigMapa dashboard-platforma z repozytorium po wyrażeniu sed $1, zastosowana tylko w klastrze.
mutate() {
  mise exec -- kustomize build deploy/overlays/local \
    | mise exec -- yq 'select(.kind == "ConfigMap" and .metadata.name == "dashboard-platforma")' \
    | sed -e "$1" | $K apply -f -
}
(
  set -e
  trap 'make deploy >/dev/null' EXIT   # przywraca dashboard z repozytorium także po błędzie i Ctrl+C
  mutate 's/or vector(0)/or vector(/'
  wait_for 'or vector("'
  mise exec -- uv run --locked pytest "$T" -k 'every_panel_query and platforma' || true   # A: 1 failed
  mutate 's/service:http_requests:rate1m/service:http_request:rate1m/'
  wait_for 'service:http_request:rate1m'
  mise exec -- uv run --locked pytest "$T" -k platform_panels_have_data || true           # B: 1 failed
)
wait_for 'or vector(0)' && wait_for 'service:http_requests:rate1m'
mise exec -- uv run --locked pytest "$T"                                                  # 5 passed
```

   - A (błąd składni): `1 failed, 4 deselected`, porażka `test_every_panel_query_runs_without_error[platforma]` z `Pody nie Ready (A): 400` i błędem parsowania PromQL; inne panele bez błędu.
   - B (literówka w nazwie reguły, pusty wynik bez błędu): `1 failed, 4 deselected` po ok. 3 min, porażka `test_platform_panels_have_data` z dokładnie `['Żądania/s (A)']`.
   - Po przywróceniu: `5 passed`.
4. **„Pody nie Ready” liczy poda bez warunku Ready** (pod Pending, którego nie da się przypisać do węzła):

```bash
EXPR=$(mise exec -- yq -p json -oy '.panels[] | select(.title == "Pody nie Ready") | .targets[0].expr' deploy/observability/dashboards/platforma.json)
q "$EXPR"                                   # [({}, 'N')]: liczba podów nie Ready przed próbą (zwykle 0)
$K -n monitoring run t22-pending --image=registry.k8s.io/pause:3.10 --restart=Never \
  --overrides='{"apiVersion":"v1","spec":{"nodeSelector":{"t22":"brak-wezla"}}}'
sleep 45
$K -n monitoring get pod t22-pending -o jsonpath='{.status.phase} {.status.conditions[*].type}{"\n"}'   # Pending PodScheduled (bez Ready)
q "$EXPR"                                   # N + 1
$K -n monitoring delete pod t22-pending
sleep 45
q "$EXPR"                                   # N
```

5. **Kryterium 2:** `ls -l docs/img/grafana-platforma.png docs/img/grafana-bezpieczenstwo.png docs/img/grafana-aiops.png` → trzy pliki; ich treść sprawdził krok 5.6 Tasku 3, a sekcja „Dashboardy” w `docs/architektura.md` je osadza.

## Po dostarczeniu (GitHub)

- PR „T22 · Dashboardy Grafana: Platforma, Bezpieczeństwo, AIOps” z `Closes #22`. W opisie: odstępstwo od kolejności z backlogu (T24 otwarte, panele `aiops_*` czekają na detektor), dodatkowa metryka `authorization_attempts_total` dla odmów RBAC (fakt z kodu Kubernetes), wyniki kroków 1–4 weryfikacji i zrzuty.
- Komentarz w #22: kryterium 1 → `make down && make up` i `test_dashboards.py` `5 passed`; kryterium 2 → `docs/img/grafana-{platforma,bezpieczenstwo,aiops}.png`.
- Komentarz w #24: dashboard AIOps czyta `aiops_anomaly_score`, `aiops_anomaly_threshold`, `aiops_anomaly` i `aiops_model_ready` po `service` ∈ {frontend, orders} oraz `aiops_scoring_errors_total`; etykieta `service` metryki przetrwa scrape tylko z `honorLabels: true` w ServiceMonitorze (inaczej trafi do `exported_service`); po wdrożeniu detektora odśwież `docs/img/grafana-aiops.png` procedurą z Tasku 3 z S1 w przebiegu (`AnomalyDetected` w „Alerty w czasie”).
- Komentarz w #27: `tests/observability/test_dashboards.py` już sprawdza 3 dashboardy w `/api/search` (tag `secure-k8s-aiops`), zapytania paneli i dane Platformy; `make test` obejmie go markerem `observability`.

## Assumptions & contingencies

- **Zakres paneli usług (do zmiany przez użytkownika):** CPU, pamięć, restarty i RED pokazują tylko frontend i orders z reguł `service:*` (te same serie co alerty i cechy ML); pozostałych workloadów dotyczy gotowość podów. Inny zakres to zmiana wyrażeń w `platforma.json` i tabeli w `docs/architektura.md`.
- **Odmowy RBAC (do zmiany przez użytkownika):** issue wymienia tylko `apiserver_request_total{code="403"}`, który odmów RBAC nie liczy; dashboard dokłada `authorization_attempts_total`. Bez tej metryki zostają tylko 403 z obsługi żądania (usuń stat 3 i zapytanie B panelu 8 w `bezpieczenstwo.json` oraz zdania o RBAC w dokumentacji).
- **Wygląd (do zmiany przez użytkownika):** polskie tytuły, UTC, ostatnia godzina, odświeżanie 30 s, adnotacje „Scenariusze” na wszystkich trzech dashboardach, alerty AIOps tylko z etykietą `detector`.
- **`q 'sum(increase(authorization_attempts_total{result=~"denied|no-opinion"}[15m]))'` puste po krokach 5.2 Tasku 3:** sprawdź `$K get --raw /metrics | grep -c '^authorization_attempts_total'`. Zero linii → serwer API tej metryki nie wystawia: zastosuj wariant bez odmów RBAC z punktu wyżej i opisz to w PR. Linie są, a Prometheus ich nie ma → sprawdź cel `apiserver` w Prometheusie (`q 'up{job="apiserver"}'`).
- **Dashboardy nie pojawiają się w `/api/search` 60 s po `make deploy`:** `$K -n monitoring logs deploy/kube-prometheus-stack-grafana -c grafana-sc-dashboard --tail=50` (wpisy o zapisie `platforma.json` itd.) i `-c grafana` (błąd provisioningu). Błąd JSON → popraw plik; brak wpisów → sprawdź `$K -n monitoring get configmap -l grafana_dashboard=1`.
- **`GET /api/dashboards/uid/<uid>` zwraca dashboard bez klucza `panels`** (inny schemat w Grafanie 13): `panel_targets` czyta wtedy ten sam dashboard z zasobu Grafany `GET /apis/dashboard.grafana.app/v1beta1/namespaces/default/dashboards/<uid>` (panele w `spec.panels`); plik z repozytorium nie jest źródłem zapytań testu.
- **Błąd zapytania Loki przy `line_format` w backtickach:** w `aiops.json` zamień backticki na cudzysłowy z ucieczką JSON (`line_format \"{{.namespace}} {{.kind}}/{{.name}} {{.reason}}: {{.msg}}\"`).
- **Regiony adnotacji się nie rysują** (T21 sprawdził wpis z kontraktu w Grafanie 13.3.0): dodaj zapytanie w UI (ustawienia dashboardu → Annotations, źródło `-- Grafana --`, filtr po tagu `scenario`), wyeksportuj JSON wpisu i podmień nim wpis „Scenariusze” w trzech plikach i w `docs/architektura.md:370-378`.
- **Alert nie wystrzelił w przebiegu `t22-zrzuty`** (HighErrorRate, PodRestarts): to nie wada dashboardu (czasy alertów: `docs/architektura.md`, „Alerty”); zostaw zrzut i opisz brak w PR. Panel z ikoną błędu albo pasek alertu ciągnący się do prawej krawędzi po rozwiązaniu to wada dashboardu: popraw JSON, `make deploy`, test, nowy zrzut.
- **Brak `/usr/bin/chromium`:** usuń `executable_path="/usr/bin/chromium"` ze skryptu zrzutów i przed uruchomieniem wykonaj `uv run --no-project --with playwright playwright install chromium` (pobiera przeglądarkę do `~/.cache/ms-playwright`).

## Open review findings

Plan Review (openai-codex/gpt-6.2-sol, round 2 of 3) found no blockers. These concerns remain open and do not block approval: decide on them when you approve the plan. The plan-review plugin wrote this section; any later review of the plan replaces it.

- [concern] Warunek wstępny; Makefile:65–71: `/readyz` potwierdza gotowość API Kubernetes, nie całej platformy. Klaster po samym `make cluster` albo po przerwanym `make up` może zwrócić `ok`, mimo że Task 1 nie ma Grafany lub Locusta i kończy się błędem fixture zamiast oczekiwanych 404. Fix: Przed Taskiem 1 potwierdź gotowość Grafany i Locusta oraz dostęp do API Grafany. Jeśli API Kubernetes działa, ale brakuje komponentów, dokończ `make up` bez usuwania klastra.
- [concern] Task 1 — `has_data`: Wymóg danych dla obu usług zależy od tekstu legendy. Zmiana `{{service}}` na `{{service}} — CPU` pozwoli testowi przejść z danymi tylko jednej usługi, mimo że kontrakt panelu się nie zmienił. Fix: Określ w teście, które panele Platformy wymagają `frontend` i `orders`, niezależnie od ustawień legendy; porównuj etykiety serii z odpowiedzi.
- [concern] Task 2 — `aiops.json`, panel „Logi detektora”; docs/architektura.md:263: `{namespace="aiops"}` wybiera również zdarzenia Kubernetes, ponieważ Alloy nadaje im etykietę `namespace`. Panel może pokazywać zdarzenia albo logi innych podów jako logi detektora. Fix: Ogranicz selektor do strumieni kontenera detektora i zapisz wymaganą etykietę w kontrakcie T24. Zdarzenia pozostaw w osobnym panelu.
- [concern] Task 2 — `bezpieczenstwo.json`, panele 3 i 8; Task 3 — opis odpowiedzi 403: `authorization_attempts_total{result=~"denied|no-opinion"}` liczy decyzje całego filtra autoryzacji, nie samego RBAC. Wygenerowanie jednej klasy odmów przez RBAC nie pozwala przypisać mu pozostałych zdarzeń w tej serii. Fix: Nazwij serię „Odmowy autoryzacji API (403)” i przedstaw odmowę RBAC jako przykład zdarzenia, które zwiększa ten licznik.
- [concern] Task 2 — staty w `bezpieczenstwo.json`: Bezwarunkowe `or vector(0)` zrównuje brak zdarzeń z utratą metryk. Po zaniku scrape'u Hubble lub API panel może pokazać zielone zero, a test zapytań nadal przejdzie, bo Prometheus poprawnie wykona wyrażenie. Fix: Pokazuj zero tylko wtedy, gdy jest potwierdzony działający scrape odpowiedniego źródła; w przeciwnym razie pokaż brak danych albo jawny stan awarii źródła.
- [concern] Task 3.5.1–3 — przebieg do zrzutów; `chaos/run.py:248–258`: Opis wymaga uruchomienia scenariuszy w tle, ale podane polecenie działa na pierwszym planie, a procedura nie podaje sposobu oczekiwania na zakończenie ani sprawdzenia kodu wyjścia. Po wklejeniu poleceń kolejno próby 403 zaczną się dopiero po końcowej przerwie 60 s, poza zakresem zrzutu kończącym się 30 s po S7. Fix: Podaj jawne uruchomienie w tle z zapisaniem PID-u albo wskaż drugi terminal. Wymagaj wykonania prób 403 w trakcie przebiegu, a przed odczytem `labels.jsonl` sprawdź kod 0 i obecność zamkniętych okien S3, S5 i S7.
- [concern] Task 3.5.6 — walidacja zrzutu AIOps; Assumptions & contingencies — brak alertu: Krok 5.6 wymaga obu alertów oraz widocznego końca `HighErrorRate`, ale wariant awaryjny każe zostawić zrzut, jeśli któregoś alertu nie było. Taki zrzut nie dowodzi, że oś kończy pasek po rozwiązaniu alertu. Fix: Rozdziel kryterium zrzutu od sprawdzenia zachowania osi. Do sprawdzenia osi wymagaj zarejestrowanego przejścia alertu z aktywnego w rozwiązany; jeśli zrzut nie zawiera danego alertu, nie przypisuj mu tego dowodu w dokumentacji ani PR.
- [concern] Verification 3 — mutacje ConfigMapy; tests/security/mutation_check.sh: Oba przebiegi z mutacją kończą się `|| true`, więc skrypt akceptuje przeżycie mutacji, błąd fixture i inną porażkę niż oczekiwana. Końcowy pytest może się też uruchomić mimo nieudanego `wait_for` po przywróceniu. Fix: Tak jak w repozytoryjnym teście mutacyjnym, wymagaj kodu pytest 1, dokładnie wskazanego testu i oczekiwanej przyczyny porażki, bez błędów fixture. Uzależnij końcowy zielony przebieg od udanego przywrócenia i obu sprawdzeń treści dashboardu.
- [concern] Verification 4 — pod `t22-pending`: Przerwanie próby przed jawnym `delete` zostawia nieschedulowalny pod w `monitoring`. Porównanie globalnego `N → N+1 → N` po stałych opóźnieniach może też dać błędny wynik, jeśli w tym czasie zmieni się gotowość innego poda. Fix: Załóż pułapkę usuwającą wyłącznie pod utworzony przez próbę. Odpytuj do ustalonego limitu o uwzględnienie konkretnego `t22-pending` w zbiorze podów niegotowych i o jego zniknięcie po usunięciu.
