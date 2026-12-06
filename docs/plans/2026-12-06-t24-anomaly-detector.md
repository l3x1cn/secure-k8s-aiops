# T24 · Serwis anomaly-detector i alert AnomalyDetected (issue #24)

## Context

Issue #24 (R4 AI/ML, Sprint 3; zależy od T23, T17, T19, wszystkie scalone) wymaga:
- Deploymentu `anomaly-detector` w aiops (1 replika, obraz z `aiops/`): rozgrzewka → trening → co 30 s cechy → wynik ostatniego punktu;
- metryk z kontraktu (`aiops_anomaly_score`, `aiops_anomaly_threshold`, `aiops_anomaly`, `aiops_model_ready` z etykietą `service`, licznik `aiops_scoring_errors_total`) i ServiceMonitora;
- logu JSON przy przejściu w anomalię: 3 cechy o największym |z| i ostatnie zdarzenia Warning usługi z Lokiego;
- PrometheusRule z alertem `AnomalyDetected` (`for: 1m`, `detector=ml`, `severity=warning`);
- SA bez tokenu, securityContext z T13, egress tylko do Prometheusa i Lokiego, obrazu w matrixie CI.

Kryteria akceptacji: (1) po rozgrzewce `aiops_model_ready` = 1 dla obu usług; (2) S1 daje e-mail `AnomalyDetected` dla `service=orders` w ciągu 3 min, a log zawiera najważniejsze cechy. Komentarze w issue dokładają: nazwę kontenera `anomaly-detector` (panel „Logi detektora”), ServiceMonitor z `honorLabels: true`, `ls` w obrazie (test RBAC), UID 10001 i `/tmp` z `emptyDir` 16Mi (test Pod Security), odświeżenie `docs/img/grafana-aiops.png` z S1 w przebiegu.

Decyzje właściciela (2026-12-06):
- **Detektor:** oba detektory z `aiops.model`, wybór zmienną `DETECTOR`; domyślnie i w Deploymencie `zscore` (kroczący z-score), `isolation-forest` zostaje do demo karty projektu i porównań T30. Powód: w T23 offline IsolationForest p99,5 nie wykrywa S1 (2 z 7), a z-score wykrywa 7 z 7 przy 0 FA/h, S1 po 1,5 min. IsolationForest jest uczony raz, bez douczania.
- **Rozgrzewka:** od startu procesu. Pierwszy trening następuje `TRAIN_WINDOW` po starcie, a każdy restart albo rollout detektora zaczyna nową rozgrzewkę.
- **Kryterium 3 min:** dowodem jest pomiar jednego przebiegu S1 (jak w definicji ukończenia: dowód w komentarzu). Kontrakt czasów zostaje bez zmian: pętla co 30 s, scrape 15 s, alert co 30 s, `for: 1m`, `group_wait: 30s`. Oczekiwany czas e-maila wynosi średnio ok. 145 s, rzadko ponad 180 s. Przekroczenie oznacza diagnozę z rozbiciem opóźnień i nowy przebieg po ≥ 35 min, z nowym identyfikatorem przebiegu.

Stan docelowy: moduły `aiops.loki` i `aiops.detector` z testami (`make unit`), obraz `anomaly-detector` w `make images` i CI, manifesty w `deploy/base/anomaly-detector/`, alert w `deploy/observability/ml-alert-rules.yaml`, testy na klastrze, dowód S1 (e-mail ≤ 3 min, log z cechami), nowy zrzut AIOps i kontrakt w `docs/`.

Gałąź: `t24-serwis-anomaly-detector` z `main` = `origin/main` = `7c6900f` (T23 scalony 2026-12-05), drzewo czyste.

### Ustalone fakty (sprawdzone 2026-12-06)

- **Pakiet `aiops`:**
  - `features.fetch_features(client, start, end)` (`aiops/src/aiops/features.py:49-79`): czasy ze strefą, siatka co 30 s od `start` do `end` włącznie (ułamki sekund obcięte), więc dla zakresu będącego wielokrotnością 30 s (także zerowego) ostatni wiersz to `end`. Indeks `MultiIndex` (`service`, `timestamp`). Brak ewaluacji reguły daje NaN, poza trzema cechami `http_*` (0). `PrometheusError` przy błędzie HTTP, złej odpowiedzi albo braku połączenia. Wartość `+Inf` z API przechodzi jako `inf`.
  - `prometheus.PrometheusClient` (`aiops/src/aiops/prometheus.py`):
    - `REQUEST_TIMEOUT_SECONDS = 30.0` na każde zapytanie, a `fetch_features` wysyła 9 zapytań po kolei;
    - `query_range` sprawdza tylko kod i `status`; odpowiedź „success” bez `data.result` albo z błędną próbką rzuca dziś `KeyError`, `TypeError` albo `ValueError` (`DateParseError` dziedziczy po `ValueError`), a `metric` innego typu niż słownik daje później `AttributeError` w `fetch_features`;
    - wywołania: `aiops/src/aiops/export.py:68`, `aiops/tests/test_export.py:36`, `aiops/tests/test_features.py:29,110`, wszystkie z `transport=` jako słowem kluczowym.
  - `model`:
    - `make_detector(name)`, `DETECTORS = ("isolation-forest", "zscore")`, `warmup(frame, window)` (wiersze [pierwszy krok, pierwszy krok + window));
    - `train_window(environ)` (`TRAIN_WINDOW`, `<N>s`/`<N>m`, domyślnie `30m`, `ValueError` dla złej wartości);
    - `STEP`, `MIN_TRAIN_ROWS = 10`, `Z_MIN_HISTORY = 10`. `fit()` rzuca `ValueError` przy < 10 wynikach, więc IsolationForest potrzebuje co najmniej 10 kroków rozgrzewki (5 min), a z-score 20 (10 min); sprawdzone: `make_detector("zscore").fit(<20 wierszy>)` daje 10 wyników;
    - `RollingZScoreDetector.zscores` liczy historię z 60 poprzednich kroków (`ZSCORE_HISTORY` = 30 min) i pomija NaN, ale nie `inf`. `IsolationForestDetector.score` ocenia wiersze niezależnie, a `inf` w ocenianej partii daje `ValueError` scikit-learn;
  - `score.py:34-35,107-109`: `TOP_FEATURES = 3` i wybór `zscores.loc[start].abs().nlargest(TOP_FEATURES)` (komentarz: „ten sam wybór zrobi log T24”). Stałej używa tylko `score.py`.
  - `aiops/pyproject.toml`: zależności httpx, numpy, pandas, pyarrow, scikit-learn. `prometheus-client` 0.26.0 i `observability` są już w `uv.lock` przez `libs/observability`.
  - Testy pakietu:
    - używają `httpx.MockTransport` i fixtury `synthetic` z `aiops/tests/conftest.py`; ramki `Synthetic.traffic` zaczynają się od `2026-12-01T00:00:00Z`, krok 30 s;
    - `aiops/tests/test_export.py::test_unusual_error_response_is_reported_without_file` parametryzuje nietypowe odpowiedzi Prometheusa i wymaga każdego podanego fragmentu w stderr;
    - pytest działa z `--import-mode=importlib`, więc testy nie importują modułów pomocniczych z katalogu testów.
  - Symulacja scenariusza testu z kroku 3 Tasku 3 (ramka `Synthetic.run(240)`, CPU orders = 0,9 w krokach 130–137 i 210–217, rozgrzewka 60 kroków):
    - z-score: próg 2,66, wynik 44,7 w kroku 130 (pierwsza cecha `cpu_usage_ratio_of_limit`), 7,6 w kroku 131, 1,47 w kroku 140, 44,6 w kroku 210; frontend 1,19 przy progu 2,49;
    - IsolationForest na 30 min rozgrzewki: 0,559 przy progu 0,602, czyli nasycenia CPU nie flaguje (jak w T23).
- **Logi:** `observability.setup_logging(service, level, stream)` i `JsonFormatter` (`libs/observability/src/observability/__init__.py:45-66`) piszą pola kontraktu (`ts`, `level`, `service`, `route`, `status`, `duration_ms`, `msg`, opcjonalnie `exc`). Innych pól nie przyjmują. `setup_logging` wycisza logi INFO httpx. Moduł importuje fastapi, więc zależność od `observability` dokłada fastapi do obrazu (ok. 15 MiB RSS).
- **Pamięć:** proces z numpy, pandas, scikit-learn, prometheus_client, httpx i fastapi zajmuje ok. 220 MiB RSS (pomiar w `.venv`). Fit i 10 ocen z-score trwają 0,06 s, IsolationForest 0,37 s.
- **prometheus_client 0.26.0:** `make_wsgi_app(registry)` i `exposition.ThreadingWSGIServer` są publiczne. `start_http_server` serwuje metryki pod każdą ścieżką, więc `/healthz` wymaga własnej aplikacji WSGI.
- **Klaster `kind-secure-k8s-aiops` działa (28 h):**
  - lokalny, jednorazowy klaster projektu (`make down && make up` odtwarza go od zera), API na `127.0.0.1`;
  - Prometheus 3.15.1 (zakres `[30s]` lewostronnie otwarty), grupa reguł `service` liczy się 1,5–10 ms; metryka `ALERTS_FOR_STATE` ma jako wartość początek aktywności alertu z `for`;
  - Loki 3.7.10, pod `loki-0` z etykietą `app.kubernetes.io/name=loki`, `/ready` → `ready`;
  - Grafana: usługa `kube-prometheus-stack-grafana` w monitoring, port 80; monitoring nie ma NetworkPolicy;
  - polityki `anomaly-detector-ingress` (Prometheus → :8080) i `anomaly-detector-egress` (→ Prometheus :9090, → Loki :3100) już istnieją (T12), konto `aiops/anomaly-detector` z `automountServiceAccountToken: false` też (T11).
- **Kontekst kubectl:** `chaos/run.py` i `tests/security/mutation_check.sh` biorą kontekst ze zmiennej środowiska `KUBE_CONTEXT` (domyślnie `kind-secure-k8s-aiops`). Cele `make` używają `KUBE_CONTEXT := kind-secure-k8s-aiops` z Makefile, które ma pierwszeństwo przed zmienną środowiska. `chaos/run.py` kończy się kodem 2 bez poleceń w klastrze, gdy katalog `reports/runs/<run-id>` istnieje. `make cluster` pomija tworzenie, gdy klaster kind o tej nazwie istnieje.
- **Zdarzenia w Lokim:** `{job="loki.source.kubernetes_events", namespace="shop"} | json | type="Warning" | name=~"orders-.*"` zwraca każdy wpis w osobnym strumieniu, w kolejności strumieni niezależnej od czasu. Linia to JSON z polami m.in. `kind`, `name`, `reason`, `type`, `count` (int), `msg`, a czas wpisu w ns to ostatnie wystąpienie. S1 (pętla CPU w orders) nie musi dawać zdarzeń Warning.
- **Mailpit:** `GET /api/v1/search?query=subject:<alert>` (proxy API serwera: `/api/v1/namespaces/monitoring/services/mailpit:8025/proxy/...`) zwraca `messages` z polami `Subject` i `Created` (ISO z `Z`). Temat ma postać `[FIRING:1] PodRestarts orders (rules shop monitoring/kube-prometheus-stack-prometheus warning)`.
- **Alertmanager:** `group_by: [alertname, service]`, `group_wait: 30s`, `group_interval: 5m`. Alert w grupie, która już wysłała powiadomienie, czeka na `group_interval`, więc pomiar S1 wymaga braku alertu `AnomalyDetected` dla orders przed startem S1.
- **Czasy alertów:** T19 zmierzył PolicyDeniedConnections (`for: 1m`) → e-mail po 110–130 s. Ścieżka ML dokłada pętlę detektora (0–30 s) i jego scrape (0–15 s).
- **Dashboard AIOps** (`deploy/observability/dashboards/aiops.json`) czyta:
  - `max(aiops_anomaly_score{service="…"})`, `max(aiops_anomaly_threshold{service="…"})`, `max by (service) (aiops_anomaly)`, `max by (service) (aiops_model_ready)`, `round(sum(increase(aiops_scoring_errors_total[$__range])))`;
  - `ALERTS{detector!=""}`;
  - logi `{namespace="aiops", container="anomaly-detector"}`.
