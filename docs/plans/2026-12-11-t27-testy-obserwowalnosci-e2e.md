# T27 · Testy obserwowalności i e2e przepływu alertu (issue #27)

## Context

Issue #27 (T27, R3 Obserwowalność z R4, Sprint 3). Zależności T19, T22 i T24 są scalone, a T25 jest scalony w PR #82. Cel: automatyczny dowód, że metryki, logi, dashboardy i alerty działają end-to-end. Zakres z issue:
- `tests/observability/` sprawdza: cele Prometheusa `up`; logi każdej usługi i zdarzenia w Loki; 3 dashboardy w Grafanie (`/api/search`); odbiorcę Mailpit w konfiguracji Alertmanagera;
- `tests/e2e/test_alert_flow.py` sprawdza przez API Mailpit (`/api/v1/messages`), z limitem 5 min: ruch intrudera → e-mail `PolicyDeniedConnections`; S1 → e-mail `AnomalyDetected`;
- `make test` = testy bezpieczeństwa, obserwowalności i e2e; JUnit i HTML w `reports/`.

Kryterium akceptacji: `make test` przechodzi na świeżym klastrze po rozgrzewce detektora.

Komentarze w #27:
- T26: `make test` może użyć opcji `make test-security` z innym wyborem testów.
- T22: `tests/observability/test_dashboards.py` już sprawdza dashboardy (`/api/search` z tagiem, zapytania paneli, dane Platformy), więc T27 go nie zmienia.

Decyzje właściciela (2026-12-11, odpowiedzi w planowaniu):
1. `IncidentConfirmed` wchodzi do T27. Na `main` wiersz Z7 w `docs/bezpieczenstwo.md` i kryterium „Alert” w `docs/karta-projektu.md` przypisują T27 e-mail `IncidentConfirmed`. Ruchem intrudera jest skan jak S7 (6 portów poda orders co 1 s). E-maile `PolicyDeniedConnections` i `[KRYTYCZNY] … IncidentConfirmed` orders sprawdzają osobne testy, oba z limitem 5 min.
2. Niespełniony warunek wstępny e2e (model niegotowy, ten sam alert orders niedawno aktywny) kończy test przez `pytest.fail` z godziną, po której można ponowić. Test nie jest pomijany (`pytest.skip`).

Stan docelowy:
- `make test` uruchamia `uv run --locked pytest tests/e2e tests/observability tests/security` (w tej kolejności) z `reports/junit-test.xml` i `reports/test.html`; zbiera 154 testy;
- `tests/e2e/test_alert_flow.py` (marker `e2e`, 3 testy): S1 → e-mail `AnomalyDetected` orders, potem, gdy orders wróci do stanu bazowego, skan → e-maile `PolicyDeniedConnections` i `[KRYTYCZNY] IncidentConfirmed` orders. Treść e-maila `IncidentConfirmed` wymienia `PolicyDeniedConnections`. Każdy e-mail jest nowy (spoza wiadomości sprzed polecenia) i przychodzi najwyżej 300 s po pierwszym poleceniu, a opóźnienie trafia do właściwości JUnit `email_delay_seconds:<alert>`;
- `tests/observability`: nowy `test_alertmanager.py` (3 testy), `test_metrics.py::test_every_scrape_target_is_up`, `test_logs.py::test_service_logs_reach_loki[frontend|orders]` i `test_logs.py::test_detector_logs_reach_loki`;
- README, `docs/architektura.md` i `docs/bezpieczenstwo.md` opisują `make test` i nowe testy, a wiersze W4, Z1 i Z7 macierzy mają stan „działa”.

### Ustalone fakty (sprawdzone 2026-12-11)