- **Zrzuty:** `/usr/bin/chromium` i Playwright (`uv run --no-project --with playwright`) działają na tej maszynie. Procedurę zrzutu opisuje `docs/plans/2026-12-04-t22-dashboardy-grafana.md:1167-1234`.

## Approach

Kolejność 1 → 7, bo każdy Task zależy od poprzednich:
- Tasky 1–3 (Python) dodają kod i testy jednostkowe;
- Tasky 4–5 (konfiguracja) dodają obraz i manifesty;
- Task 6 (Python) dodaje testy na klastrze;
- Task 7 wdraża detektor, mierzy S1 i zapisuje kontrakt.

Po każdym Tasku `make lint` i `make unit` są zielone.

Wspólne nazwy (kontrakt Tasków):
- moduł `aiops.detector`, uruchamiany `python -m aiops.detector`; stałe `SERVICE_NAME = "anomaly-detector"` i `PORT = 8080`; zmienne środowiska `DETECTOR`, `TRAIN_WINDOW`, `PROMETHEUS_URL`, `LOKI_URL`;
- najkrótsze `TRAIN_WINDOW` (wielokrotność 30 s): 5m dla `isolation-forest`, 10m dla `zscore`;
- obraz `ghcr.io/l3x1cn/secure-k8s-aiops/anomaly-detector` z `aiops/Dockerfile`;
- w namespace aiops Deployment, Service, ServiceMonitor i kontener o nazwie `anomaly-detector`, etykieta `app.kubernetes.io/name: anomaly-detector`, port `http` 8080 (`/metrics`, `/healthz`);
- PrometheusRule `ml-anomaly` (grupa `ml-anomaly`) w `deploy/observability/ml-alert-rules.yaml`;
- log analizy: linia WARNING `msg` = `anomaly detected: <usługa>` z polami `target`, `detector`, `score`, `threshold`, `top_features` (lista `{feature, value, z}`), `events` (lista `{ts, kind, name, reason, count, msg}` albo `null`).

### Task 1: Pola dodatkowe w logu JSON (libs/observability)
**Commit:** feat(observability): dodatkowe pola zdarzenia w logu JSON (T24)

**Files:**
- Modify: `libs/observability/src/observability/__init__.py`
- Test: `libs/observability/tests/test_observability.py`

1. Najpierw testy w `libs/observability/tests/test_observability.py` (fixtura `log_stream` i funkcja `log_lines` już są):

```python
def test_extra_fields_follow_contract_fields(log_stream):
    fields = {"target": "orders", "top_features": [{"feature": "cpu", "z": 48.3}]}
    logging.getLogger("demo").warning(
        "anomaly detected: orders",
        extra={"fields": {**fields, "service": "spoofed", "exc": "fake traceback"}},
    )
    [entry] = log_lines(log_stream)
    assert CONTRACT_FIELDS <= entry.keys()
    assert entry["service"] == "demo"  # pole kontraktu nie daje się nadpisać
    assert "exc" not in entry  # exc tylko z prawdziwego wyjątku
    assert {key: entry[key] for key in fields} == fields
    assert list(entry)[-2:] == ["target", "top_features"]  # dodatkowe pola na końcu


def test_extra_fields_do_not_replace_real_exception(log_stream):
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        logging.getLogger("demo").exception(
            "failed", extra={"fields": {"exc": "fake traceback"}}
        )
    [entry] = log_lines(log_stream)
    assert "RuntimeError: boom" in entry["exc"]
```

2. W `libs/observability/src/observability/__init__.py` pod `_CONTRACT_LEVELS` dodaj:

```python
# Klucze linii logu z kontraktu (z opcjonalnym exc): pola z extra={"fields": ...} ich nie nadpisują.
_CONTRACT_KEYS = frozenset(
    {"ts", "level", "service", "route", "status", "duration_ms", "msg", "exc"}
)
```

   a w `JsonFormatter.format` po bloku `if record.exc_info: …`, przed `return json.dumps(...)`:

```python
        # Pola dodatkowe zdarzenia (np. analiza anomalii detektora, T24):
        # logger.warning(..., extra={"fields": {...}}). Klucze kontraktu są zarezerwowane.
        for key, value in getattr(record, "fields", {}).items():
            if key not in _CONTRACT_KEYS:
                entry[key] = value
```

3. Docstring klasy: „Jedna linia JSON na zdarzenie z polami kontraktu; brakujące pola mają wartość null, a pola z `extra={"fields": {...}}` spoza kontraktu dochodzą na końcu.”
4. Sprawdzenie: `uv run --locked pytest libs/observability` przechodzi. Bez kroku 2 nie przechodzi `test_extra_fields_follow_contract_fields`; `test_extra_fields_do_not_replace_real_exception` przechodzi także przed zmianą i pilnuje regresji.

### Task 2: Klient Lokiego i niepoprawne odpowiedzi Prometheusa
**Commit:** feat(aiops): klient Lokiego i błąd dla niepoprawnej odpowiedzi Prometheusa (T24)

**Files:**
- Create: `aiops/src/aiops/loki.py`
- Modify: `aiops/src/aiops/prometheus.py`
- Test: `aiops/tests/test_loki.py`
- Test: `aiops/tests/test_export.py`

Wzór: `aiops/src/aiops/prometheus.py` (klient httpx z `transport` dla testów, context manager, błąd jako własny wyjątek). Detektor działa bez końca, a wyjątek spoza `PrometheusError`/`LokiError` restartuje proces i rozgrzewkę. Dlatego każde pole odpowiedzi czytane dalej (lista wyników, mapa etykiet, próbki, linie) klient sprawdza sam, a zła struktura odpowiedzi „success” jest błędem klienta.

1. Najpierw testy.
   - `aiops/tests/test_export.py`, `test_unusual_error_response_is_reported_without_file`: dopisz trzy parametry z oczekiwanymi fragmentami `["200", "invalid response"]`:
     - `httpx.Response(200, json={"status": "success", "data": {}})`, id `success-without-result`;
     - `httpx.Response(200, json={"status": "success", "data": {"result": [{"metric": {"service": "orders"}, "values": [["x", "1"]]}]}})`, id `success-with-bad-sample`;
     - `httpx.Response(200, json={"status": "success", "data": {"result": [{"metric": [], "values": []}]}})`, id `success-with-bad-metric`.
   - `aiops/tests/test_loki.py`: `LokiClient("http://loki", transport=httpx.MockTransport(handler))`, `START = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)`, `END = START + timedelta(minutes=10)`.
     - `test_query_asks_for_newest_entries_in_window`: handler zapisuje `request.url.params` i zwraca `{"status": "success", "data": {"resultType": "streams", "result": []}}`. Wywołanie `query_range('{job="x"}', START, END, 5)` daje `[]`. Parametry: ścieżka `/loki/api/v1/query_range`, `query` bez zmian, `start` = `str(pd.Timestamp(START).value)`, `end` = `str(pd.Timestamp(END).value)` (ns), `limit` = `"5"`, `direction` = `"backward"`.
     - `test_entries_from_all_streams_are_sorted_newest_first`: dwa strumienie (`{"a": "1"}` z wpisami w START + 1 min i START + 3 min, `{"a": "2"}` z wpisem w START + 2 min; czasy jako napisy ns). Wynik to trzy `LogEntry` w kolejności START + 3, + 2, + 1 min, z `timestamp` UTC, etykietami strumienia i linią.
     - `test_error_response_raises_loki_error`: odpowiedź 400 z treścią `parse error at line 1` daje `LokiError` z `match="loki responded 400: parse error at line 1"`.
     - `test_invalid_success_response_raises_loki_error` (parametry treści z `"status": "success"`: `"data": {}`; `"data": {"result": [{"stream": {}, "values": [["x", "line"]]}]}`; `"data": {"result": [{"stream": [], "values": []}]}`; `"data": {"result": [{"stream": {}, "values": [["1", 5]]}]}`): `LokiError` z `match="loki returned an invalid response \\(200\\)"`.
     - `test_unreachable_loki_raises_loki_error`: handler rzuca `httpx.ConnectError("refused", request=request)` (jak `test_unreachable_prometheus_exits_with_error`), co daje `LokiError` z `match="loki unreachable"`.
     - `test_naive_times_are_rejected`: `START.replace(tzinfo=None)` daje `ValueError`.
2. `aiops/src/aiops/prometheus.py`:
   - `PrometheusClient.__init__(self, url: str, transport: httpx.BaseTransport | None = None, timeout: float = REQUEST_TIMEOUT_SECONDS)`; `timeout` trafia do `httpx.Client`. Istniejące wywołania się nie zmieniają.
   - W `_range_series` na początku sprawdź `labels = item["metric"]`: słownik z kluczami i wartościami typu `str`, inaczej `TypeError(f"metric is not a label map: {labels!r}")`.
   - W `query_range` ostatnią linię zamień na

```python
        try:
            return [_range_series(item) for item in body["data"]["result"]]
        except (KeyError, TypeError, ValueError) as exc:
            raise PrometheusError(
                f"prometheus returned an invalid response ({response.status_code}): {exc!r}"
            ) from exc
```

3. `aiops/src/aiops/loki.py`:

```python
"""Klient zapytań zakresowych HTTP API Lokiego (`GET /loki/api/v1/query_range`).

W klastrze (T24): http://loki.monitoring.svc:3100, bez uwierzytelnienia i nagłówka
X-Scope-OrgID (auth_enabled: false, T17). Zapytanie o logi zwraca strumienie; z `| json`
każdy wpis bywa osobnym strumieniem, więc klient sortuje wpisy sam.
"""

REQUEST_TIMEOUT_SECONDS = 10.0


class LokiError(Exception):
    """Loki nieosiągalny albo odpowiedź API inna niż sukces."""


@dataclass(frozen=True)
class LogEntry:
    """Wpis wyniku: czas (UTC), etykiety strumienia i treść linii."""

    timestamp: pd.Timestamp
    labels: dict[str, str]
    line: str


class LokiClient:
    def __init__(
        self,
        url: str,
        transport: httpx.BaseTransport | None = None,
        timeout: float = REQUEST_TIMEOUT_SECONDS,
    ) -> None: ...

    # __enter__, __exit__, close jak w PrometheusClient

    def query_range(
        self, query: str, start: datetime, end: datetime, limit: int
    ) -> list[LogEntry]:
        """Najwyżej `limit` najnowszych wpisów z [start, end], od najnowszego."""
```

   - Czasy bez strefy: `ValueError("start and end must be timezone-aware")`, jak w `fetch_features`.
   - Parametry zapytania: `query`, `start` = `pd.Timestamp(start).value`, `end` = `pd.Timestamp(end).value`, `limit`, `direction` = `"backward"`.
   - `httpx.HTTPError` zamienia się na `LokiError(f"loki unreachable: {exc!r}")`.
   - Treść odpowiedzi czytaj jak w `PrometheusClient.query_range` (`response.json()`, przy błędzie dekodowania albo braku słownika pusty słownik). `response.is_error` albo `status` różny od `"success"` daje `LokiError(f"loki responded {response.status_code}: {response.text}")`, bo Loki zwraca błąd jako zwykły tekst.
   - Wynik: `LogEntry(pd.Timestamp(int(ns), unit="ns", tz="UTC"), labels, line)` dla każdej pary `ns, line` z `data.result[*].values`, posortowany malejąco po czasie i obcięty do `limit`. `labels = stream["stream"]` musi być słownikiem `str` → `str`, a `line` napisem; inaczej `TypeError`. Budowa listy jest w `try`: `KeyError`, `TypeError` albo `ValueError` daje `LokiError(f"loki returned an invalid response ({response.status_code}): {exc!r}")`.
4. Sprawdzenie: `uv run --locked pytest aiops/tests/test_loki.py aiops/tests/test_export.py aiops/tests/test_features.py`.

### Task 3: Serwis detektora (aiops.detector)
**Commit:** feat(aiops): serwis anomaly-detector z metrykami i logiem analizy (T24)

**Files:**
- Modify: `aiops/pyproject.toml`
- Modify: `uv.lock`
- Modify: `aiops/src/aiops/model.py`
- Modify: `aiops/src/aiops/score.py`
- Create: `aiops/src/aiops/detector.py`
- Test: `aiops/tests/test_detector.py`

Zależy od Tasku 1 (`extra={"fields": ...}`) i Tasku 2 (`LokiClient`, `LokiError`, `LogEntry`, parametr `timeout` obu klientów, `PrometheusError` dla złej odpowiedzi).

1. **Zależności:** w `aiops/pyproject.toml` dopisz do `dependencies` (kolejność alfabetyczna) `"observability"` i `"prometheus-client>=0.26.0"`. Dodaj sekcję `[tool.uv.sources]` z `observability = { workspace = true }`, jak w `services/frontend/pyproject.toml`. Potem `uv lock`, które dopisuje tylko te dwie krawędzie przy pakiecie `aiops` w `uv.lock`, bez zmian wersji.
2. **Wspólny wybór cech:** w `aiops/src/aiops/model.py` pod `DETECTORS` dodaj:

```python
# Cechy o największym |z| w logu analizy detektora (T24) i w raporcie aiops.score.
TOP_FEATURES = 3


def largest_zscores(z: pd.Series, n: int = TOP_FEATURES) -> pd.Series:
    """`n` cech o największym |z| z wiersza zscores(): wartości ze znakiem, od największego |z|."""
    return z[z.abs().nlargest(n).index]
```

   W `aiops/src/aiops/score.py` usuń `TOP_FEATURES` z komentarzem (linie 34–35), zaimportuj `largest_zscores` z `aiops.model`, a w pętli alertów zastąp dwie linie `top = …` i `top_features[alert] = …` jedną: `top_features[alert] = largest_zscores(zscores.loc[start]).index.tolist()`. Istniejące `aiops/tests/test_score.py` (3 cechy, pierwsza `cpu_usage_ratio_of_limit`) pokrywają tę zmianę.
3. **Najpierw testy** `aiops/tests/test_detector.py`. Pomocnicze definicje w pliku testu:
   - `STARTED = pd.Timestamp("2026-12-01T00:00:00Z")` (pierwszy krok ramek `Synthetic`), `WINDOW = pd.Timedelta(minutes=30)`, `STEPS = 240`, `CPU = FEATURE_COLUMNS.index("cpu_usage_ratio_of_limit")`, `at(step) = STARTED + step * 30 s`;
   - `LivePrometheus(frame)`: handler `MockTransport` dla ramki w formacie `aiops.export`.
     - Z parametrów `start` i `end` (sekundy unix) zapisuje okno do `self.windows`.
     - Gdy `self.error` (klasa wyjątku httpx) jest ustawiona, rzuca `self.error("timed out", request=request)`; gdy `self.status != 200`, zwraca ten kod z tekstem `unavailable`.
     - Inaczej znajduje kolumnę po `feature_query(rule) == params["query"]` (`aiops.features.FEATURES`) i zwraca `{"status": "success", "data": {"resultType": "matrix", "result": [...]}}` z serią `{"metric": {"namespace": "shop", "service": s}, "values": [[ts.timestamp(), str(v)], ...]}` dla każdej usługi.
     - Seria ma próbki ramki z `[start, end]` bez NaN; NaN w ramce i kroki spoza ramki to brak ewaluacji, a `inf` przechodzi jako `"inf"`;
   - `FakeLoki(events)`: zapisuje `request.url.params` do `self.requests`; przy `self.status != 200` zwraca ten kod z tekstem `loki down`. Inaczej zwraca każdy element `(czas, zdarzenie)` jako osobny strumień `{"stream": {"job": "loki.source.kubernetes_events", "namespace": "shop"}, "values": [[str(czas.value), linia]]}`, od najstarszego. Linia to `json.dumps(zdarzenie)` dla słownika albo sam napis;
   - fixtura `logs`: zapamiętuje `logging.getLogger().handlers[:]` i poziom, wywołuje `setup_logging(SERVICE_NAME, stream=io.StringIO())`, zwraca funkcję parsującą linie JSON, a na końcu przywraca handlery i poziom (wzór: `log_stream` w `libs/observability/tests/test_observability.py`);
   - fabryka `make_service(frame, events=(), detector="zscore", window=WINDOW)` zwraca `(DetectorService, Metrics, LivePrometheus, FakeLoki)` z klientami na `MockTransport`, `started=STARTED`; `sample(metrics, name, service=None)` = `metrics.registry.get_sample_value(name, {"service": service} if service else {})`;
   - ramki: `frontend, orders = synthetic.run(STEPS)`, `synthetic.features(frontend, orders)`; zmiany ramki orders przed `synthetic.features`.

   Testy (każdy musi nie przejść przed krokiem 4):
   - `test_window_must_cover_detector_minimum` (parametry `(detector, wartość TRAIN_WINDOW, komunikat albo None)`):
     - `("isolation-forest", "5m", None)` i `("zscore", "10m", None)` przechodzą;
     - `("isolation-forest", "270s", "270s is shorter than 300s needed by isolation-forest")`;
     - `("zscore", "570s", "570s is shorter than 600s needed by zscore")`;
     - `("zscore", "615s", "615s is not a multiple of 30s")`;
     - wywołanie: `check_window(detector, parse_window(wartość))`, błąd sprawdza `pytest.raises(ValueError, match=…)`.
   - `test_nothing_is_fetched_before_warmup_ends`: `step(at(59))` nie wysyła zapytań (`windows == []`). Dla obu usług `aiops_model_ready` = 0, `aiops_anomaly` = 0, `aiops_anomaly_score` i `aiops_anomaly_threshold` to NaN, a `aiops_scoring_errors_total` = 0.
   - `test_each_service_trains_on_minimum_window_after_start` (parametr `name` z `DETECTORS`, `window = MIN_WINDOW[name]`, `steps = window // pd.Timedelta(seconds=30)`):
     - `step(at(steps - 1))` nie wysyła zapytań;
     - `step(at(steps))` wysyła dokładnie 9 zapytań (jedno na cechę), wszystkie o okno `(at(steps) - max(window, SCORING_HISTORY[name]), at(steps))`, czyli trening i ocena dzielą jedno pobranie, a kroki sprzed startu nie mają danych;
     - obie usługi mają `aiops_model_ready` = 1, a próg każdej = `pytest.approx(make_detector(name).fit(<ramka usługi>.iloc[:steps]).threshold)`;
     - wynik obu usług jest skończony, a w logu są dwie linie INFO zaczynające się od `model ready: frontend` i `model ready: orders`;
     - `step(at(steps + 1))` pyta o okno `(at(steps + 1) - SCORING_HISTORY[name], at(steps + 1))`, czyli dla `isolation-forest` tylko o ostatni krok.
   - `test_failed_fetch_retries_training_on_next_step` (`isolation-forest`, `WINDOW`):
     - `status = 503`, `step(at(60))`: modele niegotowe, licznik błędów 1, linia ERROR z `msg` zaczynającym się od `prometheus query failed: prometheus responded 503`;
     - `status = 200`, `step(at(61))`: obie usługi gotowe, próg orders = `approx(make_detector("isolation-forest").fit(orders.iloc[1:61]).threshold)`, czyli trening na przesuniętym oknie.
   - `test_service_without_enough_warmup_rows_waits` (`isolation-forest`): `orders.iloc[:60, CPU] = nan`, `step(at(60))`. frontend gotowy, orders nie, licznik błędów 1, linia WARNING z `msg` zaczynającym się od `training orders failed, retrying in 30 s: 0 complete rows`.
   - `test_infinite_values_count_as_missing` (parametr `name` z `DETECTORS`, `WINDOW`): `orders.iloc[10:15, CPU] = inf` (rozgrzewka) i `orders.iloc[100, CPU] = inf` (oceniany krok).
     - `step(at(60))`: orders gotowy, próg skończony i równy `approx(make_detector(name).fit(<orders z NaN zamiast inf>.iloc[:60]).threshold)`;
     - `step(at(100))`: wynik orders NaN, `aiops_anomaly` orders = 0, licznik błędów 0;
     - `step(at(101))`: wynik orders skończony, czyli ocena wraca od razu w następnym kroku.
   - `test_cpu_saturation_raises_anomaly_and_logs_analysis_once` (`zscore`):
     - dane: `orders.iloc[130:138, CPU] = 0.9` i `orders.iloc[210:218, CPU] = 0.9` (S1); zdarzenia `(at(125), {"kind": "Pod", "name": "orders-1", "reason": "BackOff", "type": "Warning", "count": 1, "msg": "Back-off"})` i `(at(129), {… "reason": "Unhealthy", "count": 3, "msg": "Readiness probe failed"})`;
     - `step(at(60))`, potem `step(at(130))`: `aiops_anomaly` orders = 1, frontend = 0, wynik orders > próg;
     - jedna linia WARNING z `msg` = `anomaly detected: orders`, `target` = `orders`, `detector` = `zscore`, a `score` i `threshold` są równe (`approx`) wartościom gauge'y;
     - `top_features` ma 3 elementy z kluczami `feature`, `value`, `z`; pierwszy to `cpu_usage_ratio_of_limit` z `value` ≈ 0.9 i `z` > 0;
     - `events` = `[{"ts": at(129).isoformat(), "kind": "Pod", "name": "orders-1", "reason": "Unhealthy", "count": 3, "msg": "Readiness probe failed"}, {…BackOff…}]`;
     - jedno zapytanie do Lokiego: `query` = `{job="loki.source.kubernetes_events", namespace="shop"} | json | type="Warning" | name=~"orders-.*"`, `limit` = `"5"`, `direction` = `"backward"`, `start` = `str((at(130) - 10 min).value)`, `end` = `str(at(130).value)`;
     - `step(at(131))`: anomalia trwa, dalej jedna linia analizy. `step(at(140))`: `aiops_anomaly` orders = 0. `step(at(210))`: anomalia i druga linia analizy.
   - `test_malformed_event_line_keeps_analysis` (`zscore`, nasycenie CPU w kroku 130, jedno zdarzenie `(at(129), "not json")`): po `step(at(60))` i `step(at(130))` linia analizy ma `events` = `[{"ts": at(129).isoformat(), "kind": None, "name": None, "reason": None, "count": None, "msg": "not json"}]`.
   - `test_step_without_last_point_has_no_score`: `orders.iloc[100, CPU] = nan`, `step(at(60))`, `step(at(100))`. Wynik orders to NaN, `aiops_anomaly` orders = 0, licznik błędów 0, wynik frontend skończony.
   - `test_stalled_fetch_after_anomaly_clears_flag` (`zscore`, nasycenie CPU w krokach 130–137): `step(at(60))`, `step(at(130))` daje `aiops_anomaly` orders = 1. Potem `prometheus.error = httpx.ReadTimeout` i `step(at(131))`: licznik błędów 1, linia ERROR z `msg` zaczynającym się od `prometheus query failed: prometheus unreachable`, wynik obu usług NaN, `aiops_anomaly` = 0 dla obu, `aiops_model_ready` dalej 1. Flaga z poprzedniego kroku nie zostaje bez nowej oceny.
   - `test_loki_error_keeps_analysis_without_events`: dane jak w teście nasycenia CPU, `FakeLoki.status = 500`, `step(at(60))`, `step(at(130))`. Linia analizy ma `events` = `None`, jest linia ERROR z `msg` zaczynającym się od `loki query failed: loki responded 500`, a licznik błędów wynosi 1.
   - `test_http_server_serves_metrics_and_healthz`: `server = serve(Metrics().registry, port=0)`, a w `finally` wywołaj `server.shutdown()` i `server.server_close()`. Na `http://127.0.0.1:{server.server_port}`:
     - `GET /healthz` → 200, JSON `{"status": "ok"}`;
     - `GET /metrics` → 200, treść zawiera `aiops_model_ready{service="orders"} 0.0` i `aiops_scoring_errors_total 0.0`;
     - `GET /nope` → 404.
   - `test_invalid_configuration_exits_with_code_2` (parametry: `{"TRAIN_WINDOW": "0m"}` → `msg` zaczyna się od `TRAIN_WINDOW: expected <N>s or <N>m`; `{"DETECTOR": "lstm"}` → `DETECTOR: expected one of isolation-forest, zscore`; `{"TRAIN_WINDOW": "9m"}` → `TRAIN_WINDOW: 540s is shorter than 600s needed by zscore`): `main(environ=...)` zwraca 2, a ostatnia linia stdout (`capsys`) to JSON z `level` = `ERROR` i tym `msg`. Fixtura `logs` przywraca handlery po teście.