- **Repozytorium:**
  - `main` w GitHubie to `d29162b` („T25 · Detekcja hybrydowa: alert IncidentConfirmed (#82)”, scalony 2026-12-11 10:01 UTC). Lokalne `origin/main` jest nieaktualne (`cb1a8e1`, T24), więc trzeba `git fetch`;
  - lokalna gałąź `delivery/t25-incident-confirmed` (5 commitów ponad `cb1a8e1`) to **inny, niescalony wariant T25**. Ma odbiorcę `mailpit-critical` i test w `deploy/observability/rule-tests/` oraz zmiany w `Makefile`, README i `docs/bezpieczenstwo.md`. `main` z PR #82 ma odbiorcę `mailpit-krytyczny` (trasa `severity = "critical"`, `group_wait: 0s`, `group_interval` 5m dziedziczone) i test `tests/rules/incident-confirmed.test.yaml`. Plan opisuje pliki z `main`;
  - drzewo robocze ma tylko zmiany trybu `100644 → 100755` w 179 plikach (system plików; `core.fileMode=true` w `.git/config`), bez zmian treści;
  - `README.md`, `Makefile`, `pyproject.toml`, `docs/bezpieczenstwo.md`, `.github/workflows/ci.yml` i moduły w `tests/` są na `main` takie same jak w `cb1a8e1`; PR #82 dodał tylko `tests/rules/` (YAML, pytest go nie zbiera). Numery linii w planie pochodzą z `main`.
- **Klaster:** w chwili planowania demon Dockera nie działa i nie ma klastra; nic nie sprawdzono na żywym klastrze. Verification stawia klaster od zera (za zgodą użytkownika, jeśli klaster już istnieje).
- **Testy na `main`:** moduły w `tests/` nie mają `conftest.py`; każdy ma własne `kubectl()` i `cluster()`, a Prometheusa i Lokiego pyta przez proxy API serwera. Markery: `security`, `observability`; `addopts` ma `--strict-markers`. `pytest --collect-only tests/e2e tests/observability tests/security` → 144 (observability 23, security 121). Na kopii drzewa z plikami z tego planu: po Tasku 1 `-m e2e tests` → `3/147`; po Taskach 1–2 154 testy, `-m e2e tests` → `3/154`, `-m observability tests` → `30/154`, `-m security tests` → `121/154`; kolejność zbierania = kolejność argumentów (pierwsze trzy to testy e2e). `tests/e2e` importuje `aiops.model` jak `test_anomaly_detector.py` i zbiera się bez błędu.
- **Już pokryte w `main`:** dashboardy (`test_dashboards.py`), `up` frontend i orders (`test_metrics.py::test_app_targets_are_up`), cel detektora (fixture w `test_anomaly_detector.py`), logi ERROR orders i zdarzenie BackOff (`test_logs.py`).
- **Zadania scrape'u (`job`) potwierdzone w repo:** `anomaly-detector` (`test_anomaly_detector.py`), `hubble-metrics`, `apiserver`, `kube-state-metrics` (zapytania w `deploy/observability/dashboards/*.json`); ServiceMonitory aplikacji nie mają `jobLabel`, więc `job` = nazwa Service (`frontend`, `orders`).
- **Logi:** `libs/observability` loguje każde żądanie (poza `/healthz` i `/metrics`) jedną linią JSON z `ts`, `level`, `service`, `route`, `status`, `duration_ms`, `msg`; Locust daje ruch frontend → orders bez przerwy. Detektor (`setup_logging("anomaly-detector")`) loguje przy starcie (`started: detector …`), po treningu (`model ready: …`) i przy anomalii. Loki ma `retention_period: 72h` (`deploy/observability/values/loki.yaml:27`). Orders loguje `fault started: <nazwa> for <N> s` przy starcie awarii (`services/orders/src/orders/faults.py:153`).
- **Mailpit v1.33.0** (`deploy/observability/mailpit/`): `--max=1000`. Usługa `mailpit` (ClusterIP) ma porty `smtp` 1025 i `http` 8025. Namespace monitoring nie ma NetworkPolicy. Z planu T25 i dowodu T24:
  - `GET /api/v1/messages?limit=N` zwraca `messages` z polami `ID`, `Created` (np. `2026-12-06T03:45:25.141Z`; `datetime.fromisoformat` w Pythonie 3.13 to parsuje) i `Subject`;
  - `GET /api/v1/message/<ID>` zwraca m.in. `HTML` i `Text`; przebieg T25 sprawdzał w treści `IncidentConfirmed` nazwę alertu regułowego.
- **Alertmanager 0.34.2** (chart kube-prometheus-stack 92.17.1, fakty z planu T25): `config.original` z `GET /api/v2/status` to konfiguracja zserializowana po wczytaniu, z nagłówkami e-maili dopisanymi przez Alertmanagera. Może też mieć inne metadane odbiorcy, więc test sprawdza tylko klucze integracji `*_configs`. Pod `alertmanager-kube-prometheus-stack-alertmanager-0`, usługa `alertmanager-operated` (port 9093). Opis `IncidentConfirmed` na `main` wymienia po nazwie alerty regułowe usługi w stanie `firing` (`deploy/observability/hybrid-alert-rules.yaml`, adnotacja `description`).
- **Tematy e-maili z przebiegów:**
  - `[FIRING:1] AnomalyDetected orders (ml monitoring/kube-prometheus-stack-prometheus warning)` (T24);
  - `[FIRING:1] PolicyDeniedConnections orders (rules shop monitoring/kube-prometheus-stack-prometheus warning)` (przebieg T25);
  - `[KRYTYCZNY] [FIRING:1] IncidentConfirmed orders (hybrid monitoring/kube-prometheus-stack-prometheus critical)` (przebieg T25, wariant z tym samym szablonem tematu).
  S1 daje też osobny e-mail `AnomalyDetected frontend`.
- **Pomiary opóźnień** (`docs/detekcja.md`, `reports/t24-*-dowod.json`, `reports/t25-s1-s7-20261206T184915Z-hybryda.json`):
  - S1 → e-mail `AnomalyDetected` orders po 172,1 s i 194,2 s (T24), 160,8 s (QA T24) i 154 s (przebieg T25). W przebiegu T25 S1 nie dał alertu regułowego ani `IncidentConfirmed`;
  - skan S7 (120 s): `PolicyDeniedConnections` `firing` po 98 s, e-mail po 128,5 s; `IncidentConfirmed` e-mail po 99,8 s; `AnomalyDetected` orders e-mail po 154 s;
  - T19: `PolicyDeniedConnections` 110–130 s od pierwszej próby pętli z README (1 curl/s).
- **Z-score:** `STD_FLOOR` cechy `policy_drops_rate1m` to 0,5 odrzucenia/s (`aiops/src/aiops/model.py:38-50`). Progi orders po rozgrzewce to 2,1–2,7. Historia ma 30 min, więc „między anomaliami orders 30 min” (`docs/detekcja.md`, „Wynik w klastrze (T24)”).
- **Ponawianie rozwiązanych alertów:** Prometheus wysyła rozwiązany alert jeszcze przez 15 min. [INFERENCE z planu T25] Nowy alert tej samej grupy może wtedy czekać na `group_interval` (5 min); w przebiegu T25 drugi epizod `IncidentConfirmed` orders minutę po pierwszym nie dał e-maila. Pomiary S1 i S7 pochodzą z osobnych okien (przerwa 10 min, wariant T25 z gałęzi lokalnej), więc nie dowodzą sekwencji S1 → skan na `main`; dowodem jest dopiero krok 3 Verification.
- **PromQL warunku wstępnego** (`promtool` 3.15.0: `check rules` i `test rules` na regule próbnej): `max(max_over_time(timestamp(ALERTS{alertname="X", service="orders"})[960s:15s]))` zwraca czas ostatniej próbki alertu. Okno praktycznie kończy się do 30 s później, bo krok podzapytania widzi ostatnią próbkę aż do znacznika nieaktualności. `max(aiops_model_ready{service="orders"})` jest poprawne.
- **pytest 9.2.0:** `record_property` przy domyślnym `junit_family=xunit2` daje `PytestWarning`, a `record_testsuite_property` zapisuje `<testsuite><properties>` bez ostrzeżeń i działa też bez `--junitxml`.
- **Konwencje:**
  - pierwszy test w katalogu usuwa jego `.gitkeep` (T11, T16);
  - raporty mają nazwy `reports/junit-<cel>.xml` i `reports/<cel>.html` (T26), a `reports/` jest w `.gitignore`;
  - `docs/bezpieczenstwo.md:125`: wiersz ze stanem „Tnn” zmienia się na „działa” w PR, który dodaje test;
  - `make lint` formatuje bloki ```python w `.md` (także w `docs/plans/`), więc bloki Pythona w tym planie są sformatowane ruffem 0.17.3;
  - gałąź `txx-krotki-opis`, PR z `Closes #N`.

## Warunek wstępny (główny agent, przed startem delivery)

W korzeniu repozytorium:

```bash
git fetch origin
git log --oneline -1 origin/main                 # d29162b T25 … (#82) albo nowszy
git -c core.fileMode=false status --short        # pusto
git -c core.fileMode=false switch -c t27-testy-obserwowalnosci-e2e origin/main
```

- Każde polecenie git, które czyta albo zmienia indeks (`status`, `diff`, `add`, `rm`, `commit`), w tej gałęzi idzie z `-c core.fileMode=false`. Pliki niezmienione przez przełączenie gałęzi mają na dysku tryb 0770, a zwykłe `git add` zapisałoby je jako `100755`. Nie zmieniaj `.git/config`.
- Przed każdym commitem: `git diff --cached --summary | grep -c 'mode change'` → `0`. Jeśli nie, dla każdego wymienionego pliku wykonaj `git update-index --chmod=-x <plik>`: indeks wraca do `100644`, plik na dysku zostaje bez zmian.
- Jeśli `git -c core.fileMode=false status --short` pokazuje pliki, zatrzymaj się i zapytaj użytkownika. Nie używaj `stash` i nie odrzucaj zmian.
- Jeśli `origin/main` ma nowsze commity w plikach z tego planu, przeczytaj je ponownie i przenieś edycje na nowe numery linii. Treść zmian się nie zmienia.
- Taski 1–4 nie potrzebują klastra. Verification potrzebuje działającego Dockera (`docker info` → kod 0). Jeśli demon nie działa, poproś użytkownika o jego uruchomienie.

Ten plan trafia do `docs/plans/2026-12-11-t27-testy-obserwowalnosci-e2e.md` commitem `docs: add delivery plan t27-testy-obserwowalnosci-e2e`.

## Approach

Taski 1 i 2 to stos Python, Taski 3 i 4 to stos „pozostałe” (Makefile, Markdown). Kolejność 1 → 2 → 3 → 4:
- Task 2 nie zależy od Tasku 1, ale liczby zbierania w jego sprawdzeniu zakładają Task 1;
- Task 3 uruchamia katalog `tests/e2e` z Tasku 1;
- Task 4 opisuje nazwy z Tasków 1–3.

Decyzje wspólne:
- **Kolejność w `make test`:** jeden przebieg pytest `tests/e2e tests/observability tests/security` (pytest zachowuje kolejność argumentów), bez `-m`. E2e idzie pierwsze, bo `test_logs.py` (dwa crashe orders) i `tests/security` (próby intruder → orders) same wywołują `PodRestarts`, anomalie orders i `PolicyDeniedConnections`. Wtedy e-mail testu e2e mógłby nie przyjść na czas. Jeden przebieg daje jeden JUnit i jeden HTML, także gdy coś pada.
- **Kolejność w `test_alert_flow.py`:** S1, potem skan. Skan sam wywołuje `AnomalyDetected` orders (S7 w przebiegu T25), więc po nim S1 musiałby czekać 30 min.
- **Warunki wstępne** (`pytest.fail` przed pierwszym poleceniem w klastrze):
  - model orders gotowy (`max(aiops_model_ready{service="orders"}) == 1`). Inaczej komunikat podaje koniec rozgrzewki: start kontenera + `TRAIN_WINDOW` z Deploymentu + 120 s (`detector_ready_at()`, ta sama reguła co w `test_anomaly_detector.py`). Po tej godzinie brak modelu to błąd treningu, a nie rozgrzewka;
  - przed S1 brak `ALERTS{alertname="AnomalyDetected", service="orders"}` w ostatnich 30 min. To warunek pomiaru T24 i historia z-score;
  - przed skanem brak `PolicyDeniedConnections` i `IncidentConfirmed` orders w ostatnich 16 min: 15 min ponawiania rozwiązanego alertu plus 1 min.
  Komunikat `require_quiet()` podaje godzinę ostatniej aktywności i godzinę „Ponów po” (ostatnia próbka + okno + 30 s).
- **S1** to `fault-runner fault cpu --seconds 240` (tabela S1 i `chaos/run.py`, `SCENARIOS`). Start i oczekiwanie stoją w `try`, a `fault-runner stop` w `finally`: zatrzymuje awarię zaraz po e-mailu, także gdy orders przyjął start bez odpowiedzi. Test nie używa `chaos/run.py`, bo orkiestrator zapisuje przebieg w `reports/runs/`, wstawia adnotacje Grafany i czeka przerwę `--gap`.
- **Stan bazowy przed skanem:** `wait_for_orders_baseline()` czeka do 300 s, aż orders nie ma żadnego `ALERTS{detector="rules", service="orders"}` i `max(aiops_anomaly{service="orders"}) == 0`; inaczej `pytest.fail`. Dzięki temu flaga ML i alert regułowy w `IncidentConfirmed` pochodzą ze skanu, a nie z resztek S1 (np. `HighCPU`).
- **Skan** kopiuje `SCAN` z `chaos/run.py` (S7) z plikiem sterującym `/tmp/t27-scan.run` i limitem 300 s w samym podzie. Fixture modułu `scan` usuwa pozostały plik (kończy pętlę po przerwanym przebiegu), startuje skan raz dla obu testów i czeka na plik. Po testach usuwa plik i czeka do 15 s na koniec `kubectl exec`, czyli pętli w podzie. Jeśli `kubectl exec` nie skończy się w tym czasie albo skończy się kodem innym niż 0, wynikiem jest błąd teardown. PID-y i `kill` odpadają, bo zabity proces bez odebrania przez rodzica nadal odpowiada na `kill -0`.
- **Mailpit i Alertmanager** przez proxy API serwera (`kubectl get --raw`), jak Prometheus i Loki w istniejących testach, bez portów hosta. Przed poleceniem test zapisuje ID wszystkich wiadomości (`mailpit_ids()`), a potem bierze tylko nowe o `(alertname, service)` z tematu (wyrażenie `SUBJECT`). Mailpit trzyma najwyżej 1000 wiadomości, więc `limit=1000` obejmuje wszystkie bez zależności od kolejności odpowiedzi. Treść e-maila `IncidentConfirmed` (`GET /api/v1/message/<ID>`, pola `HTML` i `Text`) musi zawierać `PolicyDeniedConnections`, czyli alert regułowy, który potwierdził incydent.
- **„Logi każdej usługi”:** frontend i orders z ostatnich 5 min (logi żądań z ruchu Locusta) oraz anomaly-detector od startu jego kontenera, bo pisze tylko przy starcie, treningu i anomalii. Gdy kontener detektora działa dłużej niż retencja Lokiego minus godzina (71 h), jego test jest pomijany, jak testy obserwowalności zależne od wieku klastra (`test_traffic.py`, `test_anomaly_detector.py`). Decyzja właściciela o `pytest.fail` dotyczy warunków e2e.
- **„Cele Prometheusa `up`”:** każdy aktywny cel scrape'u ma `health == "up"` (do 120 s na pierwszy scrape), a wśród celów są zadania `REQUIRED_JOBS`. Zbiór obejmuje tylko zadania potwierdzone w repo; pozostałe cele (np. kubelet) obejmuje warunek „każdy cel up”.
- **Bez zmian:** `deploy/`, `chaos/`, `aiops/`, `scripts/`, CI (e2e w CI to T28), `docs/karta-projektu.md`, `docs/detekcja.md`, `docs/backlog.md`, istniejące testy poza dwoma modułami z Tasku 2.

### Task 1: Marker e2e i test przepływu alertu
**Commit:** test(e2e): S1 i skan intrudera kończą się e-mailami w Mailpit do 5 min (T27)

**Files:**
- Modify: `pyproject.toml`
- Test: `tests/e2e/test_alert_flow.py`
- Delete: `tests/e2e/.gitkeep`

1. `pyproject.toml`: zastosuj łatę (marker `e2e` dla `--strict-markers` i komentarz):

```diff
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -44,11 +44,13 @@
 # Usługi mają osobne katalogi tests/ z plikami o tych samych nazwach (--import-mode=importlib).
 # --strict-markers: literówka w markerze to błąd zbierania, a nie test po cichu pominięty przez `-m security`.
 addopts = ["--import-mode=importlib", "--strict-markers"]
-# Testy na klastrze: bezpieczeństwa (tests/security, T11–T14, T26; `make test-security` wybiera je `-m security`)
-# i obserwowalności (tests/observability, T16, T27; `-m observability`).
+# Testy na klastrze: bezpieczeństwa (tests/security, T11–T14, T26; `make test-security` wybiera je `-m security`),
+# obserwowalności (tests/observability, T16–T18, T22, T24, T27; `-m observability`) i przepływu alertu
+# (tests/e2e, T27; `-m e2e`). Wszystkie trzy katalogi uruchamia `make test` (T27).
 markers = [
     "security: test bezpieczeństwa na działającym klastrze (tests/security)",
     "observability: test metryk, logów i alertów na działającym klastrze (tests/observability)",
+    "e2e: przepływ alertu od zdarzenia do e-maila w Mailpit na działającym klastrze (tests/e2e)",
 ]
 
 [tool.ruff]
```

2. Utwórz `tests/e2e/test_alert_flow.py` dokładnie z tą treścią (sformatowana ruffem 0.17.3; nie zmieniaj formatowania ani nazw). Kontrakty w pliku:
   - identyfikatory testów: `tests/e2e/test_alert_flow.py::test_s1_sends_anomaly_detected_email`, `::test_intruder_scan_sends_policy_denied_email`, `::test_intruder_scan_sends_incident_confirmed_email`. W tej kolejności stoją w pliku i tak się wykonują;
   - właściwości JUnit `email_delay_seconds:AnomalyDetected`, `email_delay_seconds:PolicyDeniedConnections`, `email_delay_seconds:IncidentConfirmed` (sekundy, jedno miejsce po przecinku);
   - komunikaty warunków wstępnych: `require_model_ready()` zaczyna od `model orders nie jest gotowy (aiops_model_ready)`, a potem podaje `rozgrzewka detektora trwa do HH:MM:SS UTC. Ponów po HH:MM:SS UTC.` albo `mimo końca rozgrzewki o HH:MM:SS UTC: sprawdź logi treningu detektora.`. `require_quiet()` ma postać `<alertname> orders aktywny o HH:MM:SS UTC: <powód>. Ponów po HH:MM:SS UTC.`;
   - plik sterujący skanu w podzie intrudera: `/tmp/t27-scan.run` (istnieje tylko w czasie skanu).

```python
# Przepływ alertu end-to-end (T27) na działającym klastrze po rozgrzewce detektora:
# awaria albo ruch intrudera → reguła lub detektor ML → Prometheus → Alertmanager →
# e-mail w Mailpit (docs/architektura.md, sekcje „Alerty” i „Scenariusze awarii”).
# E-mail musi przyjść najwyżej 5 min po pierwszym poleceniu. Test czyta go z API Mailpit
# (/api/v1/messages): bierze tylko wiadomości, których nie było przed poleceniem,
# i rozpoznaje je po alertname i service z tematu, bo te same zdarzenia dają też e-maile
# dla frontend.
# Kolejność testów jest częścią kontraktu: najpierw S1 (pętla CPU w orders →
# AnomalyDetected), potem skan intrudera jak S7 (PolicyDeniedConnections
# i IncidentConfirmed), bo skan sam wywołuje AnomalyDetected orders. Przed skanem test
# czeka, aż orders wróci do stanu bazowego po S1. make test uruchamia ten moduł przed
# testami obserwowalności i bezpieczeństwa, które też wywołują alerty orders.
# Test pada przed awarią, gdy model orders nie jest gotowy albo ten sam alert orders był
# niedawno aktywny: Alertmanager nie wysłałby wtedy nowego e-maila na czas. Komunikat
# podaje godzinę, po której można ponowić.
# Opóźnienie każdego e-maila trafia do właściwości JUnit email_delay_seconds:<alert>.
# Zapytania idą przez proxy API serwera (kubectl get --raw), bez port-forwardu.
# Uruchomienie: uv run --locked pytest tests/e2e (kubectl z mise.toml w PATH).
# Kontekst: zmienna KUBE_CONTEXT, domyślnie kind-secure-k8s-aiops, jak w Makefile.
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pytest

from aiops.model import DEFAULT_TRAIN_WINDOW, TRAIN_WINDOW_ENV, parse_window

pytestmark = pytest.mark.e2e

KUBE_CONTEXT = os.environ.get("KUBE_CONTEXT", "kind-secure-k8s-aiops")
PROMETHEUS_PROXY = (
    "/api/v1/namespaces/monitoring/services/prometheus-operated:9090/proxy"
)
MAILPIT_PROXY = "/api/v1/namespaces/monitoring/services/mailpit:8025/proxy"
FAULT_RUNNER = ("exec", "-n", "loadgen", "deploy/fault-runner", "--", "fault-runner")
INTRUDER = ("exec", "-n", "intruder", "deploy/intruder", "--")
# Adresat z odbiorców mailpit i mailpit-krytyczny (docs/architektura.md, „Alerty”).
MAIL_TO = "zespol@platforma.local"
# Limit z issue T27: e-mail najwyżej 5 min po pierwszym poleceniu awarii albo ruchu.
EMAIL_LIMIT_SECONDS = 300
POLL_SECONDS = 5
# S1 z docs/architektura.md („Scenariusze awarii”): pętla CPU w orders przez 4 min.
S1_SECONDS = 240
# Jak w test_anomaly_detector.py: po TRAIN_WINDOW krok pętli 30 s, scrape 15 s i zapas.
READY_MARGIN_SECONDS = 120
# docs/detekcja.md („Wynik w klastrze (T24)”): między anomaliami orders 30 min, żeby
# poprzednia wypadła z historii z-score.
ANOMALY_QUIET_SECONDS = 30 * 60
# Prometheus ponawia wysyłkę rozwiązanego alertu przez 15 min, a nowy alert tej samej
# grupy może wtedy czekać na group_interval Alertmanagera (5 min). Minuta zapasu.
GROUP_QUIET_SECONDS = 16 * 60
# Flaga ML orders gaśnie zwykle do minuty po końcu S1; alert pending HighCPU po spadku CPU.
BASELINE_WAIT_SECONDS = 300
# Skan zakłada plik sterujący w ciągu kilku sekund, a po jego usunięciu kończy pętlę
# najwyżej po 2 s (sleep 1 i curl -m 1).
SCAN_START_SECONDS = 15
SCAN_STOP_SECONDS = 15
# Skan jak S7 (SCAN w chaos/run.py): co sekundę 6 prób naraz na IP poda orders; usługa
# orders wystawia tylko port 8080, więc pozostałe porty dają odrzucenie tylko przy
# połączeniu prosto do poda. Koniec kubectl exec nie zatrzymuje procesu w podzie, więc
# pętla działa, dopóki istnieje plik SCAN_FLAG, najwyżej EMAIL_LIMIT_SECONDS; po końcu
# pętli kończy się też kubectl exec.
SCAN_FLAG = "/tmp/t27-scan.run"
SCAN = f"""touch {SCAN_FLAG}
end=$(($(date +%s) + {EMAIL_LIMIT_SECONDS}))
while [ -f {SCAN_FLAG} ] && [ "$(date +%s)" -lt "$end" ]; do
  for port in 8080 22 80 443 5432 6379; do
    curl -s -o /dev/null -m 1 "http://$1:$port/" &
  done
  sleep 1
  wait
done
rm -f {SCAN_FLAG}"""
# Domyślny temat Alertmanagera: [FIRING:<liczba>] <alertname> <service> (…); trasa
# severity="critical" dokłada prefiks [KRYTYCZNY].
SUBJECT = re.compile(r"(?:\[KRYTYCZNY\] )?\[FIRING:\d+\] (\S+) (\S+)")

type JsonObject = dict[str, Any]
type Record = Callable[[str, object], None]


@dataclass(frozen=True)
class Scan:
    started: float
    process: subprocess.Popen[str]
    # ID wiadomości Mailpit sprzed startu skanu.
    known: frozenset[str]


def kubectl(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["kubectl", "--context", KUBE_CONTEXT, *args],
        capture_output=True,
        text=True,
        timeout=65,  # kubectl wait może czekać do 60 s.
    )
    if check and result.returncode != 0:
        command = " ".join(args)
        pytest.fail(f"kubectl {command}: kod {result.returncode}, {result.stderr}")
    return result


def get_json(path: str) -> JsonObject:
    return json.loads(kubectl("get", "--raw", path).stdout)


def query(expr: str) -> list[tuple[dict[str, str], float]]:
    """Wynik zapytania natychmiastowego: etykiety i wartość każdej serii."""
    params = urllib.parse.urlencode({"query": expr})
    body = get_json(f"{PROMETHEUS_PROXY}/api/v1/query?{params}")
    assert body["status"] == "success", body
    return [
        (series["metric"], float(series["value"][1]))
        for series in body["data"]["result"]
    ]


def utc(timestamp: float) -> str:
    return f"{datetime.fromtimestamp(timestamp, UTC):%H:%M:%S} UTC"


def detector_ready_at() -> float:
    """Start kontenera anomaly-detector + TRAIN_WINDOW + zapas (czas unix)."""
    pods = json.loads(
        kubectl(
            "get",
            "pods",
            "-n",
            "aiops",
            "-l",
            "app.kubernetes.io/name=anomaly-detector",
            "--field-selector=status.phase=Running",
            "-o",
            "json",
        ).stdout
    )["items"]
    active = [pod for pod in pods if not pod["metadata"].get("deletionTimestamp")]
    assert len(active) == 1, (
        f"oczekiwany jeden działający pod anomaly-detector, są {len(active)}"
    )
    (pod,) = active
    status = next(
        item
        for item in pod["status"]["containerStatuses"]
        if item["name"] == "anomaly-detector"
    )
    started = datetime.fromisoformat(status["state"]["running"]["startedAt"])
    container = next(
        item for item in pod["spec"]["containers"] if item["name"] == "anomaly-detector"
    )
    window = next(
        (
            env["value"]
            for env in container.get("env", [])
            if env["name"] == TRAIN_WINDOW_ENV
        ),
        DEFAULT_TRAIN_WINDOW,
    )
    return (
        started.timestamp()
        + parse_window(window).total_seconds()
        + READY_MARGIN_SECONDS
    )


def require_model_ready() -> None:
    ready = query('max(aiops_model_ready{service="orders"})')
    if [value for _, value in ready] == [1.0]:
        return
    ready_at = detector_ready_at()
    if time.time() < ready_at:
        pytest.fail(
            "model orders nie jest gotowy (aiops_model_ready): rozgrzewka detektora "
            f"trwa do {utc(ready_at)}. Ponów po {utc(ready_at)}."
        )
    pytest.fail(
        "model orders nie jest gotowy (aiops_model_ready) mimo końca rozgrzewki "
        f"o {utc(ready_at)}: sprawdź logi treningu detektora."
    )


def require_quiet(alertname: str, seconds: int, reason: str) -> None:
    """Pada, gdy alert orders był aktywny (pending albo firing) w ostatnich `seconds`."""
    selector = f'ALERTS{{alertname="{alertname}", service="orders"}}'
    # Czas ostatniej próbki alertu w oknie; krok podzapytania to połowa kroku reguł.
    last = query(f"max(max_over_time(timestamp({selector})[{seconds}s:15s]))")
    if last:
        seen = last[0][1]
        # Krok podzapytania widzi ostatnią próbkę aż do znacznika nieaktualności, który
        # reguła zapisuje w następnej ewaluacji (30 s), więc okno mija 30 s później.
        pytest.fail(
            f"{alertname} orders aktywny o {utc(seen)}: {reason}. "
            f"Ponów po {utc(seen + seconds + 30)}."
        )


def wait_for_orders_baseline() -> None:
    """Czeka, aż orders nie ma alertów regułowych ani flagi ML (koniec skutków S1)."""
    deadline = time.monotonic() + BASELINE_WAIT_SECONDS
    while True:
        rules = query('ALERTS{detector="rules", service="orders"}')
        flag = [value for _, value in query('max(aiops_anomaly{service="orders"})')]
        if not rules and flag == [0.0]:
            return
        if time.monotonic() >= deadline:
            pytest.fail(
                f"orders bez stanu bazowego po {BASELINE_WAIT_SECONDS} s: "
                f"alerty regułowe {rules}, flaga ML {flag}"
            )
        time.sleep(POLL_SECONDS)


def fault_runner(*args: str) -> None:
    """Polecenie fault-runner w podzie loadgen/fault-runner, do 5 prób co 2 s."""
    for _ in range(5):
        result = kubectl(*FAULT_RUNNER, *args, check=False)
        if result.returncode == 0:
            return
        # Jak FAULT_ATTEMPTS w chaos/run.py: po restarcie orders usługa dostaje
        # endpoint chwilę po gotowości kontenera.
        time.sleep(2)
    pytest.fail(
        f"fault-runner {' '.join(args)}: kod {result.returncode}, {result.stderr}"
    )


def orders_pod_ip() -> str:
    """IP działającego poda orders, cel skanu jak w S7."""
    pods = json.loads(
        kubectl(
            "get",
            "pods",
            "-n",
            "shop",
            "-l",
            "app.kubernetes.io/name=orders",
            "-o",
            "json",
        ).stdout
    )["items"]
    addresses = [
        pod["status"].get("podIP", "")
        for pod in pods
        if "deletionTimestamp" not in pod["metadata"]
    ]
    assert len(addresses) == 1 and addresses[0], addresses
    return addresses[0]


def wait_for_scan_start(process: subprocess.Popen[str]) -> None:
    """Czeka na plik sterujący skanu, czyli na start pętli w podzie."""
    deadline = time.monotonic() + SCAN_START_SECONDS
    while kubectl(*INTRUDER, "cat", SCAN_FLAG, check=False).returncode != 0:
        if process.poll() is not None:
            pytest.fail(
                f"skan intrudera: kod {process.returncode}, {process.stderr.read()}"
            )
        if time.monotonic() >= deadline:
            pytest.fail(f"skan intrudera bez {SCAN_FLAG} po {SCAN_START_SECONDS} s")
        time.sleep(1)


def stop_scan(process: subprocess.Popen[str]) -> None:
    """Usuwa plik sterujący i czeka na koniec kubectl exec, czyli pętli w podzie."""
    kubectl(*INTRUDER, "rm", "-f", SCAN_FLAG)
    try:
        process.wait(timeout=SCAN_STOP_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        pytest.fail(
            f"skan intrudera działa {SCAN_STOP_SECONDS} s po usunięciu {SCAN_FLAG}"
        )
    if process.returncode != 0:
        pytest.fail(
            f"skan intrudera: kod {process.returncode}, {process.stderr.read()}"
        )


def mailpit_messages() -> list[JsonObject]:
    """Wszystkie wiadomości: Mailpit trzyma ich najwyżej 1000 (--max=1000)."""
    return get_json(f"{MAILPIT_PROXY}/api/v1/messages?limit=1000")["messages"]


def mailpit_ids() -> frozenset[str]:
    return frozenset(message["ID"] for message in mailpit_messages())


def mailpit_body(message_id: str) -> str:
    """Treść HTML i tekstowa wiadomości."""
    message = get_json(f"{MAILPIT_PROXY}/api/v1/message/{message_id}")
    return message["HTML"] + message["Text"]


def created(message: JsonObject) -> float:
    return datetime.fromisoformat(message["Created"]).timestamp()


def alert_of(subject: str) -> tuple[str, str] | None:
    """(alertname, service) z tematu e-maila Alertmanagera albo None."""
    match = SUBJECT.match(subject)
    return None if match is None else (match[1], match[2])


def wait_for_email(
    alertname: str,
    started: float,
    known: frozenset[str],
    traffic: subprocess.Popen[str] | None = None,
) -> JsonObject:
    """Najwcześniejszy nowy e-mail alertu `alertname` dla orders."""
    deadline = started + EMAIL_LIMIT_SECONDS
    while True:
        fresh = [m for m in mailpit_messages() if m["ID"] not in known]
        found = [m for m in fresh if alert_of(m["Subject"]) == (alertname, "orders")]
        if found:
            return min(found, key=created)
        if traffic is not None and traffic.poll() not in (None, 0):
            pytest.fail(
                f"skan intrudera: kod {traffic.returncode}, {traffic.stderr.read()}"
            )
        if time.time() > deadline:
            subjects = sorted(m["Subject"] for m in fresh)
            pytest.fail(
                f"brak e-maila {alertname} orders po {EMAIL_LIMIT_SECONDS} s; "
                f"nowe e-maile: {subjects}"
            )
        time.sleep(POLL_SECONDS)


def check_delivery(
    alertname: str, message: JsonObject, started: float, record: Record
) -> None:
    """Opóźnienie do JUnit, potem limit i adresat."""
    delay = created(message) - started
    record(f"email_delay_seconds:{alertname}", round(delay, 1))
    assert delay <= EMAIL_LIMIT_SECONDS, (message["Subject"], delay)
    assert [to["Address"] for to in message["To"]] == [MAIL_TO], message["To"]


@pytest.fixture(scope="module", autouse=True)
def cluster() -> None:
    if shutil.which("kubectl") is None:
        pytest.fail("Brak kubectl w PATH: aktywuj mise albo użyj `mise exec --`.")
    result = kubectl("get", "--raw", "/readyz", check=False)
    if result.returncode != 0:
        pytest.fail(f"Klaster {KUBE_CONTEXT} niedostępny (make up): {result.stderr}")
    for name in ("prometheus", "alertmanager"):
        kubectl(
            "wait",
            "-n",
            "monitoring",
            "--for=condition=Ready",
            "pod",
            "-l",
            f"app.kubernetes.io/name={name}",
            "--timeout=60s",
        )
    for namespace, name in (
        ("monitoring", "mailpit"),
        ("aiops", "anomaly-detector"),
        ("loadgen", "fault-runner"),
        ("intruder", "intruder"),
    ):
        kubectl(
            "wait",
            "-n",
            namespace,
            "--for=condition=Available",
            f"deployment/{name}",
            "--timeout=30s",
        )


@pytest.fixture(scope="module")
def scan() -> Iterator[Scan]:
    """Skan intrudera do końca testów modułu; warunki wstępne sprawdza przed startem."""
    # IncidentConfirmed potrzebuje świeżej flagi ML orders.
    require_model_ready()
    for alertname in ("PolicyDeniedConnections", "IncidentConfirmed"):
        require_quiet(
            alertname,
            GROUP_QUIET_SECONDS,
            "nowy e-mail tej grupy mógłby czekać na group_interval Alertmanagera",
        )
    # Flaga ML i alert regułowy po skanie mają pochodzić z odrzuceń, nie z resztek S1.
    wait_for_orders_baseline()
    address = orders_pod_ip()
    # Usunięcie pliku kończy też pętlę po przerwanym przebiegu.
    kubectl(*INTRUDER, "rm", "-f", SCAN_FLAG)
    known = mailpit_ids()
    started = time.time()
    process = subprocess.Popen(
        [
            "kubectl",
            "--context",
            KUBE_CONTEXT,
            *INTRUDER,
            "sh",
            "-c",
            SCAN,
            "scan",
            address,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        wait_for_scan_start(process)
        yield Scan(started, process, known)
    finally:
        stop_scan(process)


def test_s1_sends_anomaly_detected_email(record_testsuite_property: Record) -> None:
    require_model_ready()
    require_quiet(
        "AnomalyDetected",
        ANOMALY_QUIET_SECONDS,
        "S1 wymaga 30 min bez anomalii orders (historia z-score detektora)",
    )
    known = mailpit_ids()
    started = time.time()
    try:
        fault_runner("fault", "cpu", "--seconds", str(S1_SECONDS))
        message = wait_for_email("AnomalyDetected", started, known)
    finally:
        # Także po nieudanym starcie: orders mógł przyjąć awarię bez odpowiedzi.
        fault_runner("stop")
    check_delivery("AnomalyDetected", message, started, record_testsuite_property)


def test_intruder_scan_sends_policy_denied_email(
    scan: Scan, record_testsuite_property: Record
) -> None:
    message = wait_for_email(
        "PolicyDeniedConnections", scan.started, scan.known, scan.process
    )
    check_delivery(
        "PolicyDeniedConnections", message, scan.started, record_testsuite_property
    )


def test_intruder_scan_sends_incident_confirmed_email(
    scan: Scan, record_testsuite_property: Record
) -> None:
    # Alert regułowy PolicyDeniedConnections w stanie firing i świeża flaga ML orders
    # (cecha policy_drops_rate1m) naraz; trasa severity="critical" dokłada prefiks.
    message = wait_for_email(
        "IncidentConfirmed", scan.started, scan.known, scan.process
    )
    check_delivery(
        "IncidentConfirmed", message, scan.started, record_testsuite_property
    )
    assert message["Subject"].startswith("[KRYTYCZNY] "), message["Subject"]
    # Adnotacja description wymienia alerty regułowe, które potwierdziły incydent.
    assert "PolicyDeniedConnections" in mailpit_body(message["ID"]), message["ID"]
```

3. `git -c core.fileMode=false rm tests/e2e/.gitkeep` (plik ma na dysku zmieniony tryb, więc zwykłe `git rm` odmówi). Przed commitem sprawdź brak `mode change` w `git diff --cached --summary` (Warunek wstępny).
4. Sprawdzenie (bez klastra):
   - `make lint` → zielone;
   - `mise exec -- uv run --locked pytest --collect-only -q -m e2e tests | tail -n 1` → `3/147 tests collected (144 deselected) …`;
   - `mise exec -- uv run --locked pytest -q tests/e2e` bez klastra → `3 errors`, a komunikat zawiera `Klaster kind-secure-k8s-aiops niedostępny (make up)`. Jeśli klaster działa, tego kroku nie wykonuj: test uruchomiłby S1.

### Task 2: Cele Prometheusa, logi usług i konfiguracja Alertmanagera
**Commit:** test(observability): cele Prometheusa, logi frontend, orders i detektora, odbiorcy Mailpit w Alertmanagerze (T27)

**Files:**
- Test: `tests/observability/test_metrics.py`
- Test: `tests/observability/test_logs.py`
- Test: `tests/observability/test_alertmanager.py`

1. `tests/observability/test_metrics.py`: zastosuj łatę. Decyzje: cele z `GET /api/v1/targets?state=active` zamiast PromQL `up`, bo cel bez pierwszego scrape'u nie ma serii `up`, a API podaje `lastError`. Pętla czeka do 120 s, potem asercje wypisują brakujące zadania i każdy cel nie-`up` (`job instance: health lastError`). Test stoi za `test_app_targets_are_up`, przed testami reguł z ruchem `fault-runner spike`.

```diff
--- a/tests/observability/test_metrics.py
+++ b/tests/observability/test_metrics.py
@@ -1,5 +1,6 @@
 # Metryki (T16) na działającym klastrze: cele aplikacji, metryki Hubble i reguły nagrywające service:*
 # (docs/architektura.md, sekcja „Kontrakt metryk i logów”; reguły w deploy/observability/recording-rules.yaml).
+# Od T27 także stan każdego aktywnego celu scrape'u (GET /api/v1/targets).
 # Zapytania idą do Prometheusa przez proxy API serwera (kubectl get --raw), bez port-forwardu.
 # Ruch HTTP dla reguł http_* daje `fault-runner spike` (frontend → orders) na czas testu reguł.
 # Uruchomienie: uv run --locked pytest tests/observability/test_metrics.py
@@ -36,6 +37,20 @@
     "service:restarts:increase5m",
     "service:policy_drops:rate1m",
 ]
+# Zadania wymagane przez kontrakt i dashboardy: aplikacje i detektor (job = nazwa Service),
+# odrzucenia Hubble, kube-state-metrics i serwer API (panele 403). Pozostałe cele (np.
+# kubelet) obejmuje warunek, że każdy aktywny cel ma stan up.
+REQUIRED_JOBS = {
+    "frontend",
+    "orders",
+    "anomaly-detector",
+    "hubble-metrics",
+    "kube-state-metrics",
+    "apiserver",
+}
+# Cel ma stan unknown do pierwszego scrape'u (co 15 s), a po make up Prometheus
+# przeładowuje konfigurację z nowymi ServiceMonitorami.
+TARGETS_WAIT_SECONDS = 120
 # Ruch trwa dłużej niż czekanie na reguły: scrape 15 s + okno 1 min + krok reguł 30 s. Zakończenie kubectl exec
 # nie zatrzymuje procesu w podzie, więc spike kończy się sam po TRAFFIC_SECONDS.
 TRAFFIC_SECONDS = 240
@@ -70,6 +85,14 @@
     }
 
 
+def active_targets() -> list[dict]:
+    """Aktywne cele scrape'u: etykiety (labels), stan (health) i ostatni błąd (lastError)."""
+    path = f"{PROMETHEUS_PROXY}/api/v1/targets?state=active"
+    body = json.loads(kubectl("get", "--raw", path).stdout)
+    assert body["status"] == "success", body
+    return body["data"]["activeTargets"]
+
+
 @pytest.fixture(scope="module", autouse=True)
 def cluster() -> None:
     if shutil.which("kubectl") is None:
@@ -155,6 +178,24 @@
     wait_for_services('up{namespace="shop"}', lambda value: value == 1.0)
 
 
+def test_every_scrape_target_is_up():
+    deadline = time.monotonic() + TARGETS_WAIT_SECONDS
+    while True:
+        targets = active_targets()
+        missing = REQUIRED_JOBS - {target["labels"].get("job") for target in targets}
+        down = [
+            f"{target['labels'].get('job')} {target['labels'].get('instance')}: "
+            f"{target['health']} {target['lastError']}"
+            for target in targets
+            if target["health"] != "up"
+        ]
+        if not (missing or down) or time.monotonic() >= deadline:
+            break
+        time.sleep(5)
+    assert not missing, f"brak celów zadań {sorted(missing)}"
+    assert not down, "\n".join(down)
+
+
 def test_hubble_metrics_are_scraped():
     assert query("hubble_flows_processed_total"), "brak hubble_flows_processed_total"
 
```

2. `tests/observability/test_logs.py`: zastosuj łatę. Decyzje:
   - frontend i orders: zapytanie `{namespace="shop", container="<usługa>"} | json | service="<usługa>"` z ostatnich 300 s przez istniejące `wait_for_entries()` (do 120 s czekania);
   - detektor: `{namespace="aiops", container="anomaly-detector"} | json | service="anomaly-detector"` od startu działającego kontenera (`container_started_ns()`, minus 1 s). Gdy kontener działa dłużej niż 71 h, jego linia startu mogła wypaść z Lokiego, więc test jest pomijany;
   - każda zwrócona linia ma mieć pola kontraktu;
   - fixture `cluster` czeka też na `deployment/locust` (źródło ruchu) i `deployment/anomaly-detector`;
   - nowe testy stoją przed testami awarii, więc nie widzą restartów orders.

```diff
--- a/tests/observability/test_logs.py
+++ b/tests/observability/test_logs.py
@@ -4,6 +4,8 @@
 # w deploy/observability/values/). Zapytania idą do Lokiego przez proxy API serwera
 # (kubectl get --raw), bez port-forwardu; Grafanę test pyta pod http://localhost:3000
 # (NodePort 30300) kontem z Secretu grafana-admin.
+# Logi JSON frontend i orders z ruchu Locusta oraz detektora od startu jego kontenera
+# (T27) mają pola kontraktu.
 # Awarie wywołuje fault-runner: errors (logi ERROR w orders) i dwa razy crash (zdarzenie
 # BackOff). Crash restartuje orders jak S5, więc alert PodRestarts wysyła e-mail.
 # Uruchomienie: uv run --locked pytest tests/observability/test_logs.py
@@ -17,6 +19,7 @@
 import time
 import urllib.parse
 import urllib.request
+from datetime import datetime
 
 import pytest
 
@@ -38,6 +41,17 @@
 # Kolejne crashe w ciągu 10 min podwajają back-off kubeleta (10 s, 20 s, 40 s …),
 # więc orders wraca później przy powtórzonym przebiegu testu.
 RESTART_WAIT_SECONDS = 180
+# Pola kontraktu logów (docs/architektura.md, „Kontrakt metryk i logów”).
+LOG_FIELDS = {"ts", "level", "service", "route", "status", "duration_ms", "msg"}
+# Ruch Locusta daje linie żądań frontend i orders co kilka sekund.
+SERVICE_LOGS_SECONDS = 300
+# Detektor pisze linie przy starcie, treningu i anomalii, więc test bierze je od startu
+# kontenera; Loki trzyma logi 72 h (retencja w deploy/observability/values/loki.yaml).
+DETECTOR_LOGS = (
+    '{namespace="aiops", container="anomaly-detector"}'
+    ' | json | service="anomaly-detector"'
+)
+LOKI_RETENTION_SECONDS = 72 * 60 * 60
 
 
 def kubectl(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
@@ -126,6 +140,31 @@
     )
 
 
+def container_started_ns(namespace: str, name: str) -> int:
+    """Start kontenera `name` w jedynym działającym podzie Deploymentu (ns od epoki)."""
+    pods = json.loads(
+        kubectl(
+            "get",
+            "pods",
+            "-n",
+            namespace,
+            "-l",
+            f"app.kubernetes.io/name={name}",
+            "-o",
+            "json",
+        ).stdout
+    )["items"]
+    running = [pod for pod in pods if "deletionTimestamp" not in pod["metadata"]]
+    assert len(running) == 1, [pod["metadata"]["name"] for pod in running]
+    status = next(
+        item
+        for item in running[0]["status"].get("containerStatuses", [])
+        if item["name"] == name
+    )
+    started = datetime.fromisoformat(status["state"]["running"]["startedAt"])
+    return int(started.timestamp()) * 1_000_000_000
+
+
 def grafana_get(path: str) -> dict:
     """Odpowiedź JSON API Grafany; konto admina z Secretu grafana-admin."""
     data = json.loads(
@@ -170,6 +209,24 @@
         "deployment/fault-runner",
         "--timeout=30s",
     )
+    # Źródło logów żądań frontend i orders.
+    kubectl(
+        "wait",
+        "-n",
+        "loadgen",
+        "--for=condition=Available",
+        "deployment/locust",
+        "--timeout=30s",
+    )
+    # Źródło logów detektora.
+    kubectl(
+        "wait",
+        "-n",
+        "aiops",
+        "--for=condition=Available",
+        "deployment/anomaly-detector",
+        "--timeout=30s",
+    )
 
 
 def test_grafana_has_loki_datasource():
@@ -180,6 +237,24 @@
     assert health["status"] == "OK", health
 
 
+@pytest.mark.parametrize("service", ["frontend", "orders"])
+def test_service_logs_reach_loki(service):
+    start_ns = time.time_ns() - SERVICE_LOGS_SECONDS * 1_000_000_000
+    query = f'{{namespace="shop", container="{service}"}} | json | service="{service}"'
+    logged = [json.loads(line) for _, line in wait_for_entries(query, start_ns)]
+    assert all(LOG_FIELDS <= entry.keys() for entry in logged), logged[:3]
+
+
+def test_detector_logs_reach_loki():
+    started_ns = container_started_ns("aiops", "anomaly-detector")
+    # Godzina zapasu przed granicą retencji: linia startu mogła już wypaść z Lokiego.
+    if time.time_ns() - started_ns > (LOKI_RETENTION_SECONDS - 3600) * 1_000_000_000:
+        pytest.skip("kontener anomaly-detector działa dłużej niż retencja Lokiego")
+    entries = wait_for_entries(DETECTOR_LOGS, started_ns - 1_000_000_000)
+    logged = [json.loads(line) for _, line in entries]
+    assert all(LOG_FIELDS <= entry.keys() for entry in logged), logged[:3]
+
+
 def test_orders_errors_fault_gives_error_logs():
     # Sekunda zapasu na różnicę zegarów i zaokrąglenia znaczników czasu.
     start_ns = time.time_ns() - 1_000_000_000
```

3. Utwórz `tests/observability/test_alertmanager.py` dokładnie z tą treścią. Decyzje: konfiguracja z `config.original` (to, co Alertmanager wczytał, nie plik wartości). Każdy odbiorca używany w drzewie tras poza `null` ma jako jedyną integrację (klucz `*_configs`) niepuste `email_configs` z `to`, `from`, `smarthost`, `require_tls` z kontraktu; inne klucze odbiorcy (metadane Alertmanagera) nie są sprawdzane. Trasa z matcherem `severity="critical"` istnieje dokładnie raz, ma `group_wait: 0s`, a temat jej e-maili zaczyna się od `[KRYTYCZNY] `. Matchery porównywane są bez spacji i cudzysłowów.

```python
# Konfiguracja Alertmanagera (T19, T25) na działającym klastrze: trasy kierują alerty
# e-mailem do Mailpit (docs/architektura.md, sekcja „Alerty”; alertmanager.config
# w deploy/observability/values/kube-prometheus-stack.yaml, stosuje make observability).
# Test czyta konfigurację wczytaną przez Alertmanagera (config.original z GET
# /api/v2/status), a nie plik wartości, więc łapie też zmianę niezastosowaną
# w klastrze. Dostarczenie e-maili sprawdza tests/e2e/test_alert_flow.py.
# Zapytania idą przez proxy API serwera (kubectl get --raw), bez port-forwardu.
# Uruchomienie: uv run --locked pytest tests/observability/test_alertmanager.py
# (kubectl z mise.toml w PATH). Kontekst: zmienna KUBE_CONTEXT, domyślnie
# kind-secure-k8s-aiops, jak w Makefile.
import json
import os
import shutil
import subprocess
from collections.abc import Iterator
from typing import Any

import pytest
import yaml

pytestmark = pytest.mark.observability

KUBE_CONTEXT = os.environ.get("KUBE_CONTEXT", "kind-secure-k8s-aiops")
# alertmanager-operated tworzy prometheus-operator niezależnie od nazwy release'u
# (jak make alertmanager).
ALERTMANAGER_PROXY = (
    "/api/v1/namespaces/monitoring/services/alertmanager-operated:9093/proxy"
)
# Odbiorca e-maili z kontraktu (docs/architektura.md, „Alerty”), nie z pliku wartości.
MAILPIT_EMAIL = {
    "to": "zespol@platforma.local",
    "from": "alertmanager@platforma.local",
    "smarthost": "mailpit.monitoring.svc:1025",
    "require_tls": False,
}
CRITICAL_PREFIX = "[KRYTYCZNY] "

type JsonObject = dict[str, Any]


def kubectl(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["kubectl", "--context", KUBE_CONTEXT, *args],
        capture_output=True,
        text=True,
        timeout=65,  # kubectl wait może czekać do 60 s.
    )
    if check and result.returncode != 0:
        command = " ".join(args)
        pytest.fail(f"kubectl {command}: kod {result.returncode}, {result.stderr}")
    return result


def routes(route: JsonObject) -> Iterator[JsonObject]:
    """Trasa i wszystkie jej podtrasy w głąb."""
    yield route
    for child in route.get("routes", []):
        yield from routes(child)


def matchers(route: JsonObject) -> list[str]:
    """Matchery trasy bez spacji i cudzysłowów, np. severity=critical."""
    return [m.replace(" ", "").replace('"', "") for m in route.get("matchers", [])]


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
        "app.kubernetes.io/name=alertmanager",
        "--timeout=60s",
    )


@pytest.fixture(scope="module")
def config() -> JsonObject:
    """Konfiguracja wczytana przez Alertmanagera."""
    path = f"{ALERTMANAGER_PROXY}/api/v2/status"
    status = json.loads(kubectl("get", "--raw", path).stdout)
    return yaml.safe_load(status["config"]["original"])


@pytest.fixture(scope="module")
def receivers(config: JsonObject) -> dict[str, JsonObject]:
    return {receiver["name"]: receiver for receiver in config["receivers"]}


def test_default_route_sends_to_mailpit(config: JsonObject) -> None:
    route = config["route"]
    assert route["receiver"] == "mailpit", route
    assert route["group_by"] == ["alertname", "service"], route


def test_every_route_receiver_is_mailpit_or_null(
    config: JsonObject, receivers: dict[str, JsonObject]
) -> None:
    used = {
        route["receiver"] for route in routes(config["route"]) if "receiver" in route
    }
    for name in sorted(used - {"null"}):
        receiver = receivers[name]
        # Jedyny kanał to e-mail do Mailpit: bez webhooków i innych integracji
        # (klucze *_configs); pozostałe klucze odbiorcy to metadane Alertmanagera.
        integrations = {key for key in receiver if key.endswith("_configs")}
        assert integrations == {"email_configs"}, receiver
        assert receiver["email_configs"], receiver
        for email in receiver["email_configs"]:
            actual = {key: email.get(key) for key in MAILPIT_EMAIL}
            assert actual == MAILPIT_EMAIL, (name, email)


def test_critical_alerts_go_to_mailpit_with_prefix(
    config: JsonObject, receivers: dict[str, JsonObject]
) -> None:
    critical = [
        route
        for route in routes(config["route"])
        if matchers(route) == ["severity=critical"]
    ]
    assert len(critical) == 1, list(routes(config["route"]))
    (route,) = critical
    assert route.get("group_wait") == "0s", route
    emails = receivers[route["receiver"]]["email_configs"]
    assert emails, route
    for email in emails:
        assert email["headers"]["Subject"].startswith(CRITICAL_PREFIX), email
```

4. Sprawdzenie (bez klastra):
   - `make lint` → zielone;
   - `mise exec -- uv run --locked pytest --collect-only -q -m observability tests | tail -n 1` → `30/154 tests collected (124 deselected) …`;
   - `mise exec -- uv run --locked pytest -q tests/observability/test_alertmanager.py` bez klastra → `3 errors` z `Klaster kind-secure-k8s-aiops niedostępny (make up)`.

### Task 3: Cel make test
**Commit:** feat(make): make test z e2e, obserwowalnością i bezpieczeństwem, JUnit i HTML w reports/ (T27)

**Files:**
- Modify: `Makefile`

1. Linia 26 (`.PHONY`): wstaw `test` między `test-security` a `status`. Reszta linii bez zmian.
2. Po celu `test-security` (linie 148–155) i pustej linii za nim, przed komentarzem `# Stan platformy: węzły, release'y Helm i pody we wszystkich namespace'ach.`, wstaw poniższy blok i jedną pustą linię za nim. Linie poleceń zaczynają się tabulatorem, kontynuacja dwoma tabulatorami.

```make
# Wszystkie testy na klastrze z make up (T27) w jednym przebiegu pytest i w tej kolejności: przepływ alertu
# (tests/e2e), obserwowalność (tests/observability) i bezpieczeństwo (tests/security). E2e idzie pierwsze, bo wymaga
# alertów orders bez niedawnej aktywności, a testy logów i bezpieczeństwa same wywołują PodRestarts, anomalie
# i PolicyDeniedConnections. Start po rozgrzewce detektora (aiops_model_ready = 1 dla obu usług), kolejny przebieg
# najwcześniej 30 min po końcu poprzedniego; inaczej testy e2e padają z godziną, po której można ponowić.
# Wyniki: reports/junit-test.xml (z opóźnieniami e-maili we właściwościach email_delay_seconds:<alert>)
# i reports/test.html; stare wyniki znikają przed przebiegiem.
test:
	@mkdir -p reports && rm -f reports/junit-test.xml reports/test.html
	KUBE_CONTEXT='$(KUBE_CONTEXT)' uv run --locked pytest tests/e2e tests/observability tests/security \
		--junitxml=reports/junit-test.xml --html=reports/test.html --self-contained-html
```

3. Sprawdzenie: `make -n test` wypisuje dokładnie:

```text
mkdir -p reports && rm -f reports/junit-test.xml reports/test.html
KUBE_CONTEXT='kind-secure-k8s-aiops' uv run --locked pytest tests/e2e tests/observability tests/security \
	--junitxml=reports/junit-test.xml --html=reports/test.html --self-contained-html
```

### Task 4: Dokumentacja
**Commit:** docs: make test, e2e przepływu alertu i nowe testy obserwowalności (T27) w README, architekturze i modelu zagrożeń

**Files:**
- Modify: `README.md`
- Modify: `docs/architektura.md`
- Modify: `docs/bezpieczenstwo.md`

Każda zmiana podaje pełną nową treść linii; znajdź linię po podanym początku, numer jest pomocniczy.

1. `README.md`:
   - linię 73 (`Testy na działającym klastrze (…`) zastąp:

```text
Testy na działającym klastrze (`make test`, `make test-security` i `tests/security/mutation_check.sh` same biorą narzędzia z mise; `uv run … pytest` potrzebuje kubectl, kustomize i hubble z mise w PATH); `tests/security/test_secrets.py` działa też bez klastra:
```

   - w bloku pod nią przed linią 76 (`make test-security …`) wstaw linię z `make test`, linię 79 (`uv run --locked pytest tests/observability …`) zastąp nową treścią, a za nią wstaw linię z `tests/e2e`. Znak `#` stoi w kolumnie 45, jak w pozostałych liniach. Pełny blok po zmianie:

```bash
make test                                   # wszystkie testy na klastrze (T27): e2e, obserwowalność i bezpieczeństwo w jednym przebiegu, w tej kolejności; po rozgrzewce detektora, kolejny najwcześniej 30 min po poprzednim (inaczej e2e pada z godziną ponowienia); wyniki w reports/junit-test.xml i reports/test.html
make test-security                          # testy z markerem security: RBAC (T11), NetworkPolicy (T12, T26), Pod Security (T13), sekrety (T14); wyniki w reports/junit-security.xml i reports/security.html
bash tests/security/mutation_check.sh       # test mutacyjny (T26, ok. 3–4 min): bez shop/default-deny musi paść test poda bez reguły; polityka wraca na końcu, logi w reports/mutation-check/
uv run --locked pytest tests/security       # te same testy bez raportów: konta usług, role zespołu, przepływy, pod bez reguły, odrzucenie poda uprzywilejowanego, securityContext podów, brak wartości sekretów w deploy/, gitleaks na historii HEAD
uv run --locked pytest tests/observability  # metryki (T16, T27): każdy cel Prometheusa w stanie up, cele aplikacji, Hubble, reguły service:* (ok. 1 min, ruch z fault-runner spike); logi i zdarzenia (T17, T27): źródło Loki w Grafanie, logi JSON frontend, orders i detektora, ERROR orders po fault errors, BackOff po dwóch fault crash (ok. 1 min; orders restartuje się dwa razy, e-mail PodRestarts); Alertmanager (T27): trasy tylko do Mailpit, temat [KRYTYCZNY] alertów krytycznych; ruch Locust (T18): okres ok. 30 min, pomijany przez pierwsze 65 min Locusta; dashboardy (T22): trzy dashboardy z tagiem secure-k8s-aiops, zapytania paneli bez błędu, dane paneli Platformy (do 3 min po make up); detektor (T24): etykieta service metryk aiops_*, gotowość po rozgrzewce (ten test pomijany przez TRAIN_WINDOW + 2 min od startu kontenera), zapytanie Lokiego o zdarzenia Warning
uv run --locked pytest tests/e2e            # przepływ alertu (T27): S1 → e-mail AnomalyDetected orders, potem skan intrudera jak S7 → e-maile PolicyDeniedConnections i [KRYTYCZNY] IncidentConfirmed orders, każdy do 5 min; pada przed awarią, gdy model orders nie jest gotowy albo ten sam alert orders był niedawno aktywny
```

   - na końcu akapitu w linii 131 (`Alertmanager wysyła każdy alert e-mailem do Mailpit: …`) po `[docs/architektura.md](docs/architektura.md#alerty).` dopisz po spacji:

```text
Cały przepływ do e-maila (S1 → `AnomalyDetected`, skan intrudera → `PolicyDeniedConnections` i `[KRYTYCZNY] … IncidentConfirmed` z `deploy/observability/hybrid-alert-rules.yaml`) sprawdza `tests/e2e/test_alert_flow.py` w `make test`.
```

2. `docs/architektura.md`:
   - linię 256 (`Test: `tests/observability/test_metrics.py` …`) zastąp:

```text
Test: `tests/observability/test_metrics.py` (marker `observability`); na działającym klastrze `uv run --locked pytest tests/observability/test_metrics.py`. Sprawdza `up` = 1 dla frontend i orders, stan `up` każdego aktywnego celu scrape'u (`GET /api/v1/targets?state=active`, do 2 min na pierwszy scrape) wraz z obecnością zadań `frontend`, `orders`, `anomaly-detector`, `hubble-metrics`, `kube-state-metrics` i `apiserver` (T27), obecność `hubble_flows_processed_total` i skończoną wartość każdej reguły z tabeli dla obu usług przy ruchu z `fault-runner spike`.
```

   - linię 265 (`Test: `tests/observability/test_logs.py` …`) zastąp:

```text
Test: `tests/observability/test_logs.py` (marker `observability`); na działającym klastrze `uv run --locked pytest tests/observability/test_logs.py`. Sprawdza źródło Loki w Grafanie (`/api/datasources/uid/loki/health`), logi JSON z polami kontraktu (T27): frontend i orders z ostatnich 5 min (ruch Locusta) i anomaly-detector od startu kontenera (pomijany, gdy kontener działa dłużej niż 71 h, bo Loki trzyma logi 72 h), logi `level="ERROR"` orders po `fault-runner fault errors` (zapytanie z kryterium T17 i etykieta `level`) oraz zdarzenie `BackOff` po dwóch `fault-runner fault crash`. Test restartuje orders dwa razy, jak S5, więc alert PodRestarts wysyła e-mail.
```

   - po akapicie z linii 389 (`Surowe próbki Prometheusa i czasy z Mailpit pokazują, …`), przed pustą linią i nagłówkiem `## Dashboardy`, wstaw pustą linię i akapit:

```text
Testy (T27): `tests/observability/test_alertmanager.py` (marker `observability`) czyta konfigurację wczytaną przez Alertmanagera (`config.original` z `GET /api/v2/status`). Sprawdza trasę główną (odbiorca `mailpit`, `group_by: [alertname, service]`) i to, że jedyną integracją każdego odbiorcy tras poza `null` jest e-mail na adresy i serwer SMTP wyżej. Sprawdza też trasę `severity="critical"` (`group_wait: 0s`, temat z prefiksem `[KRYTYCZNY]`). `tests/e2e/test_alert_flow.py` (marker `e2e`) sprawdza przepływ przez API Mailpit (`/api/v1/messages`) z limitem 5 min od pierwszego polecenia. Bierze tylko wiadomości, których nie było przed poleceniem, i rozróżnia je po `alertname` i `service` z tematu: S1 (`fault-runner fault cpu --seconds 240`, zatrzymany po e-mailu) → `AnomalyDetected` orders, potem skan intrudera jak S7 → `PolicyDeniedConnections` i `[KRYTYCZNY] … IncidentConfirmed` orders, w którego treści musi być `PolicyDeniedConnections`. Skan sam wywołuje `AnomalyDetected` orders, więc idzie po S1 i dopiero wtedy, gdy orders nie ma alertów regułowych ani flagi ML (czekanie do 5 min). Przed awarią test pada, gdy model orders nie jest gotowy (komunikat podaje koniec rozgrzewki), gdy `AnomalyDetected` orders był aktywny w ostatnich 30 min (historia z-score) albo `PolicyDeniedConnections` lub `IncidentConfirmed` orders w ostatnich 16 min. Prometheus ponawia wysyłkę rozwiązanego alertu przez 15 min, a nowy alert tej grupy mógłby wtedy czekać na `group_interval` (5 min). Komunikat podaje godzinę, po której można ponowić, a opóźnienia e-maili trafiają do właściwości JUnit `email_delay_seconds:<alert>`. Wszystkie testy na klastrze uruchamia `make test`: najpierw e2e, potem obserwowalność i bezpieczeństwo, z wynikami w `reports/junit-test.xml` i `reports/test.html`.
```

   - w linii 500 (wiersz `Makefile` w „Strukturze repozytorium”) zamień `test-security (T26); test, report (dalej)` na `test-security (T26); test (T27); report (dalej)`.
3. `docs/bezpieczenstwo.md`:
   - w linii 3 zamień `otwarte pozostają wiersze T27 (alert end-to-end) i T30 (ewaluacja detekcji).` na `otwarty pozostaje wiersz T30 (ewaluacja detekcji).`. Reszta linii (także „Stan na …”) bez zmian;
   - na końcu linii 67 (`Każdy z czterech wymogów …`) dopisz po spacji: ``Razem z testami obserwowalności i e2e uruchamia je `make test` (T27), wyniki w `reports/junit-test.xml` i `reports/test.html`.``;
   - wiersze W4 (linia 74), Z1 `wykrycie: …` (linia 83) i Z7 `alert krytyczny IncidentConfirmed …` (linia 105) zastąp, w tej kolejności:

```text
| W4 Test niedozwolonego połączenia | default-deny w shop, loadgen i aiops z jawną listą przepływów; odrzucenie widoczne w Hubble; alert `PolicyDeniedConnections` | T12, T19, T26, T27 | `tests/security/test_network_policies.py::test_intruder_to_orders_is_denied`, `::test_intruder_to_unlisted_pod_is_denied`, `::test_hubble_shows_policy_denied_intruder_to_orders`; `tests/security/mutation_check.sh`; `tests/e2e/test_alert_flow.py::test_intruder_scan_sends_policy_denied_email` (e-mail w Mailpit najwyżej 5 min po starcie skanu) | działa |
| Z1 | wykrycie: alert `PolicyDeniedConnections`, cecha ML `service:policy_drops:rate1m` | T19, T24, T27 | `tests/e2e/test_alert_flow.py::test_intruder_scan_sends_policy_denied_email` (skan intrudera jak S7 → e-mail w Mailpit najwyżej 5 min), `::test_intruder_scan_sends_incident_confirmed_email` (ten sam skan → flaga ML orders razem z alertem regułowym) | działa |
| Z7 | alert krytyczny `IncidentConfirmed` tylko przy zgodzie reguł i ML | T25, T27 | `tests/rules/incident-confirmed.test.yaml` (`promtool test rules` w `make manifests`: alert `pending`, alert innej usługi ani nieświeża flaga ML nie dają incydentu); `tests/e2e/test_alert_flow.py::test_intruder_scan_sends_incident_confirmed_email` (skan intrudera po powrocie orders do stanu bazowego → e-mail `[KRYTYCZNY]` najwyżej 5 min, w treści `PolicyDeniedConnections`) | działa |
```

4. Sprawdzenie: `make lint` → zielone; `git -c core.fileMode=false diff --stat` w tym Tasku → tylko trzy pliki.

## Critical files & anchors

- `tests/observability/test_logs.py`: wzory dla e2e i nowych testów logów. `fault_runner()` (56–66), `wait_for_entries()` (84–91), `orders_status()` (94–111) jako wzór `container_started_ns()` i `cluster()` (147–172). Nowe testy stoją za `test_grafana_has_loki_datasource` (175–180).
- `tests/observability/test_anomaly_detector.py`: `detector_container()` (71–110) i `READY_MARGIN_SECONDS` (40) to reguła końca rozgrzewki, którą powtarza `detector_ready_at()`.
- `chaos/run.py`: `SCAN` (64–75) i `SCENARIOS` z S1 (123) to mechanizm skanu i S1 kopiowany do e2e.
- Na `main`: `deploy/observability/values/kube-prometheus-stack.yaml` (`alertmanager.config`: odbiorcy `null`, `mailpit`, `mailpit-krytyczny`, trasa `severity = "critical"`) i `deploy/observability/hybrid-alert-rules.yaml` (adnotacja `description` z nazwami alertów regułowych). To kontrakt dla `test_alertmanager.py` i dla sprawdzenia treści e-maila `IncidentConfirmed`.
- `Makefile`: `.PHONY` (26) i `test-security` (148–155) to wzór celu `test`.

## Verification

Korzeń repozytorium, gałąź `t27-testy-obserwowalnosci-e2e` z Taskami 1–4. Każdy blok uruchom w całości jako `bash` z heredoc, jak niżej; `-e` przerywa blok przy pierwszym błędzie, a bloki, w których pytest ma zwrócić 1, go nie mają. Jeśli którakolwiek liczba albo linia się nie zgadza, zatrzymaj się i zgłoś wynik.

Funkcje pomocnicze, które bloki 3–5 wklejają na początku (oznaczone `# POMOCNICZE`):

```bash
K="mise exec -- kubectl --context kind-secure-k8s-aiops"
# Wartość pierwszej serii zapytania PromQL albo "brak".
prom() {
  $K get --raw "/api/v1/namespaces/monitoring/services/prometheus-operated:9090/proxy/api/v1/query?query=$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$1")" \
    | python3 -c 'import json, sys; r = json.load(sys.stdin)["data"]["result"]; print(r[0]["value"][1] if r else "brak")'
}
# Liczniki, pełne komunikaty porażek, błędów i pominięć oraz właściwości z pliku JUnit $1.
junit() {
  python3 - "$1" <<'PY'
import sys
import xml.etree.ElementTree as ET

suite = ET.parse(sys.argv[1]).getroot().find("testsuite")
print({key: suite.get(key) for key in ("tests", "failures", "errors", "skipped")})
for case in suite.iter("testcase"):
    for kind in ("failure", "error", "skipped"):
        for node in case.findall(kind):
            print(kind.upper(), case.get("name"), "-", node.get("message"))
for prop in suite.findall("properties/property"):
    print("PROPERTY", prop.get("name"), prop.get("value"))
PY
}
```

1. Bez klastra:
   - `make lint && make unit` → zielone;
   - `mise exec -- uv run --locked pytest --collect-only -q tests/e2e tests/observability tests/security | tail -n 1` → `154 tests collected …`, a `… | head -n 3` daje trzy testy e2e w kolejności z Tasku 1;
   - `-m e2e tests`, `-m observability tests`, `-m security tests` z `--collect-only -q` → `3/154 …`, `30/154 …`, `121/154 …`;
   - `make -n test` → trzy linie z Tasku 3;
   - `git -c core.fileMode=false diff --stat origin/main` → tylko pliki z Tasków 1–4 i plan w `docs/plans/`; `git log --summary origin/main.. | grep -c 'mode change'` → `0`.
2. Świeży klaster:

   ```bash
   bash -euo pipefail <<'EOF'
   docker info >/dev/null
   if mise exec -- kind get clusters 2>/dev/null | grep -qx secure-k8s-aiops; then
     echo "Klaster secure-k8s-aiops istnieje: make down tylko za zgodą użytkownika"
     exit 3
   fi
   make up
   EOF
   ```

   - Kod 3: zapytaj użytkownika, czy można usunąć klaster (`make down` kasuje dane Prometheusa, Lokiego i Mailpit). Za zgodą: `make down`, potem powtórz blok. Bez zgody zatrzymaj się.
   - Kod 0: klaster gotowy; od razu przejdź do kroku 3, bo detektor jeszcze się rozgrzewa.
3. Ścieżka warunku wstępnego przed końcem rozgrzewki (decyzja właściciela: `pytest.fail`, bez bodźca):

   ```bash
   bash -uo pipefail <<'EOF'
   # POMOCNICZE
   mkdir -p reports
   t0=$(date -u +%Y-%m-%dT%H:%M:%SZ)
   before=$(prom 'sum(hubble_drop_total{source_namespace="intruder"})')
   mise exec -- uv run --locked pytest tests/e2e -q --junitxml=reports/t27-przed-rozgrzewka.xml >/dev/null
   echo "kod pytest $?"
   sleep 45
   echo "odrzucenia intrudera: $before -> $(prom 'sum(hubble_drop_total{source_namespace="intruder"})')"
   echo "starty awarii: $($K -n shop logs deploy/orders --since-time="$t0" | grep -c 'fault started' || true)"
   junit reports/t27-przed-rozgrzewka.xml
   EOF
   ```

   - `kod pytest 1`; `{'tests': '3', 'failures': '1', 'errors': '2', 'skipped': '0'}`;
   - `FAILURE test_s1_sends_anomaly_detected_email - Failed: model orders nie jest gotowy (aiops_model_ready): rozgrzewka detektora trwa do HH:MM:SS UTC. Ponów po HH:MM:SS UTC.`;
   - dwa `ERROR test_intruder_scan_sends_… - failed on setup with "Failed: model orders nie jest gotowy (aiops_model_ready): rozgrzewka detektora trwa do …"`;
   - `odrzucenia intrudera: X -> X` (ta sama wartość, na świeżym klastrze `brak -> brak`) i `starty awarii: 0`: żaden bodziec nie wystartował.
4. Rozgrzewka i pełny przebieg (kryterium akceptacji):

   ```bash
   bash -euo pipefail <<'EOF'
   # POMOCNICZE
   for i in $(seq 50); do
     v=$(prom 'sum(aiops_model_ready)')
     [ "$v" = "2" ] && break
     sleep 60
   done
   [ "$v" = "2" ] || { echo "sum(aiops_model_ready)=$v po 50 min"; exit 1; }
   # Test gotowości detektora wymaga TRAIN_WINDOW + 2 min od startu kontenera.
   sleep 180
   mkdir -p reports
   start=$(date +%s)
   set +e
   make test 2>&1 | tee reports/t27-make-test.txt
   rc=${PIPESTATUS[0]}
   set -e
   echo "kod make test: $rc; czas: $(( $(date +%s) - start )) s"
   junit reports/junit-test.xml
   grep -c test_intruder_scan_sends_incident_confirmed_email reports/test.html
   $K -n intruder exec deploy/intruder -- ls /tmp
   [ "$rc" = 0 ]
   EOF
   ```

   - `kod make test: 0`; `{'tests': '154', 'failures': '0', 'errors': '0', 'skipped': '1'}`, a bez internetu w klastrze `'skipped': '6'`;
   - `SKIPPED` tylko dla `test_frontend_rate_oscillates_with_30_minute_period` (Locust krócej niż 65 min), a bez internetu także 5 × `test_egress_to_internet_is_denied[…]`;
   - trzy linie `PROPERTY email_delay_seconds:AnomalyDetected …`, `…:PolicyDeniedConnections …`, `…:IncidentConfirmed …`, każda wartość ≤ 300. Wcześniejsze pomiary z osobnych okien to ok. 154–194, 128 i 100 s; ten krok jest pierwszym pomiarem sekwencji S1 → skan na `main`;
   - `grep -c` → co najmniej 1; w `/tmp` intrudera nie ma `t27-scan.run`;
   - czas `make test` i opóźnienia zapisz do opisu PR.
5. Ścieżka warunku wstępnego po pełnym przebiegu, najpóźniej 5 min po końcu kroku 4, żeby skan i S1 z kroku 4 były jeszcze w oknach 16 i 30 min:

   ```bash
   bash -uo pipefail <<'EOF'
   # POMOCNICZE
   t0=$(date -u +%Y-%m-%dT%H:%M:%SZ)
   before=$(prom 'sum(hubble_drop_total{source_namespace="intruder"})')
   mise exec -- uv run --locked pytest tests/e2e -q --junitxml=reports/t27-po-przebiegu.xml >/dev/null
   echo "kod pytest $?"
   sleep 45
   echo "odrzucenia intrudera: $before -> $(prom 'sum(hubble_drop_total{source_namespace="intruder"})')"
   echo "starty awarii: $($K -n shop logs deploy/orders --since-time="$t0" | grep -c 'fault started' || true)"
   junit reports/t27-po-przebiegu.xml
   EOF
   ```

   - `kod pytest 1`; `{'tests': '3', 'failures': '1', 'errors': '2', 'skipped': '0'}`;
   - `FAILURE test_s1_sends_anomaly_detected_email - Failed: AnomalyDetected orders aktywny o HH:MM:SS UTC: S1 wymaga 30 min bez anomalii orders (historia z-score detektora). Ponów po HH:MM:SS UTC.`;
   - dwa `ERROR test_intruder_scan_sends_… - failed on setup with "Failed: PolicyDeniedConnections orders aktywny o HH:MM:SS UTC: nowy e-mail tej grupy mógłby czekać na group_interval Alertmanagera. Ponów po HH:MM:SS UTC."`;
   - `odrzucenia intrudera: X -> X` i `starty awarii: 0`.

## Po dostarczeniu (GitHub)

Wykonuje główny agent po Verification i po code review bez CRITICAL/HIGH.

1. PR z gałęzi `t27-testy-obserwowalnosci-e2e` do `main`, tytuł „T27 · Testy obserwowalności i e2e przepływu alertu”, w treści `Closes #27`. Opis podaje:
   - decyzje właściciela z 2026-12-11 (IncidentConfirmed ze skanu intrudera, `pytest.fail` przy warunkach wstępnych);
   - kolejność `make test` i w module e2e z powodami (świeże grupy alertów, stan bazowy orders przed skanem);
   - wyniki kroków 3–5 Verification: liczniki z `junit`, trzy opóźnienia, czas `make test` oraz komunikaty `FAILURE`/`ERROR` warunków wstępnych.
2. Komentarz w #28: „T27: `make test` = `uv run --locked pytest tests/e2e tests/observability tests/security` z `--junitxml=reports/junit-test.xml --html=reports/test.html --self-contained-html`. Uruchamiaj po rozgrzewce detektora (`sum(aiops_model_ready)` = 2), przed `chaos/run.py`. Testy e2e padają, gdy model orders nie jest gotowy, gdy `AnomalyDetected` orders był aktywny w ostatnich 30 min albo `PolicyDeniedConnections` lub `IncidentConfirmed` orders w ostatnich 16 min. `test_frontend_rate_oscillates_with_30_minute_period` jest pomijany przez pierwsze 65 min Locusta. Mailpit, Alertmanager, Prometheus i Loki idą przez proxy API serwera; Grafana przez `localhost:3000`.”
3. Komentarz w #31: „T27: wyniki `make test` są w `reports/junit-test.xml` (testsuite `pytest`; opóźnienia e-maili e2e we właściwościach testsuite `email_delay_seconds:AnomalyDetected`, `:PolicyDeniedConnections`, `:IncidentConfirmed`) i `reports/test.html`.”

## Assumptions & contingencies

- Decyzje właściciela z 2026-12-11: `IncidentConfirmed` w T27 ze skanu intrudera jak S7, osobnym testem; niespełniony warunek wstępny e2e to `pytest.fail`.
- „Logi każdej usługi” = frontend, orders i anomaly-detector; test detektora jest pomijany tylko dla kontenera starszego niż 71 h (retencja Lokiego), zgodnie z konwencją testów obserwowalności.
- Baza gałęzi to `main` z PR #82, nie lokalna `delivery/t25-incident-confirmed`.

Plan awaryjny:
- **`kubectl wait … -l app.kubernetes.io/name=alertmanager` → `no matching resources found`:** w `test_alert_flow.py` i `test_alertmanager.py` zamień to oczekiwanie na `pod/alertmanager-kube-prometheus-stack-alertmanager-0` (nazwa z planu T25), bez `-l`.
- **`test_every_scrape_target_is_up` pada na świeżym klastrze:** zatrzymaj się i zgłoś listę `job instance: health lastError`. Nie wykluczaj celów i nie wydłużaj czekania.
- **Pada test z `test_alertmanager.py`:** zapisz `$K get --raw /api/v1/namespaces/monitoring/services/alertmanager-operated:9093/proxy/api/v2/status | python3 -c 'import json,sys; print(json.load(sys.stdin)["config"]["original"])'`, zatrzymaj się i zgłoś. Nie luzuj asercji.
- **`KeyError` na `To`, `HTML` albo `Text` wiadomości Mailpit:** zatrzymaj się i zgłoś odpowiedzi `$K get --raw '/api/v1/namespaces/monitoring/services/mailpit:8025/proxy/api/v1/messages?limit=1'` i `…/api/v1/message/<ID>` tej wiadomości.
- **Brak e-maila w 300 s:** zatrzymaj się i zgłoś komunikat testu (lista nowych tematów) oraz `ALERTS{alertname="<alert>", service="orders"}` z ostatnich 10 min (`query_range` krok 15 s). Nie podnoś limitu i nie dodawaj ponowień.
- **`orders bez stanu bazowego po 300 s`:** zgłoś `ALERTS{service="orders"}` i `aiops_anomaly{service="orders"}` z ostatnich 10 min. Nie wydłużaj czekania.
- **Przyszedł e-mail `PolicyDeniedConnections`, ale nie `IncidentConfirmed`, albo jego treść nie wymienia `PolicyDeniedConnections`:** to wynik o T25 (Z7). Zgłoś `aiops_anomaly{service="orders"}` i `ALERTS{alertname=~"PolicyDeniedConnections|IncidentConfirmed", service="orders"}` z okna skanu. Nie zmieniaj reguł ani tras.
- **Fixture `scan` pada na `IncidentConfirmed orders aktywny o …` w tym samym przebiegu co S1** (HighCPU wystrzelił w S1): to zachowanie wybrane przez właściciela. Powtórz `make test` po godzinie z komunikatu (S1 wymaga wtedy 30 min). Jeśli zdarzy się drugi raz z rzędu, zatrzymaj się i zgłoś.
- **Błąd teardown `skan intrudera działa 15 s po usunięciu /tmp/t27-scan.run` albo `skan intrudera: kod …`:** zgłoś komunikat i `$K -n intruder exec deploy/intruder -- ls -la /tmp`. Nie wydłużaj czekania.
- **`make up` pada na zajętym porcie (`address already in use`):** zwolnij port 8080, 3000 albo 8025 na `127.0.0.1` i powtórz.

## Open review findings

Plan Review (openai-codex/gpt-6.2-sol, round 2 of 3) found no blockers. These concerns remain open and do not block approval: decide on them when you approve the plan. The plan-review plugin wrote this section; any later review of the plan replaces it.

- [concern] Task 1 — scan fixture and wait_for_orders_baseline(): The fixture checks recent alerts before waiting for S1 to settle. S1 can produce IncidentConfirmed during that wait if HighCPU reaches firing while the ML flag is still set. A subsequent zero flag and empty ALERTS result also do not clear S1 samples from the detector's 30-minute rolling history. Fix: Check alert quiet windows after baseline recovery and immediately before starting the scan. Specify how to isolate the scan from S1's detector history and how to finish verification if S1 itself triggers IncidentConfirmed; rerunning the same sequence can recreate the conflict.
- [concern] Task 1 — GROUP_QUIET_SECONDS: The 16-minute window accounts for Prometheus resending resolved alerts, but not for Alertmanager retaining the group until its next flush. On merged main, both relevant routes use a 5-minute group interval, so a group can still delay a notification after the precondition passes. Fix: Account for both the resend period and the group flush interval, or verify that the relevant Alertmanager group has cleared. Derive the retry time from the same condition.
- [concern] Task 1 — wait_for_email() and check_delivery(): An email arriving between the mailbox snapshot and the first command is treated as new, and its negative delay passes the upper-bound assertion. Polling can also overrun the deadline by a sleep and a 65-second API call. Fix: Require the receipt timestamp to fall within the stimulus window and bound polling calls and sleeps by the remaining monotonic time. Keep reporting Mailpit's receipt delay in JUnit.
- [concern] Task 1 — scan fixture cleanup: Deleting and immediately recreating the shared /tmp/t27-scan.run file does not establish that an interrupted loop has exited. The old loop can see the recreated file, continue running, and later remove the new run's flag. Teardown can also leave the local child unreaped if flag removal fails or the child is killed after a timeout. Fix: Give each run its own stop flag, prevent overlapping runs on the same test cluster, and ensure the local subprocess is reaped even if remote cleanup fails.
- [concern] Task 2 — test_every_route_receiver_is_mailpit_or_null() and test_critical_alerts_go_to_mailpit_with_prefix(): The tests never check that the receiver named null has no integrations. They also check that a critical route exists, not that it wins: an earlier matching route can divert critical alerts while all three configuration tests pass. Fix: Check that the null receiver has no integrations and verify the effective route for a representative IncidentConfirmed alert.
- [concern] Task 3 and Verification step 2 — cluster safeguards: The new target injects faults into the selected KUBE_CONTEXT, but the plan has no guard against a shared or remote target. In Verification step 2, a failed kind lookup is treated like an absent cluster; make up can then reuse and modify an existing cluster without the planned consent check. Fix: Require a verified, dedicated local test cluster before running the fault-injecting suite. Distinguish a successful lookup with no matching cluster from a lookup failure, and abort on the latter.
- [concern] Verification steps 3 and 5 — proof that no stimulus ran: The orders log pipeline masks kubectl failures with `|| true`, so a failed log read can print the expected zero. Step 5's two Hubble snapshots can also differ because of delayed samples from the preceding security tests, even when the rejected e2e run sent no traffic. Fix: Require a successful log read before counting starts. Verify absence of new denied flows in the rejected run's time window, or establish that earlier traffic has settled before taking the counter baseline.
- [concern] Prerequisite and Verification step 1 — Git mode checks: Filtering for `mode change` misses newly added files staged as `create mode 100755`. Also, `grep -c` exits 1 when it prints the expected zero, so it is not a successful assertion under `bash -e`. Fix: Check staged modes for both existing and newly added paths, require new Python and Markdown files to be 100644, and make the assertion return success when no unexpected modes are present.