4. **`aiops/src/aiops/detector.py`**:
   - Docstring modułu streszcza kontrakt: rozgrzewka od startu, trening, ocena co 30 s, metryki, log analizy, odsyłacz do `docs/architektura.md` („Detektor (T24)”).
   - Stałe:
     - `SERVICE_NAME = "anomaly-detector"`, `PORT = 8080`;
     - `DETECTOR_ENV = "DETECTOR"`, `DEFAULT_DETECTOR = "zscore"`;
     - `PROMETHEUS_URL_ENV = "PROMETHEUS_URL"`, `DEFAULT_PROMETHEUS_URL = "http://prometheus-operated.monitoring.svc:9090"`;
     - `LOKI_URL_ENV = "LOKI_URL"`, `DEFAULT_LOKI_URL = "http://loki.monitoring.svc:3100"`;
     - `PROMETHEUS_TIMEOUT_SECONDS = 1.5` i `LOKI_TIMEOUT_SECONDS = 5.0` z komentarzem: 9 zapytań po najwyżej 1,5 s i zdarzenia po najwyżej 5 s na usługę mieszczą krok w 30 s. Flaga jednego kroku jest więc widoczna krócej niż 60 s (z 15 s scrape'u) i sama nie spełni `for: 1m`; zapytanie, które nie zdąży, kończy krok błędem i zeruje flagi;
     - `SCORING_HISTORY = {"isolation-forest": pd.Timedelta(0), "zscore": ZSCORE_HISTORY}` z komentarzem: z-score liczy średnią i odchylenie z 30 min przed ocenianym krokiem, a IsolationForest ocenia wiersze niezależnie, więc dostaje tylko ostatni (issue mówi o 5 min, `docs/detekcja.md` o 30 min dla z-score);
     - `MIN_WINDOW = {"isolation-forest": MIN_TRAIN_ROWS * STEP, "zscore": (Z_MIN_HISTORY + MIN_TRAIN_ROWS) * STEP}` z komentarzem: IsolationForest potrzebuje `MIN_TRAIN_ROWS` pełnych wierszy, a z-score dodatkowo `Z_MIN_HISTORY` wcześniejszych kroków przed pierwszym wynikiem;
     - `EVENTS_LOOKBACK = pd.Timedelta(minutes=10)`, `EVENTS_LIMIT = 5`, `EVENT_FIELDS = ("kind", "name", "reason", "count", "msg")`.
   - `events_query(service: str) -> str` zwraca `f'{{job="loki.source.kubernetes_events", namespace="shop"}} | json | type="Warning" | name=~"{service}-.*"'`.
   - `check_window(detector: str, window: pd.Timedelta) -> None`:
     - `window % STEP` różne od zera → `ValueError(f"{s}s is not a multiple of {STEP_SECONDS}s")`, gdzie `s = int(window.total_seconds())`;
     - `window < MIN_WINDOW[detector]` → `ValueError(f"{s}s is shorter than {m}s needed by {detector}")`, gdzie `m` to sekundy minimum.
   - `class Metrics` z własnym `CollectorRegistry` w `self.registry`:
     - gauge'e z etykietą `service`: `score` (`aiops_anomaly_score`), `threshold` (`aiops_anomaly_threshold`), `anomaly` (`aiops_anomaly`), `model_ready` (`aiops_model_ready`);
     - `errors = Counter("aiops_scoring_errors", …)`, eksponowany jako `aiops_scoring_errors_total`;
     - opisy po polsku, np. „Wynik anomalii ostatniego kroku (większy = bardziej anomalny); NaN bez wyniku”, „Próg wyniku z rozgrzewki; NaN przed treningiem”, „1 = wynik ostatniego kroku powyżej progu”, „1 = model usługi wytrenowany”, „Błędy pobierania cech i zdarzeń oraz nieudane treningi”;
     - w `__init__` dla każdej usługi z `SERVICES`: score i threshold = NaN, anomaly = 0, model_ready = 0.
   - `class DetectorService` z `__init__(self, prometheus: PrometheusClient, loki: LokiClient, metrics: Metrics, *, detector: str, window: pd.Timedelta, started: datetime)`:
     - stan: `train_at = started + window`, `models: dict[str, Detector] = {}`, `anomalous = dict.fromkeys(SERVICES, False)`, `history = SCORING_HISTORY[detector]`;
     - `step(self, now: datetime) -> None`, jedno pobranie cech na krok:
       - `training = now >= train_at and len(models) < len(SERVICES)`; bez treningu i bez modeli koniec kroku (bez zapytań);
       - `span = max(window, history) if training else history`, `frame = fetch_features(prometheus, now - span, now).replace([math.inf, -math.inf], math.nan)`. Wartość nieskończona to brak ewaluacji, jak NaN: modele dostają tylko liczby skończone albo NaN, więc progi, wyniki i |z| w logu są skończone (odchylenie z-score ma dolną granicę `STD_FLOOR`);
       - przy `PrometheusError`: licznik błędów +1, ERROR `prometheus query failed: %s`, każda usługa z modelem dostaje score = NaN, anomaly = 0, `anomalous` = False; koniec kroku;
       - dla każdej usługi z `SERVICES`: `features = frame.xs(service, level="service")`; przy `training` i braku modelu `_train(service, features)`; potem, gdy usługa ma model, `_score(service, features, now)`;
     - `_train(service, features)`:
       - `end = features.index[-1]`, `rows = warmup(features.loc[end - window:], window)`, czyli kroki [teraz − window, teraz); `window` jest wielokrotnością 30 s (`check_window`), więc `end - window` leży na siatce;
       - `make_detector(detector).fit(rows)`; przy `ValueError` licznik +1 i WARNING `training %s failed, retrying in %d s: %s` (usługa, `STEP_SECONDS`, wyjątek), bez modelu;
       - przy sukcesie zapisz model, ustaw threshold i model_ready = 1, zaloguj INFO `model ready: %s, threshold %.4f from %d warm-up scores`;
     - `_score(service, features, now)`:
       - `scored = features.loc[features.index[-1] - history:]` (IsolationForest: ostatni krok, z-score: 30 min historii i krok), `score = float(model.score(scored).iloc[-1])`;
       - `flag = score > model.threshold` (NaN daje False); ustaw score, anomaly = `int(flag)`;
       - gdy `flag` i wcześniej `anomalous[service]` było False, wywołaj `_log_anomaly(service, model, scored, score, now)`; na końcu `anomalous[service] = flag`;
     - `_log_anomaly(service, model, scored, score, now)`:
       - `top = largest_zscores(model.zscores(scored).iloc[-1])`;
       - `events = [_event(e) for e in loki.query_range(events_query(service), now - EVENTS_LOOKBACK, now, EVENTS_LIMIT)]`; przy `LokiError` licznik +1, ERROR `loki query failed: %s` i `events = None`;
       - `logger.warning("anomaly detected: %s", service, extra={"fields": {"target": service, "detector": detector, "score": score, "threshold": model.threshold, "top_features": [{"feature": name, "value": float(scored.iloc[-1][name]), "z": float(z)} for name, z in top.items()], "events": events}})`.
   - `_event(entry: LogEntry) -> dict[str, object]`: linia z Alloy to dane zewnętrzne, więc zła linia nie może przerwać pętli ani zgubić analizy.
     - `json.loads(entry.line)`; przy `ValueError` albo wyniku innym niż słownik użyj `{"msg": entry.line}`;
     - wynik `{"ts": entry.timestamp.isoformat(), **{key: event.get(key) for key in EVENT_FIELDS}}`.
   - `serve(registry: CollectorRegistry, port: int = PORT) -> WSGIServer`:
     - aplikacja WSGI: `/metrics` → `make_wsgi_app(registry)`, `/healthz` → `200 OK`, `application/json`, `{"status": "ok"}`, inna ścieżka → `404 Not Found`;
     - serwer `wsgiref.simple_server.make_server("", port, app, ThreadingWSGIServer, handler_class=_QuietHandler)`, gdzie `_QuietHandler(WSGIRequestHandler)` nadpisuje `log_message` pustą metodą, bo sondy i scrape nie mogą pisać linii spoza JSON na stderr;
     - `serve_forever` w wątku `daemon=True`; funkcja zwraca serwer.
   - `main(environ: Mapping[str, str] | None = None) -> int`:
     - `env = os.environ if environ is None else environ`, potem `setup_logging(SERVICE_NAME)`;
     - `train_window(env)`: przy `ValueError` ERROR `TRAIN_WINDOW: <wyjątek>` i `return 2`;
     - `DETECTOR` spoza `DETECTORS`: ERROR `DETECTOR: expected one of isolation-forest, zscore, got '<wartość>'` i `return 2`;
     - `check_window(name, window)`: przy `ValueError` ERROR `TRAIN_WINDOW: <wyjątek>` i `return 2`;
     - potem `Metrics()`, `serve(...)`, `started = datetime.now(UTC)` i INFO `started: detector %s, TRAIN_WINDOW %ds, training at %s`;
     - `with PrometheusClient(url, timeout=PROMETHEUS_TIMEOUT_SECONDS) as prometheus, LokiClient(url, timeout=LOKI_TIMEOUT_SECONDS) as loki:` pętla `while True`: `tick = time.monotonic()`, `service.step(datetime.now(UTC))`, `time.sleep(max(0.0, STEP_SECONDS - (time.monotonic() - tick)))`;
     - inne wyjątki nie są łapane: to błąd programu, proces kończy się, a kubelet go restartuje;
     - na końcu modułu `if __name__ == "__main__": sys.exit(main())`.
5. Sprawdzenie: `uv run --locked pytest aiops` (wszystkie testy pakietu, w tym `test_score.py`) i `make lint`.

### Task 4: Obraz anomaly-detector (Dockerfile, CI, make images, overlay local)
**Commit:** feat(aiops): obraz anomaly-detector w CI, make images i overlayu local (T24)

**Files:**
- Create: `aiops/Dockerfile`
- Modify: `.github/workflows/images.yml`
- Modify: `Makefile`
- Modify: `deploy/overlays/local/kustomization.yaml`

1. `aiops/Dockerfile`: kopia `chaos/Dockerfile` z tymi samymi digestami `ghcr.io/astral-sh/uv:0.13.1@sha256:4a1f…` i `python:3.13.16-slim@sha256:cf50…`, z tym samym etapem końcowym (`apt-get upgrade`, usunięcie pip, `USER 10001:10001`). Różnice:
   - nagłówek: `# Kontekst to korzeń repozytorium (workspace uv): docker build -f aiops/Dockerfile .` i `# Obraz anomaly-detector (T24): python -m aiops.detector.`;
   - oba `uv sync` z `--package aiops`;
   - po pierwszym `uv sync` kopiuj tylko `COPY libs/observability libs/observability` i `COPY aiops/src aiops/src`. Notebooki (ok. 900 KB) nie trafiają do kontekstu etapu; `aiops/data` i `**/tests` wyklucza `.dockerignore`;
   - koniec: `EXPOSE 8080` i `CMD ["python", "-m", "aiops.detector"]`.
2. `.github/workflows/images.yml`: w `matrix.include` jobów `build` i `push` dopisz `- image: anomaly-detector` / `dockerfile: aiops/Dockerfile`; w jobie `sarif` `image: [frontend, orders, fault-runner, anomaly-detector]`.
3. `Makefile`, cel `images`: przed `kind load` dodaj `docker build --provenance=false -f aiops/Dockerfile -t $(IMAGE_REPO)/anomaly-detector:dev .`, a na koniec listy `kind load docker-image` dopisz `$(IMAGE_REPO)/anomaly-detector:dev`.
4. `deploy/overlays/local/kustomization.yaml`: w `images:` dopisz `- name: ghcr.io/l3x1cn/secure-k8s-aiops/anomaly-detector` z `newTag: dev`.
5. Sprawdzenie (z korzenia repozytorium):

```bash
IMAGE=ghcr.io/l3x1cn/secure-k8s-aiops/anomaly-detector:dev
docker build --provenance=false -f aiops/Dockerfile -t "$IMAGE" .
bash scripts/trivy.sh image anomaly-detector "$IMAGE"   # kod 0
docker run --rm --read-only --tmpfs /tmp -e TRAIN_WINDOW=9m "$IMAGE"; echo "kod $?"
# jedna linia JSON: "level": "ERROR", "service": "anomaly-detector",
# "msg": "TRAIN_WINDOW: 540s is shorter than 600s needed by zscore"; kod 2
docker run --rm --entrypoint ls "$IMAGE" /var/run/secrets/kubernetes.io/serviceaccount
# "No such file or directory" (obraz ma ls, test RBAC)
make manifests   # overlay buduje się z nowym wpisem images
```

   Test dymny HTTP: kontener z losowym portem hosta, sprzątany po własnym ID, z twardymi asercjami (kod różny od 0 = porażka):

```bash
bash -euo pipefail <<'EOF'
IMAGE=ghcr.io/l3x1cn/secure-k8s-aiops/anomaly-detector:dev
cid=$(docker run -d --read-only --tmpfs /tmp -p 127.0.0.1::8080 "$IMAGE")
trap 'docker rm -f "$cid" >/dev/null' EXIT
port=$(docker port "$cid" 8080/tcp | head -n1 | sed 's/.*://')
for _ in $(seq 1 30); do
  curl -fsS "http://127.0.0.1:$port/healthz" >/dev/null 2>&1 && break
  sleep 1
done
test "$(curl -fsS "http://127.0.0.1:$port/healthz")" = '{"status": "ok"}'
metrics=$(curl -fsS "http://127.0.0.1:$port/metrics")
for service in frontend orders; do
  grep -qx "aiops_model_ready{service=\"$service\"} 0.0" <<<"$metrics"
  grep -qx "aiops_anomaly{service=\"$service\"} 0.0" <<<"$metrics"
done
echo "smoke OK"
EOF
```

### Task 5: Manifesty detektora i alert AnomalyDetected
**Commit:** feat(deploy): Deployment anomaly-detector, ServiceMonitor i alert AnomalyDetected (T24)

**Files:**
- Create: `deploy/base/anomaly-detector/kustomization.yaml`
- Create: `deploy/base/anomaly-detector/deployment.yaml`
- Create: `deploy/base/anomaly-detector/service.yaml`
- Create: `deploy/base/anomaly-detector/servicemonitor.yaml`
- Create: `deploy/observability/ml-alert-rules.yaml`
- Modify: `deploy/base/kustomization.yaml`
- Modify: `deploy/observability/kustomization.yaml`
- Modify: `deploy/base/rbac/serviceaccounts.yaml`

1. `deploy/base/anomaly-detector/kustomization.yaml`: `namespace: aiops`, `resources: [deployment.yaml, service.yaml, servicemonitor.yaml]` (wzór `deploy/base/frontend/kustomization.yaml`).
2. `deploy/base/anomaly-detector/deployment.yaml`: wzór `deploy/base/frontend/deployment.yaml`, ta sama struktura i securityContext.
   - `metadata.name` i etykiety `app.kubernetes.io/name: anomaly-detector`, `app.kubernetes.io/part-of: secure-k8s-aiops` (Deployment i szablon poda), `replicas: 1`, domyślna strategia.
   - Komentarz nad `serviceAccountName`: „Własne konto bez uprawnień RBAC (T11); detektor rozmawia tylko z Prometheusem i Lokim, nie z API Kubernetesa, więc pod nie dostaje tokenu.” Pod ma `serviceAccountName: anomaly-detector` i `automountServiceAccountToken: false`, a pod-level securityContext jak frontend (`runAsNonRoot`, 10001/10001, `RuntimeDefault`).
   - Kontener `anomaly-detector`, obraz `ghcr.io/l3x1cn/secure-k8s-aiops/anomaly-detector` (komentarz „Tag ustawia overlay”), port `http` 8080.
   - `env`:
     - `DETECTOR: zscore` z komentarzem: `zscore` domyślnie (docs/detekcja.md), `isolation-forest` do porównań;
     - `TRAIN_WINDOW: 30m` z komentarzem: rozgrzewka od startu poda, najmniej 10m dla z-score i 5m dla IsolationForest, e2e w CI 10m (T28);
     - `PROMETHEUS_URL: http://prometheus-operated.monitoring.svc:9090`;
     - `LOKI_URL: http://loki.monitoring.svc:3100` z komentarzem: egress tylko do tych dwóch usług (`deploy/base/networkpolicies/aiops.yaml`).
   - Sondy jak frontend: readiness `/healthz` co 5 s, liveness `/healthz` co 10 s, `failureThreshold: 3`.
   - `resources`: requests `cpu: 50m`, `memory: 256Mi`; limits `cpu: 500m`, `memory: 512Mi`, z komentarzem „pandas i scikit-learn: ok. 220 MiB RSS”.
   - Kontener ma securityContext jak frontend i `/tmp` z `emptyDir` `sizeLimit: 16Mi`.
3. `deploy/base/anomaly-detector/service.yaml`: Service `anomaly-detector` z etykietami jak Deployment, selektor `app.kubernetes.io/name: anomaly-detector`, port `http` 8080 → `targetPort: http`.
4. `deploy/base/anomaly-detector/servicemonitor.yaml`: wzór `deploy/base/frontend/servicemonitor.yaml`, endpoint `port: http`, `path: /metrics`, `honorLabels: true`. Komentarz: „honorLabels: etykieta service metryk aiops_* (frontend, orders) przetrwa scrape; bez tego Prometheus przenosi ją do exported_service, a service dostaje nazwę Service. Metryki bez etykiety service (aiops_scoring_errors_total, up) mają service="anomaly-detector".”
5. `deploy/observability/ml-alert-rules.yaml`:

```yaml
# Alert ML (T24) z docs/architektura.md („Alerty”): AnomalyDetected z detektora anomaly-detector (aiops_anomaly).
# max by (service): jeden alert na usługę niezależnie od poda detektora (restart, rollout), więc alert ma tylko
# etykiety service, detector i severity. Sprawdzenie składni: make manifests (promtool check rules).
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: ml-anomaly
  labels:
    app.kubernetes.io/part-of: secure-k8s-aiops
spec:
  groups:
    - name: ml-anomaly
      interval: 30s
      rules:
        - alert: AnomalyDetected
          expr: max by (service) (aiops_anomaly) == 1
          for: 1m
          labels:
            detector: ml
            severity: warning
          annotations:
            summary: "{{ $labels.service }}: anomalia wykryta przez model ML"
            description: >-
              Detektor anomalii (anomaly-detector) ocenia ostatnie kroki usługi {{ $labels.service }} powyżej progu
              od co najmniej 1 min. Trzy cechy o największym |z| i ostatnie zdarzenia Warning są w logu detektora
              (dashboard AIOps, panel „Logi detektora”).
```

6. `deploy/base/kustomization.yaml`: po `- orders` dopisz `- anomaly-detector`. `deploy/observability/kustomization.yaml`: po `- alert-rules.yaml` dopisz `- ml-alert-rules.yaml`, a w komentarzu nagłówka „reguły alertów i Mailpit T19” zmień na „reguły alertów i Mailpit T19, alert ML T24”.
7. `deploy/base/rbac/serviceaccounts.yaml`: usuń linię 4 (`# anomaly-detector (T24) ma konto przed swoim Deploymentem.`). Konto bez zmian.
8. Sprawdzenie: `make manifests` (kubeconform i promtool, w tym `monitoring-ml-anomaly`) i `make trivy-config` (kod 0). Wynik overlayu po rodzaju, namespace i nazwie:

```bash
B="kustomize build deploy/overlays/local"
$B | yq -o=json -I=0 'select(.kind == "Deployment" and .metadata.name == "anomaly-detector") | [.metadata.namespace, .spec.template.spec.containers[0].name, .spec.template.spec.containers[0].image, .spec.template.spec.containers[0].imagePullPolicy]'
# ["aiops","anomaly-detector","ghcr.io/l3x1cn/secure-k8s-aiops/anomaly-detector:dev","IfNotPresent"]
$B | yq -o=json -I=0 'select(.kind == "ServiceMonitor" and .metadata.name == "anomaly-detector") | [.metadata.namespace, .spec.endpoints[0].honorLabels]'
# ["aiops",true]
$B | yq -o=json -I=0 'select(.kind == "PrometheusRule" and .metadata.name == "ml-anomaly") | [.metadata.namespace, .spec.groups[0].rules[0].alert]'
# ["monitoring","AnomalyDetected"]
```

### Task 6: Testy na klastrze: detektor, RBAC i przepływy
**Commit:** test: detektor anomalii, jego konto i przepływy sieciowe na klastrze (T24)

**Files:**
- Create: `tests/observability/test_anomaly_detector.py`
- Modify: `tests/security/test_rbac.py`
- Modify: `tests/security/test_network_policies.py`

Testy wymagają klastra z wdrożonym detektorem (Task 7). Uruchamia je sekcja Verification; w tym Tasku tylko lint i zbieranie testów.

1. `tests/security/test_rbac.py`: do `DEPLOYED_WORKLOADS` dopisz `("aiops", "anomaly-detector")`, a komentarz nad zbiorem zmień na `# Wdrożone workloady.`.
2. `tests/security/test_network_policies.py`:
   - komentarz w linii 3: „python w frontend, orders, fault-runner, locust i anomaly-detector, curl w intruder”;
   - stałe: `ANOMALY_DETECTOR = ("aiops", "anomaly-detector")`, `PROMETHEUS_URL = "http://prometheus-operated.monitoring.svc:9090"`, `LOKI_URL = "http://loki.monitoring.svc:3100"`, `GRAFANA = ("kube-prometheus-stack-grafana.monitoring.svc", 80)`;
   - `ALLOWED`: `pytest.param(ANOMALY_DETECTOR, "GET", f"{PROMETHEUS_URL}/-/ready", "", "200", id="anomaly-detector->prometheus")` i `pytest.param(ANOMALY_DETECTOR, "GET", f"{LOKI_URL}/ready", "", "200", id="anomaly-detector->loki")`;
   - `INTERNET_SOURCES`: `pytest.param(ANOMALY_DETECTOR, id="anomaly-detector->internet")`;
   - fixtura `cluster`: `ANOMALY_DETECTOR` w krotce Deploymentów, na które czeka `kubectl wait`;
   - nowy test po `test_locust_to_orders_is_denied`:

```python
def test_anomaly_detector_to_grafana_is_denied():
    # monitoring nie ma polityk ingress (ryzyko R1), więc odrzucenie dowodzi polityki
    # anomaly-detector-egress: detektor łączy się tylko z Prometheusem i Lokim (T24).
    assert tcp_connect(ANOMALY_DETECTOR, *GRAFANA) == "timeout"
```

   - Bez `shop/default-deny` nowe testy dalej przechodzą (polityki aiops), więc `EXPECTED_FAILED` w `tests/security/mutation_check.sh` się nie zmienia.
3. `tests/observability/test_anomaly_detector.py` (marker `observability`; struktura jak `tests/observability/test_traffic.py`: `kubectl`, zapytania przez `PROMETHEUS_PROXY`, `KUBE_CONTEXT`):
   - nagłówek: „Detektor anomalii (T24) na działającym klastrze: cel Prometheusa, etykieta service metryk aiops_* (honorLabels w ServiceMonitorze) i gotowość modelu po rozgrzewce (docs/architektura.md, „Detektor (T24)”). Rozgrzewka trwa TRAIN_WINDOW od startu kontenera; przy młodszym kontenerze test gotowości jest pomijany, jak test_traffic.py przy młodym Locuście.” Na końcu polecenie uruchomienia i opis kontekstu, jak w innych plikach;
   - stałe:
     - `SERVICES = {"frontend", "orders"}`;
     - `LABELLED_METRICS = ["aiops_anomaly_score", "aiops_anomaly_threshold", "aiops_anomaly", "aiops_model_ready"]`;
     - `READY_MARGIN_SECONDS = 120` (krok pętli 30 s, scrape 15 s, zapas);
     - `SCRAPE_WAIT_SECONDS = 90`;
   - `detector_container() -> tuple[float, float]`: jedyny działający pod bez `deletionTimestamp` z `-n aiops -l app.kubernetes.io/name=anomaly-detector --field-selector=status.phase=Running`. Zwraca `startedAt` kontenera `anomaly-detector` jako czas unix oraz długość rozgrzewki w sekundach: `aiops.model.parse_window(env TRAIN_WINDOW kontenera albo DEFAULT_TRAIN_WINDOW).total_seconds()`;
   - fixtura modułu `cluster` (autouse) wykonuje kolejno:
     - sprawdza kubectl i `/readyz`, jak w innych plikach;
     - `kubectl wait -n aiops --for=condition=Available deployment/anomaly-detector --timeout=60s`;
     - co 5 s, najwyżej `SCRAPE_WAIT_SECONDS`, czeka na `up{namespace="aiops", job="anomaly-detector"}` = 1; inaczej `pytest.fail` z ostatnim wynikiem;
   - `test_metrics_keep_service_label`: dla każdej metryki z `LABELLED_METRICS` zbiór etykiet `service` jej serii = `SERVICES` i żadna seria nie ma `exported_service`;
   - `test_model_is_ready_after_warmup`: `started, window_seconds = detector_container()`, `ready_at = started + window_seconds + READY_MARGIN_SECONDS`. Gdy `time.time() < ready_at`, `pytest.skip(f"rozgrzewka detektora trwa do {datetime.fromtimestamp(ready_at, UTC):%H:%M:%S} UTC")`. Inaczej `max by (service) (aiops_model_ready)` = `{"frontend": 1.0, "orders": 1.0}`, a `max by (service) (aiops_anomaly_threshold)` ma skończone wartości dla obu usług.
4. Sprawdzenie: `make lint` i `uv run --locked pytest --collect-only -q tests/observability/test_anomaly_detector.py tests/security/test_rbac.py tests/security/test_network_policies.py`; zbieranie bez błędów, z nowymi identyfikatorami `[anomaly-detector->…]`.

### Task 7: Wdrożenie, dowód S1, zrzut AIOps i kontrakt w dokumentacji
**Commit:** docs: kontrakt detektora, wynik S1 w klastrze i zrzut AIOps (T24)

**Files:**
- Modify: `docs/architektura.md`
- Modify: `docs/detekcja.md`
- Modify: `docs/bezpieczenstwo.md`
- Modify: `README.md`
- Modify: `docs/img/grafana-aiops.png`

Polecenia z korzenia repozytorium w jednej powłoce, narzędzia z mise (`mise exec --` przed `uv run`, jeśli mise nie jest aktywne).

0. **Kontekst przed jakimkolwiek zapisem w klastrze:**

```bash
export KUBE_CONTEXT=kind-secure-k8s-aiops
K="kubectl --context $KUBE_CONTEXT"
mise exec -- kind get clusters | grep -qx secure-k8s-aiops || make up   # brak klastra: utwórz i wdróż od zera
$K config view --minify -o jsonpath='{.clusters[0].cluster.server}'; echo   # https://127.0.0.1:<port>
$K get nodes -o name   # dokładnie node/secure-k8s-aiops-control-plane, …-worker, …-worker2
q() {
  $K get --raw "/api/v1/namespaces/monitoring/services/prometheus-operated:9090/proxy/api/v1/query?query=$(uv run --locked python -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$1")" \
    | uv run --locked python -c 'import json, sys; print([(s["metric"], s["value"][1]) for s in json.load(sys.stdin)["data"]["result"]])'
}
```

   Adres serwera spoza `127.0.0.1` albo inne węzły oznaczają, że kontekst nie wskazuje lokalnego klastra kind projektu. Wtedy zatrzymaj Task bez zapisów (`make`, `chaos/run.py`, `rollout`) i zgłoś rozbieżność.
1. **Wdrożenie:**
   - `make images deploy`, kod 0 (po `make up` z kroku 0 też, bo jest idempotentne);
   - zawsze potem `$K -n aiops rollout restart deployment/anomaly-detector` i `$K -n aiops rollout status deployment/anomaly-detector --timeout=5m`. Ten sam tag `:dev` przy niezmienionym szablonie poda nie restartuje istniejącego detektora, więc bez tego po poprawce kodu działałby stary obraz;
   - `$K -n aiops get pods -l app.kubernetes.io/name=anomaly-detector --field-selector=status.phase=Running -o jsonpath='{range .items[*]}{.metadata.name} {.status.containerStatuses[0].state.running.startedAt}{"\n"}{end}'` pokazuje jeden pod (stary kończy się w kilka sekund). Jego `startedAt` to początek rozgrzewki.
2. **Rozgrzewka:**
   - `$K -n aiops logs deploy/anomaly-detector | head -3` pokazuje linię INFO `started: detector zscore, TRAIN_WINDOW 1800s, training at …`;
   - po ok. 31 min od `startedAt` `q 'max by (service) (aiops_model_ready)'` zwraca 1 dla frontend i orders, a w logu są dwie linie `model ready: …`;
   - wcześniej `aiops_model_ready` = 0, co jest pierwszą połową kryterium 1.
3. **Warunek przed S1:**
   - `q 'max by (service) (aiops_anomaly)'` zwraca orders = 0;
   - `q 'max_over_time(ALERTS{alertname="AnomalyDetected", service="orders"}[30m])'` zwraca `[]`;
   - inaczej odczekaj 5 min i sprawdź znowu. 30-minutowa historia z-score i grupa Alertmanagera (`group_interval` 5 min) nie mogą pamiętać poprzedniej anomalii orders. Alert, który zaczął się w minucie przerwy przed S1, odrzuca skrypt dowodu z kroku 5.
4. **S1:** każda próba dostaje nowy identyfikator, a poprzednie przebiegi zostają w `reports/runs/`:

```bash
RUN_ID="t24-s1-$(date -u +%Y%m%dT%H%M%SZ)"
uv run --locked python chaos/run.py --scenarios S1 --gap 1m --run-id "$RUN_ID"   # kod 0, ok. 6 min
echo "$RUN_ID"
```

   Kroki 5–10 i sekcja Verification używają tego `RUN_ID`. Po końcu przebiegu odczekaj 4 min.
5. **Dowód kryterium 2.** Utwórz skrypt jednorazowy poza repozytorium `/tmp/t24-dowod.py`:

```python
# Dowód kryterium 2 T24 (skrypt jednorazowy, poza repozytorium): jeden incydent AnomalyDetected dla orders
# po S1 przebiegu reports/runs/<RUN_ID>: początek (pending) i firing alertu z Prometheusa, pierwsza linia
# analizy orders przed firing i e-mail z Mailpit po firing. Kod 1: kryterium niespełnione albo brak powiązania.
# Uruchomienie: uv run --locked python /tmp/t24-dowod.py "$RUN_ID" (kontekst ze zmiennej KUBE_CONTEXT).
import json
import os
import subprocess
import sys
import urllib.parse
from datetime import datetime, timedelta

LIMIT_SECONDS = 180
# group_wait 30 s i wysyłka: e-mail tego incydentu przychodzi najpóźniej tyle po firing.
MAIL_AFTER_FIRING_SECONDS = 90
FEATURE = "cpu_usage_ratio_of_limit"
PROXY = "/api/v1/namespaces/monitoring/services"
run = sys.argv[1]
context = os.environ["KUBE_CONTEXT"]
labels = [json.loads(line) for line in open(f"reports/runs/{run}/labels.jsonl")]
label = next(item for item in labels if item["scenario"] == "S1")
start = datetime.fromisoformat(label["start"])
end = datetime.fromisoformat(label["end"]) + timedelta(minutes=5)
s1 = start.timestamp()


def get(path: str, **params: object) -> dict:
    url = f"{PROXY}/{path}?{urllib.parse.urlencode(params)}"
    command = ["kubectl", "--context", context, "get", "--raw", url]
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def samples(expr: str) -> list[tuple[float, float]]:
    """Próbki co 5 s z [start S1 − 5 min, koniec S1 + 5 min]: (czas unix, wartość)."""
    body = get(
        "prometheus-operated:9090/proxy/api/v1/query_range",
        query=expr,
        start=s1 - 300,
        end=end.timestamp(),
        step=5,
    )
    return [
        (float(t), float(v)) for s in body["data"]["result"] for t, v in s["values"]
    ]


def iso(moment: float) -> str:
    return datetime.fromtimestamp(moment, start.tzinfo).isoformat()


problems: list[str] = []
report: dict[str, object] = {"run": run, "s1_start": label["start"]}
# ALERTS_FOR_STATE: wartość próbki to początek aktywności (pending) alertu z `for`.
active = samples('ALERTS_FOR_STATE{alertname="AnomalyDetected", service="orders"}')
firing = samples(
    'ALERTS{alertname="AnomalyDetected", service="orders", alertstate="firing"}'
)
if any(value < s1 for _, value in active):
    problems.append("alert AnomalyDetected orders aktywny już przed startem S1")
pending_at = min((value for _, value in active if value >= s1), default=None)
firing_at = None
if pending_at is not None:
    firing_at = min((t for t, _ in firing if t >= pending_at), default=None)
if firing_at is None:
    problems.append("brak firing AnomalyDetected orders po starcie S1")
else:
    report |= {"pending_at": iso(pending_at), "firing_at": iso(firing_at)}
    result = get(
        "loki:3100/proxy/loki/api/v1/query_range",
        query='{namespace="aiops", container="anomaly-detector"} | json | target="orders"',
        start=int(s1) * 10**9,
        end=int(firing_at) * 10**9,
        limit=20,
        direction="forward",
    )["data"]["result"]
    entries = sorted((v for s in result for v in s["values"]), key=lambda v: int(v[0]))
    if entries:
        analysis = json.loads(entries[0][1])
        features = [item["feature"] for item in analysis["top_features"]]
        report |= {"analysis": analysis, "top_features": features}
        if FEATURE not in features:
            problems.append(f"{FEATURE} poza top_features: {features}")
    else:
        problems.append("brak linii analizy orders między startem S1 a firing")
    messages = get(
        "mailpit:8025/proxy/api/v1/search", query="subject:AnomalyDetected", limit=100
    )["messages"]
    mails = sorted(
        (
            message
            for message in messages
            if " AnomalyDetected orders " in message["Subject"]
            and firing_at
            <= datetime.fromisoformat(message["Created"]).timestamp()
            <= firing_at + MAIL_AFTER_FIRING_SECONDS
        ),
        key=lambda message: message["Created"],
    )
    if mails:
        created = datetime.fromisoformat(mails[0]["Created"]).timestamp()
        delay = created - s1
        report |= {
            "email_subject": mails[0]["Subject"],
            "email_created": mails[0]["Created"],
            "email_delay_seconds": delay,
            "breakdown_seconds": {
                "pending": pending_at - s1,
                "firing": firing_at - s1,
                "email": delay,
            },
        }
        if delay > LIMIT_SECONDS:
            problems.append(f"e-mail po {delay:.1f} s > {LIMIT_SECONDS} s")
    else:
        problems.append("brak e-maila AnomalyDetected orders po firing tego incydentu")
report["problems"] = problems
print(json.dumps(report, indent=2, ensure_ascii=False))
sys.exit(1 if problems else 0)
```

   Uruchom: `set -o pipefail; uv run --locked python /tmp/t24-dowod.py "$RUN_ID" | tee "reports/$RUN_ID-dowod.json"`. Kod 0 oznacza jeden powiązany incydent:
   - alert nieaktywny przed startem S1, `pending_at` ≥ start S1, a `firing_at` po nim;
   - pierwsza linia analizy orders między startem S1 a `firing_at`, z `cpu_usage_ratio_of_limit` w `top_features`;
   - e-mail `[FIRING:1] AnomalyDetected orders (ml monitoring/kube-prometheus-stack-prometheus warning)` do 90 s po `firing_at`, z `email_delay_seconds` ≤ 180 bez zaokrąglenia.

   Kod 1 to niespełnione kryterium albo przebieg bez powiązanego incydentu: postępuj według „Assumptions & contingencies” i nie przechodź do kroku 6.
6. **Zrzut AIOps** (procedura z T22, tylko dashboard `aiops`):

```bash
RANGE=$(uv run --locked python - "$RUN_ID" <<'EOF'
import datetime
import json
import pathlib
import sys

lines = pathlib.Path("reports/runs", sys.argv[1], "labels.jsonl").read_text().splitlines()
label = next(item for item in map(json.loads, lines) if item["scenario"] == "S1")


def ms(iso: str, shift: int) -> int:
    return int((datetime.datetime.fromisoformat(iso).timestamp() + shift) * 1000)


start, end = ms(label["start"], -600), ms(label["end"], 240)
print(f"from={start}&to={end}")
EOF
)
echo "$RANGE"   # from=<ms>&to=<ms>
```

   - skrypt jednorazowy `/tmp/t24-zrzut.py`: kopia skryptu z `docs/plans/2026-12-04-t22-dashboardy-grafana.md:1198-1226` z pętlą tylko po `("aiops",)`, viewport 1600×1150, `wait_for_timeout(8000)`, zapis `docs/img/grafana-aiops.png`;
   - uruchomienie: `GRAFANA_PASSWORD="$(make -s grafana-password)" uv run --no-project --with playwright python /tmp/t24-zrzut.py "$RANGE"`. Hasło nie trafia do plików ani na ekran;
   - otwórz PNG (`read`) i sprawdź:
     - jeden czerwony region S1;
     - „Wynik anomalii: orders”: wynik nad linią progu w regionie;
     - „Stan aiops_anomaly”: orders = 1 w regionie;
     - „Model gotowy”: 1 dla obu usług;
     - „Alerty w czasie”: pasek `AnomalyDetected · orders`;
     - „Logi detektora”: linia `anomaly detected: orders`;
     - żaden panel nie ma ikony błędu, w kadrze nie ma hasła ani okna dialogowego. Przy oknie dialogowym przed zrzutem `page.keyboard.press("Escape")`.
   - Na końcu `rm /tmp/t24-zrzut.py`. `/tmp/t24-dowod.py` zostaje do sekcji Verification; dowód jest w `reports/$RUN_ID-dowod.json` (poza git).
7. **`docs/architektura.md`** (numery linii z `7c6900f`):
   - Linia 7 i diagram:
     - „Stan na 6.12.2026 (`main` po T23, T24 w PR).”, bez zdania o węzłach z przerywaną ramką;
     - w bloku mermaid usuń `classDef planned …` i `class det,feat planned`;
     - etykieta `det["anomaly-detector (z-score / IsolationForest, T24)"]`.
   - Linia 75: `anomaly-detector (pandas, scikit-learn)`.
   - Tabela „Obrazy”: wiersz `| anomaly-detector | `aiops/Dockerfile` | T24 |`; w linii 112 „Nowy obraz (np. anomaly-detector w T24)” zmień na „Nowy obraz”.
   - Linie 224–225 (test przepływów): dozwolone dopisz „anomaly-detector → Prometheus (`/-/ready`), anomaly-detector → Loki (`/ready`)”, odrzucane „anomaly-detector → Grafana (monitoring bez polityk ingress, odrzuca polityka egress detektora), anomaly-detector → internet”.
   - Linia 242 (logi): „Pola spoza kontraktu dodaje `extra={"fields": {...}}` (log analizy detektora, T24); klucze kontraktu, także `exc`, są zarezerwowane.”
   - Linia 269 („Cechy ML (T20)”): klient Prometheusa zgłasza `PrometheusError` także dla odpowiedzi „success” o złej strukturze.
   - Sekcja „Detektor (T24)” (od linii 293): nad tabelą metryk punkty kontraktu:
     - Deployment, Service i ServiceMonitor (`honorLabels: true`), port 8080 z `/metrics` i `/healthz`, obraz;
     - zmienne `DETECTOR` (`zscore`, `isolation-forest`), `TRAIN_WINDOW`, `PROMETHEUS_URL`, `LOKI_URL` z wartościami z Deploymentu; `TRAIN_WINDOW` to wielokrotność 30 s, najmniej 5m (IsolationForest) albo 10m (z-score); zła wartość `DETECTOR` albo `TRAIN_WINDOW` daje ERROR i kod 2;
     - rozgrzewka od startu procesu, pierwszy trening `TRAIN_WINDOW` po starcie na [teraz − `TRAIN_WINDOW`, teraz); nieudany trening usługi (za mało danych, błąd Prometheusa) powtarza się co 30 s na przesuniętym oknie; przy 10m z-score nie ma zapasu, więc każdy krok bez cech w rozgrzewce opóźnia trening; restart oznacza nową rozgrzewkę; IsolationForest bez douczania;
     - jedno pobranie cech co 30 s: z-score z [teraz − 30 min, teraz], IsolationForest tylko ostatni krok, a w kroku treningu dłuższe z okien; `±inf` liczy się jak brak ewaluacji; wynik ostatniego kroku, a jego brak daje score NaN i anomaly 0;
     - limity czasu zapytań: Prometheus 1,5 s na zapytanie, Loki 5 s; nieudane pobranie zeruje flagi, więc flaga jednego kroku nie spełni `for: 1m`;
     - wartości startowe metryk; `aiops_scoring_errors_total` rośnie przy nieudanym pobraniu cech albo zdarzeń i nieudanym treningu usługi;
     - log analizy:
       - pola i zapytanie Lokiego (10 min, 5 zdarzeń); niepoprawna linia zdarzenia trafia do `msg`;
       - zapytanie Grafany `{namespace="aiops", container="anomaly-detector"} | json | target="orders"`;
       - przykład: `analysis` z `reports/$RUN_ID-dowod.json` bez zmian treści; S1 nie musi dać zdarzeń Warning, więc `events` może być `[]`, a ewentualny dodatkowy przykład zdarzenia oznacz jako ilustracyjny;
     - testy: `aiops/tests/test_detector.py` i `test_loki.py` (`make unit`), `tests/observability/test_anomaly_detector.py` (klaster).
   - „Alerty”:
     - w tabeli warunek `AnomalyDetected` = `max by (service) (aiops_anomaly) == 1`;
     - po akapicie o `rules-baseline`: „Alert ML jest w PrometheusRule `ml-anomaly` (`deploy/observability/ml-alert-rules.yaml`, T24, krok 30 s); `max by (service)` daje jeden alert na usługę niezależnie od poda detektora.”;
     - w akapicie o czasie e-maila (linia 327):
       - ścieżka ML: scrape cAdvisora i reguły `service:*`, pętla detektora (0–30 s), scrape detektora (0–15 s), ewaluacja alertu (0–30 s), `for: 1m`, `group_wait: 30s`;
       - pomiar: `breakdown_seconds` z dowodu (przebieg `$RUN_ID`) i e-mail po `email_delay_seconds` s;
       - kryterium 3 min to pomiar jednego przebiegu (średnio ok. 145 s, rzadko ponad 180 s), przy gotowym modelu i bez alertu tej usługi przed S1.
   - „Dashboardy”, linie 346 i 351–357:
     - „Panele `aiops_*` mają dane od startu detektora (T24); wynik i próg pojawiają się po rozgrzewce”;
     - zdanie, że zrzut AIOps pochodzi z przebiegu `chaos/run.py --scenarios S1 --gap 1m` (T24);
     - podpis `![Dashboard AIOps: S1 w orders — wynik ponad progiem, AnomalyDetected i log analizy detektora](img/grafana-aiops.png)`.
   - Linia 449: `aiops/  # pakiet aiops: cechy, model, detektor (aiops/Dockerfile, obraz anomaly-detector), ewaluacja (T20–T25, T30); …`.
8. **`docs/detekcja.md`:**
   - w „Decyzja” nowy punkt **Detektor w klastrze (T24)**: `DETECTOR=zscore` w Deploymencie, `isolation-forest` przez zmienną, uczony raz; uzasadnienie: kryterium T24 i wyniki T23;
   - linia 74: zamiast „T24 powinien okresowo uczyć…” napisz, że T24 nie douczania IsolationForest, bo w klastrze domyślnie działa z-score z 30-minutową historią;
   - linia 143: „T24 wybrał kroczący z-score (sekcja „Decyzja”)”;
   - linia 149: „detektor (T24) pobiera co 30 s cechy z ostatnich 30 min”;
   - nowa sekcja `## Wynik w klastrze (T24)` przed „Ryzyka dla innych zadań”:
     - przebieg `$RUN_ID`, `breakdown_seconds` i opóźnienie e-maila;
     - pierwsza linia analizy (cechy, `score` i `threshold`);
     - każda nieudana wcześniejsza próba z identyfikatorem i przyczyną z rozbicia;
     - kolejny S1 dla z-score wymaga ≥ 30 min przerwy, bo historia zawiera poprzedni.
9. **`docs/bezpieczenstwo.md`**, wiersz Z1 (linia 80): dopisz `::test_anomaly_detector_to_grafana_is_denied` (egress detektora tylko do Prometheusa i Lokiego).
10. **`README.md`:**
    - linia 79 (testy na klastrze): dopisz „detektor (T24): etykieta `service` metryk `aiops_*`, model gotowy po rozgrzewce (pomijany przez `TRAIN_WINDOW` + 2 min od startu detektora)”;
    - linia 92: `deploy/base/{frontend,orders,fault-runner,locust,intruder,anomaly-detector}`;
    - „Alerty (Mailpit)”: „alert ML `AnomalyDetected` w `deploy/observability/ml-alert-rules.yaml`” i przykład `# AnomalyDetected: S1 po rozgrzewce detektora (30 min od startu poda); e-mail po ok. 2–3 min` z `uv run --locked python chaos/run.py --scenarios S1 --gap 1m`;
    - nowa podsekcja `### Detektor anomalii (anomaly-detector)` po „Dane i cechy (aiops)”: co robi (co 30 s, rozgrzewka 30 min od startu poda, `DETECTOR`), `kubectl -n aiops logs deploy/anomaly-detector`, zapytanie Lokiego z kroku 7 i odsyłacz do `docs/architektura.md#kontrakt-metryk-i-logów`.
11. Sprawdzenie: `make lint` (ruff sprawdza bloki Markdown), `git status --short` pokazuje tylko pliki z listy Tasku.

## Critical files & anchors

- `aiops/src/aiops/model.py:129-131,183-251`: `warmup`, `RollingZScoreDetector` (60 kroków historii, więc pobranie 30 min), `make_detector`; nowe `largest_zscores`.
- `aiops/src/aiops/features.py:49-79`: `fetch_features` z siatką do `end` włącznie (ostatni wiersz = `now` przy zakresie będącym wielokrotnością 30 s) i NaN poza `http_*`.
- `libs/observability/src/observability/__init__.py:45-66`: `JsonFormatter` i `setup_logging`; log analizy przechodzi przez `extra={"fields": ...}`.
- `deploy/observability/dashboards/aiops.json`: odbiorca metryk (`service` ∈ {frontend, orders}, `max`/`max by (service)`) i logów (`container="anomaly-detector"`).
- `tests/security/mutation_check.sh:27-31`: `EXPECTED_FAILED`; nowe testy przepływów muszą przechodzić bez `shop/default-deny`.

## Verification

Prerekwizyt: klaster po Tasku 7 (obrazy i manifesty T24 wdrożone, detektor po rozgrzewce, udany przebieg w `reports/runs/`, `/tmp/t24-dowod.py` z Tasku 7), narzędzia z mise w PATH, polecenia z korzenia repozytorium w jednej powłoce z:

```bash
export KUBE_CONTEXT=kind-secure-k8s-aiops
K="kubectl --context $KUBE_CONTEXT"
RUN_ID=$(ls -1 reports/runs | grep '^t24-s1-' | sort | tail -n1)   # ostatnia próba z Tasku 7
$K config view --minify -o jsonpath='{.clusters[0].cluster.server}'; echo   # https://127.0.0.1:<port>
$K get nodes -o name   # trzy węzły secure-k8s-aiops-*; inaczej stop przed krokami 4–9
```

1. `make lint` daje kod 0. `make unit` przechodzi i obejmuje nowe `aiops/tests/test_detector.py`, `aiops/tests/test_loki.py`, nowe parametry `aiops/tests/test_export.py` i dwa nowe testy `libs/observability/tests/test_observability.py`.
2. `make manifests` daje „Wszystkie overlaye poprawne (1).”, a lista promtool zawiera `monitoring-ml-anomaly`. `make trivy-config` daje kod 0.
3. Bramka obrazu: `bash scripts/trivy.sh image anomaly-detector ghcr.io/l3x1cn/secure-k8s-aiops/anomaly-detector:dev` daje kod 0.
4. Nowe zachowanie na klastrze:
   - `$K -n aiops exec deploy/anomaly-detector -- python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/metrics').read().decode())" | grep -E '^aiops_'` pokazuje `aiops_anomaly_score`, `aiops_anomaly_threshold` (skończony), `aiops_anomaly`, `aiops_model_ready` (1.0) dla frontend i orders oraz `aiops_scoring_errors_total`;
   - `$K -n aiops exec deploy/anomaly-detector -- ls /var/run/secrets/kubernetes.io/serviceaccount` daje „No such file or directory”.
5. `make test-security` przechodzi. Raport `reports/junit-security.xml` zawiera:
   - zaliczone `test_allowed_flow[anomaly-detector->prometheus]`, `test_allowed_flow[anomaly-detector->loki]` i `test_anomaly_detector_to_grafana_is_denied`;
   - `test_egress_to_internet_is_denied[anomaly-detector->internet]` (pominięty tylko bez internetu w klastrze);
   - `test_own_deployments_use_their_service_account`, `test_own_pods_have_no_service_account_token` i `test_own_containers_are_hardened` z podem detektora.
6. Test mutacyjny, tylko na lokalnym klastrze z prerekwizytu:
   - najpierw `kustomize build deploy/overlays/local | yq 'select(.kind == "NetworkPolicy" and .metadata.namespace == "shop" and .metadata.name == "default-deny")' | $K diff -f -` daje kod 0, czyli żywa polityka jest równa manifestowi, z którego skrypt ją przywraca;
   - potem `bash tests/security/mutation_check.sh` daje kod 0, czyli bez `shop/default-deny` padają dokładnie dwa oczekiwane testy.
7. Kryterium 1: `uv run --locked pytest tests/observability/test_anomaly_detector.py -rs` daje 2 passed, 0 skipped (≥ `TRAIN_WINDOW` + 2 min od startu kontenera).
8. `uv run --locked pytest tests/observability/test_dashboards.py` przechodzi. To kontrola braku błędów zapytań paneli, także AIOps; dane paneli AIOps dowodzą krok 4, krok 9 i zrzut z Tasku 7.
9. Kryterium 2: `set -o pipefail; uv run --locked python /tmp/t24-dowod.py "$RUN_ID"` daje kod 0: jeden incydent powiązany z S1, e-mail `AnomalyDetected orders` ≤ 180 s od startu S1, `cpu_usage_ratio_of_limit` w `top_features` linii analizy sprzed firing. Skrypt usunięty przed tym krokiem odtwórz z treści Tasku 7 (krok 5); po tym kroku `rm /tmp/t24-dowod.py`. Nowego S1 nie uruchamiaj w ciągu 30 min od poprzedniego.

## Assumptions & contingencies

- **Wybór, rozgrzewka i kryterium czasu:** decyzje właściciela z sekcji Context. Kryterium 3 min jest pomiarem jednego przebiegu, nie gwarancją najgorszej fazy, więc kolejna próba po diagnozie jest dopuszczalna.
- **Odstępstwa od tekstu issue i tabeli „Alerty”:**
  - cechy: z-score z ostatnich 30 min zamiast 5, IsolationForest tylko ostatni krok;
  - warunek alertu `max by (service) (aiops_anomaly) == 1` zamiast `aiops_anomaly == 1` (jeden alert na usługę przy rolloucie);
  - log analizy przy przejściu flagi 0 → 1, nie na początku alertu `for: 1m`; zdarzenia z ostatnich 10 min, najwyżej 5;
  - `±inf` w cechach liczy się jak brak ewaluacji, więc osobny błąd oceny nie występuje, a `aiops_scoring_errors_total` liczy błędy pobierania i treningu.

  Kontrakt w Tasku 7 zapisuje te wybory.
- **Bramka Trivy na zależnościach Pythona w obrazie** (np. pyarrow, scipy): przy podatności HIGH/CRITICAL z poprawką podbij pakiet w Tasku 4 (`uv lock --upgrade-package <pakiet>`, zmiana `uv.lock` w tym samym commicie) i powtórz `make unit`. Podatność bez poprawki nie blokuje (`--ignore-unfixed`).
- **S1: kod 1 skryptu dowodu** (e-mail później niż 180 s, brak e-maila, logu albo powiązanego incydentu):
  1. Rozbicie z raportu (`breakdown_seconds`, `pending_at`, `firing_at`, czas linii analizy) wskazuje przyczynę:
     - alert aktywny przed S1 albo e-mail poza oknem po firing: niespełniony warunek z kroku 3 Tasku 7 (istniejąca grupa Alertmanagera);
     - brak linii analizy albo pierwsza flaga później niż 90 s po starcie S1: problem detektora. Sprawdź log (`model ready`, błędy) i `aiops_scoring_errors_total`, popraw kod w Tasku 3 z testem przypadku, wdróż według kroku 1 Tasku 7 i odczekaj rozgrzewkę;
     - wszystkie etapy w swoich zakresach, a suma ponad 180 s: niekorzystne fazy pętli, scrape'u i ewaluacji.
  2. Odczekaj ≥ 35 min od końca okna S1 i powtórz kroki 3–6 Tasku 7. Krok 4 nadaje nowy `RUN_ID`, a poprzedni przebieg zostaje i trafia do `docs/detekcja.md` z przyczyną.
  3. Trzy kolejne próby z kodem 1 przy spełnionym warunku z kroku 3 oznaczają przyczynę systematyczną. Przerwij dostarczanie i przekaż właścicielowi raporty prób. Zmiana kryterium albo parametrów kontraktu (`for`, `group_wait`, kroki pętli, scrape'u i reguł) wymaga jego decyzji.
- **Klaster:** brak klastra `secure-k8s-aiops` w `kind get clusters` oznacza `make up` (krok 0 Tasku 7). Kontekst wskazujący inny serwer niż `127.0.0.1` albo inne węzły oznacza stop bez zapisów. `chaos/run.py` i `mutation_check.sh` zawsze z `KUBE_CONTEXT=kind-secure-k8s-aiops`.
- **Po scaleniu:**
  - pierwsza publikacja z `main` tworzy prywatny pakiet `secure-k8s-aiops/anomaly-detector`; właściciel przełącza go w UI na publiczny (Package settings → Danger Zone → Change visibility);
  - komentarz w #24 z `reports/$RUN_ID-dowod.json` (temat, rozbicie opóźnień, linia analizy) i zrzutem;
  - komentarze w #27 i #28:
    - S1 dopiero ≥ 30 min po poprzedniej anomalii orders, bez alertu `AnomalyDetected` orders przed startem;
    - czas e-maila średnio ok. 145 s, a 180 s to próg pojedynczego pomiaru, nie gwarancja;
    - e2e ustawia `TRAIN_WINDOW` kontenera `anomaly-detector` w aiops; 10m to minimum z-score bez zapasu, więc luka cech na starcie klastra w CI opóźnia trening o kolejne kroki;
    - gotowość sprawdza `tests/observability/test_anomaly_detector.py`.

## Open review findings

Plan Review (openai-codex/gpt-6.2-sol, round 3 of 3) still found blockers in its last round. These findings remain open: decide on them when you approve the plan. The plan-review plugin wrote this section; any later review of the plan replaces it.

- [blocker] Task 7, step 0 — cluster preflight: `kind get clusters | grep … || make up` can write to the configured context before the safety check. It also treats a failed `kind` invocation as proof that the cluster is absent. `make up` runs Helm and `kubectl apply` against the Makefile's fixed context. Fix: Fail on errors listing kind clusters. Validate the existing context against the local kind cluster before any writes. If the cluster is genuinely absent, create it with an isolated kubeconfig, verify its identity, then deploy using that same kubeconfig.
- [blocker] Verification, step 6 — NetworkPolicy mutation: The preflight diffs only `shop/default-deny`, but `tests/security/mutation_check.sh` restores the entire `deploy/base/networkpolicies/default-deny.yaml`, which also contains policies for `loadgen` and `aiops`. The restore can overwrite unchecked live changes in those namespaces. Fix: Diff all three policies from the exact file the script reapplies and stop on any difference or error, or constrain the mutation script to restore only `shop/default-deny`.
- [concern] Task 7, step 6 — Grafana screenshot: The copied T22 script sends the Grafana admin password to `localhost:3000`, but `platform/kind/cluster.yaml` binds Grafana only to `127.0.0.1`. This reintroduces the credential-routing issue documented in the T21 review and already fixed in `chaos/run.py`. Fix: Use `http://127.0.0.1:3000` explicitly for Playwright's login and dashboard navigation, without a proxy.
- [concern] Task 2, steps 2–3 — API response validation: The proposed loops do not enforce the claimed response structure. For example, `result: {}` is silently accepted as empty. Duplicate Prometheus sample timestamps also pass `_range_series`, then can raise during reindexing in `features.fetch_features`, outside the `PrometheusError` handler and restarting warm-up. Fix: Validate result and sample containers explicitly and reject duplicate or invalid Prometheus timestamps at the client boundary. Add regressions for a non-list result and duplicate timestamps.
- [concern] Task 3, step 4 — scoring loop and flag freshness: HTTPX timeouts are per I/O operation, not total request deadlines, so nine requests at 1.5 s plus two at 5 s do not bound a tick to 30 s. The previous positive flag remains scrapeable while feature fetching blocks, and a frontend Loki lookup can delay the orders update. The alert can count an old flag toward `for: 1m` without a fresh evaluation. Fix: Publish both services' scoring results before Loki enrichment. Give the alert an explicit freshness check based on the detector's evaluation time, and verify that a stalled tick cannot turn a single positive result into a firing alert.
- [concern] Task 7, step 1 — rollout and warm-up timestamp: The proposed Python PID 1 has no SIGTERM handler, so the old pod need not exit in a few seconds. `chaos/src/fault_runner/cli.py::idle` explicitly handles this case. The Task 7 lookup includes terminating pods whose phase is still `Running`, so it can report the old container's start alongside the new one. Fix: Specify graceful termination and select the new non-terminating pod before taking its start time. Use that pod consistently for the warm-up checks and logs.
- [concern] Task 7, step 5 — S1 incident correlation: The script takes the earliest pending timestamp, the first later firing sample, and the first orders analysis in the window independently. An early pending episode that clears can supply the timestamp and log for a different episode that fires. Exit 0 therefore does not prove one linked incident. Fix: Read the active-at value associated with the firing episode, match the analysis to the uninterrupted detector flag transition for that episode, and fail if the email or analysis match is ambiguous.
- [concern] Task 7, step 5 and Assumptions & contingencies — failed-run diagnosis: The fallback requires the first analysis time and a latency breakdown, but the script does not query Loki without a firing sample and emits `breakdown_seconds` only when a matching email exists. A subprocess or API error can also exit without a JSON report. Fix: Record each stage independently, preserve the observations available on partial failures, and distinguish a failed acceptance check from a failed evidence query.
- [concern] Task 6 and Verification — Loki Warning enrichment: The cluster test checks only Loki `/ready`, and the S1 proof accepts `events: null`. The plan can pass even if the detector's actual Warning query always fails. The non-empty enrichment path is exercised only through mocks. Fix: Require an `events` list in the S1 analysis, allowing it to be empty. Separately verify that a known orders Warning reaches the analysis log on the local cluster.
