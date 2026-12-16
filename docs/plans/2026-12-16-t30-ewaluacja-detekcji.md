# T30 · Ewaluacja detekcji: reguły vs ML vs hybryda (issue #30)

## Context

Issue #30 (T30, R4 AI/ML, Sprint 4, MVP; zależności T21, T24 i T25 są zamknięte). Cel: liczby, które pokazują jakość detekcji i wartość ML względem reguł. Zakres z issue:
- `python -m aiops.evaluate --run reports/runs/<id>`: alerty z Prometheusa (`ALERTS`) w oknie przebiegu; detektory `rules`, `ml`, `hybrid-or` (dowolny alert), `hybrid-and` (`IncidentConfirmed`);
- definicje: wykrycie = początek alertu w [start, end + 5 min], opóźnienie = początek alertu − start, fałszywy alarm = początek alertu poza wszystkimi oknami [start − 1 min, end + 5 min];
- miary: recall na scenariusz, precision, F1, średnie opóźnienie, fałszywe alarmy na godzinę → `detection-report.md` i `.json` w katalogu przebiegu;
- krok ewaluacji w `e2e.yml` (T28).

Kryteria akceptacji: raporty dla co najmniej 2 pełnych przebiegów S1–S7; wnioski mówią, które scenariusze gubi każdy detektor i dlaczego.

### Decyzje właściciela (2026-12-16, odpowiedzi w planowaniu)

1. **Okna domknięte, jak w issue.** `aiops.evaluation` i `aiops.score` zmieniają `<` na `<=` (wykrycie w [start, end + 5 min], okno fałszywego alarmu [start − 1 min, end + 5 min]); test „koniec + 5 min” zmienia oczekiwanie. Notebook `aiops/notebooks/01-prototyp.ipynb` (T09) zostaje bez zmian, z oknami prawostronnie otwartymi; różnicę opisuje `docs/detekcja.md`. Liczby T23 w `docs/detekcja.md` są przeliczane.
2. **Krok w `e2e.yml` należy do T28.** T28 jest otwarte (PR #90 zamknięty bez scalenia), pliku `.github/workflows/e2e.yml` nie ma. T30 dostarcza CLI i opis gotowego kroku w `docs/architektura.md`; komentarz w #28 z krokiem dodaje właściciel po scaleniu.
3. **IsolationForest offline.** Oba przebiegi T30 są też oceniane offline: `aiops.export` + `aiops.score` z IsolationForest p99,5 i kroczącym z-score p99,5. Wyniki stoją obok alertów z klastra.
4. **Alert detektora = okres z co najmniej jednym alertem.** Alerty `firing` źródeł detektora dla tej samej usługi, które się nakładają albo stykają, tworzą jeden alert detektora (jak „stałe progi” w notebooku: OR stanów reguł). Przykład: `HighMemory` i `AnomalyDetected` orders w S2 to jeden alert hybrid-or.
5. **Wiersz Z2 w `docs/bezpieczenstwo.md` dostaje stan „działa”**, a test to ewaluacja detektora ml z dopiskiem, że S1–S7 nie zawierają eksfiltracji.

### Ustalone fakty (sprawdzone 2026-12-16)

- **Repozytorium:** HEAD `t29-overlay-cloud` (`3e551c2`), drzewo czyste, `core.fileMode=false`. Zdalny `main` = `3a55760` (T29, squash #92) ma drzewo identyczne z HEAD; lokalne `origin/main` (`9141a11`) jest nieaktualne. Numery linii w planie pochodzą z tego drzewa. Issue #30 nie ma komentarzy.
- **Klaster:** Docker 29.10 działa, klastra kind nie ma; danych Prometheusa z T23–T25 już nie ma (retencja 3 dni, `deploy/observability/values/kube-prometheus-stack.yaml:22`).
- **Pakiet `aiops`:** `evaluation.py` ma okna prawostronnie otwarte (`<` w liniach 141 i 171, godziny w linii 180); importują z niego tylko `score.py` i testy (`test_model.py`: `alert_state`). `score.py`: `_outside` (173–191, `scored_to + STEP`), `_window_share` (194–197), komentarz okna (151). `prometheus.py` ma tylko `query_range`; `export.py:21`: `DEFAULT_PROMETHEUS_URL = "http://localhost:9090"`. `aiops/tests`: 143 testy, `--import-mode=importlib`. `make unit` = `uv run --locked pytest`; `make lint` = ruff 0.17.3 (E4, E7, E9, F), formatuje też bloki python w `.md`, także w `docs/plans/`.
- **Notebook 01:** recall = wykryte / 7, precision = alerty w oknach / wszystkie alerty, F1; „stałe progi” = OR stanów reguł usługi; okna prawostronnie otwarte.
- **Alerty:** grupy `rules-baseline`, `ml-anomaly`, `hybrid-incident` co 30 s, z różną fazą (przebieg T25: ml :19,013, reguły :23,475, hybryda :24,822), więc próbki `ALERTS` mają czas z dokładnością do ms. Etykiety: reguły `detector="rules"`, `AnomalyDetected` `detector="ml"`, `IncidentConfirmed` `detector="hybrid"`, każdy z `service`; alerty stanu detektora mają `component="anomaly-detector"` bez `detector`. Watchdog z chartu działa zawsze (`docs/architektura.md:377`). Niescalony plan T25 (`git show 8555e18`) liczył epizody z surowych próbek `ALERTS[Ns]` z granicą 45 s; okresy alertów przebiegu T25 są w `reports/t25-s1-s7-20261206T184915Z-hybryda.json`.
- **Szkic kodu i skryptów z planu** (kopia `aiops/` poza repozytorium, `.venv` i ruff repozytorium):
  - ruff czysty (także bloki python planu); `pytest -W error aiops/tests` → 181 passed (143 + 38 nowych); łaty Tasków 1–2 przechodzą `git apply --check`; skrypty sprawdzone z atrapami (`kubectl`, `chaos/run.py`, port-forward, `httpx.MockTransport`), także domyślna obsługa SIGINT w procesie potomnym skryptu przebiegów startowanego przez `nohup … &`.
  - Przeliczenie T23 z oknami domkniętymi (`aiops/data/t23-s1-s7.parquet` wobec `reports/t23/run-*.json`): IsolationForest p95 ma 2 zamiast 3 fałszywych alarmów (1,18 zamiast 1,77 na godzinę), bo alert frontend z 11:52:15 UTC (koniec S1 + 5 min) trafia do okna S1; `scored_share` okna S5 87,50% → 88,24% we wszystkich trzech raportach; reszta bez zmian.
  - Podgląd na okresach alertów T25 (wariant reguły z gałęzi delivery): rules 5 z 7 (gubi S1 i S6), F1 0,83, 122 s; ml 7 z 7, 145 s; hybrid-or 7 z 7, 108 s; hybrid-and 5 z 7, 142 s; bez fałszywych alarmów.
  - `diagnoza_offline.py` na `t23-s1-s7`: IsolationForest p99,5 ma w S1 maksimum wynik/próg 0,98, w S4 1,06 przez jeden krok, a w S3, S5 i S7 kluczowa cecha jest stała w rozgrzewce; z-score ma w każdym oknie co najmniej 4 kroki z flagą.
- **Konwencje:** gałąź `txx-krotki-opis`, PR z `Closes #30`, commity `typ(zakres): opis (T30)`, squash; dokumentacja po polsku z przecinkiem dziesiętnym; dowód kryteriów w komentarzu w issue (`docs/karta-projektu.md:163-167`); `reports/` i `aiops/data/` są w `.gitignore`.

### Stan docelowy

- `uv run --locked python -m aiops.evaluate --run reports/runs/<id>` zapisuje `detection-report.json` i `detection-report.md` w katalogu przebiegu i wypisuje Markdown: miary czterech detektorów, wykrycia według scenariusza z alertami tylko `pending` przy niewykryciu i listę alertów detektorów. Kod 1 przy błędzie plików, Prometheusa albo braku danych przebiegu.
- `aiops.evaluation` i `aiops.score` liczą okna domknięte; `Evaluation` ma `recall`, `precision`, `f1` i `mean_delay`, a raport `aiops.score` pola `recall`, `precision`, `f1` i `mean_delay_seconds`.
- Dwa pełne przebiegi S1–S7 są ocenione z klastra i offline. `docs/detekcja.md` ma sekcję „Ewaluacja na klastrze (T30)” z miarami, wykryciami według scenariusza, przyczynami niewykryć każdego detektora i wartością ML względem reguł, wypełnioną kolumnę „W klastrze” oraz przeliczone liczby T23.
- README i `docs/architektura.md` opisują CLI, kontrakt raportu i krok dla T28. Wiersz Z2 macierzy ma stan „działa”.

## Warunek wstępny (główny agent, przed startem delivery)

Polecenia z korzenia repozytorium. Przebiegi zajmują ok. 4,5 h (rozgrzewka ok. 32 min, 2 × 101 min, przerwa 30 min), więc startują przed Taskiem 1 i biegną w tle równolegle z Taskami 1–4, które nie potrzebują klastra.

1. **Gałąź** z odświeżonego `main`. Łańcuch zatrzymuje się na brudnym drzewie, błędzie `fetch` albo już istniejącej gałęzi:

```bash
test -z "$(git status --porcelain)" && git fetch origin \
  && ! git show-ref --verify --quiet refs/heads/t30-ewaluacja-detekcji \
  && git switch -c t30-ewaluacja-detekcji origin/main \
  && git log --oneline -1 \
  && git diff --stat 3a55760 HEAD -- aiops README.md docs/architektura.md docs/detekcja.md docs/bezpieczenstwo.md chaos/run.py deploy/observability
# HEAD = 3a55760 albo nowszy; diff --stat pusty
```

   Niepusty `diff --stat`: przeczytaj te pliki ponownie i przenieś edycje z planu na nowe numery linii; treść zmian zostaje ta sama.
2. **Klaster** (kontekst `kind-secure-k8s-aiops`):

```bash
export KUBE_CONTEXT=kind-secure-k8s-aiops
export PATH="$(mise bin-paths | tr '\n' ':')$PATH"
make doctor            # kod 0
kind get clusters      # 2026-12-16: pusto
make up                # kod 0, ok. 15 min; na istniejącym klastrze idempotentny
mkdir -p reports/t30 && git rev-parse HEAD | tee reports/t30/deployed-commit.txt   # commit, z którego zbudowano obrazy i manifesty
uv sync --locked
```

   Istniejący klaster użyj bez `make down`. Nieodpowiadający klaster: `make down && make up` tylko za zgodą użytkownika, bo kasuje dane Prometheusa.
3. **Przebiegi w tle** (ta sama powłoka co krok 2: `PATH` z mise i `KUBE_CONTEXT`). Skrypt jednorazowy (katalog `reports/` jest poza git) czeka przed każdym przebiegiem, aż oba modele detektora są gotowe, przez 30 min nie było alertu z etykietą `detector` ani flagi anomalii (ten sam warunek co przed przebiegiem T25) i od końca poprzedniego przebiegu minęło 30 min. Potem uruchamia `chaos/run.py` z identyfikatorem `t30-s1-s7-<czas UTC>`. Dzięki przerwie rozgrzewka oceny offline drugiego przebiegu (30 min przed jego startem) zaczyna się po końcu pierwszego. `chaos/run.py` zapisuje w `run.json` HEAD z chwili startu, który może już zawierać commity Tasków 1–4; kodem platformy jest `reports/t30/deployed-commit.txt`.

```bash
mkdir -p reports/t30
cat > reports/t30/przebiegi.py <<'PY'
# Przebiegi S1–S7 T30 po kolei (argument: liczba, domyślnie 2; PREVIOUS_END: koniec
# wcześniejszego przebiegu przy ponownym starcie). Przed każdym czeka (najwyżej 3 h, potem
# kod 3) na gotowe modele, 30 min bez alertów detektorów i flagi anomalii oraz 30 min od
# końca poprzedniego przebiegu. Log: "start <id>", "end <id> exit=<kod>", "done".
import json
import os
import signal
import subprocess
import sys
import time
import urllib.parse
from datetime import UTC, datetime, timedelta

# Tło bez kontroli zadań ignoruje SIGINT; orkiestrator ma dostać domyślną obsługę.
signal.signal(signal.SIGINT, signal.SIG_DFL)
CONTEXT = os.environ.get("KUBE_CONTEXT", "kind-secure-k8s-aiops")
QUERY = (
    "/api/v1/namespaces/monitoring/services/prometheus-operated:9090/proxy/api/v1/query"
)
WAIT_LIMIT = 3 * 3600
PAUSE = timedelta(minutes=30)
COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 2
previous = os.environ.get("PREVIOUS_END")
previous_end = datetime.fromisoformat(previous) if previous else None


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def query(expr: str) -> list:
    url = f"{QUERY}?query={urllib.parse.quote(expr)}"
    command = ["kubectl", "--context", CONTEXT, "get", "--raw", url]
    out = subprocess.run(
        command, capture_output=True, text=True, check=True, timeout=60
    )
    return json.loads(out.stdout)["data"]["result"]


def problem() -> str | None:
    """None, gdy można zacząć przebieg; inaczej powód czekania."""
    if previous_end is not None and datetime.now(UTC) < previous_end + PAUSE:
        return "od końca poprzedniego przebiegu nie minęło 30 min"
    ready = query("count(max by (service) (aiops_model_ready) == 1)")
    if not ready or ready[0]["value"][1] != "2":
        return "modele detektora niegotowe"
    if query('count(max_over_time(ALERTS{detector!=""}[30m]))'):
        return "alert z etykietą detector w ostatnich 30 min"
    if query("max(max_over_time(aiops_anomaly[30m])) > 0"):
        return "flaga anomalii w ostatnich 30 min"
    return None


for _ in range(COUNT):
    waited = 0
    while True:
        try:
            reason = problem()
        except (subprocess.SubprocessError, ValueError, KeyError) as exc:
            reason = f"błąd zapytania: {exc!r}"
        if reason is None:
            break
        if waited >= WAIT_LIMIT:
            print(f"{now()} nie można zacząć przebiegu po 3 h: {reason}", flush=True)
            sys.exit(3)
        print(f"{now()} czekam: {reason}", flush=True)
        time.sleep(60)
        waited += 60
    run_id = f"t30-s1-s7-{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    print(f"{now()} start {run_id}", flush=True)
    code = subprocess.run(
        [sys.executable, "chaos/run.py", "--run-id", run_id]
    ).returncode
    previous_end = datetime.now(UTC)
    print(f"{now()} end {run_id} exit={code}", flush=True)
    if code != 0:
        sys.exit(code)
print(f"{now()} done", flush=True)
PY
nohup .venv/bin/python reports/t30/przebiegi.py > reports/t30/przebiegi.log 2>&1 &
echo $! > reports/t30/przebiegi.pid
sleep 15; cat reports/t30/przebiegi.log; ps -o args= -p "$(cat reports/t30/przebiegi.pid)"
# log: "<czas> czekam: modele detektora niegotowe"; ps: .venv/bin/python reports/t30/przebiegi.py
```

   Po ok. 32 min od startu poda detektora log ma linię `<czas> start t30-s1-s7-…`, a potem linie orkiestratora (`start S1 cpu orders` …). Koniec: dwie linie `end t30-s1-s7-… exit=0` i `done`.
4. **Do linii `done`** na klastrze działa tylko ruch Locusta i przebiegi. Nie uruchamiaj `make up/deploy/down`, `make test`, `make test-security`, testów z `tests/`, `rollout restart`, poleceń w podach fault-runner i intruder ani drugiego `chaos/run.py`. Taski 1–4 i `make unit` nie dotykają klastra.

## Approach

Taski 1–3 to Python (pakiet `aiops`), Taski 4–5 to dokumentacja. Kolejność 1 → 2 → 3 → 4 → 5:
- Task 3 używa `evaluate(..., step=)`, `Run`, `load_run` i miar z Tasku 1 oraz `query_samples` i `aiops.alerts` z Tasku 2;
- Task 4 opisuje nazwy z Tasków 1–3 i przelicza T23 kodem z Tasku 1;
- Task 5 wymaga CLI z Tasku 3, tekstu z Tasku 4 i zakończonych przebiegów z warunku wstępnego.

Decyzje wspólne (kontrakt dla T28, T31 i T35; pełny opis raportu to akapit dla `docs/architektura.md` w kroku 3 Tasku 4):
- **Definicje** (oba okna domknięte): wykrycie = pierwszy początek alertu usługi docelowej w [start, end + 5 min]; fałszywy alarm = początek alertu poza wszystkimi oknami [start − 1 min, end + 5 min]; recall = wykryte / etykiety (`None` bez etykiet); precision = (alerty − fałszywe alarmy) / alerty (`None` bez alertów); F1 = 2PR / (P + R) (`None` bez etykiet, 0,0 bez alertów albo przy P + R = 0); średnie opóźnienie z wykryć. „Recall na scenariusz” to w raporcie przebiegu wykrycie albo jego brak, a w `docs/detekcja.md` liczba przebiegów z wykryciem.
- **Alerty:** surowe próbki `ALERTS{detector=~"rules|ml|hybrid"}` z (start przebiegu − 5 min, end]; epizod = próbki jednej pary (`alertname`, `service`) i stanu co najwyżej 45 s od siebie; alert detektora = scalone epizody `firing` jego źródeł tej samej usługi (epizod trwa do 30 s po ostatniej próbce). Detektory: `rules` → `rules`, `ml` → `ml`, `hybrid-or` → `rules` i `ml`, `hybrid-and` → `hybrid`. Liczą się alerty z początkiem w [`start`, `end`], godziny = `end` − `start` (`evaluate(..., step=pd.Timedelta(0))`).
- **Pokrycie danymi:** próbki Watchdog muszą pokrywać (start − 5 min, end] bez przerwy dłuższej niż 2 min (także przy brzegach), inaczej kod 1: przebieg z usuniętego klastra, częściowo spoza retencji albo z przerwą Prometheusa nie da zaniżonych wyników.
- **Diagnostyka:** `active_at_start` (alarm detektora trwający na starcie okna, także hybrid-or wchłaniający alert regułowy z okna) i `pending_only` (epizod pending nakładający się na okno, bez przejścia w firing; pomijany, gdy wynik wypada po końcu danych) wyjaśniają niewykrycia w raporcie.
- **Bez zmian:** `deploy/`, `chaos/`, `Makefile`, CI, notebooki, `pyproject.toml`, `uv.lock`, `docs/backlog.md`, `docs/karta-projektu.md`, pozostałe moduły `aiops`.

### Task 1: Okna domknięte, miary i odczyt run.json w aiops.evaluation
**Commit:** feat(aiops): domknięte okna ewaluacji, recall, precision, F1 i średnie opóźnienie (T30)

**Files:**
- Modify: `aiops/src/aiops/evaluation.py`
- Modify: `aiops/src/aiops/score.py`
- Test: `aiops/tests/test_evaluation.py`
- Test: `aiops/tests/test_score.py`

1. Testy najpierw: wprowadź zmiany z łat (każda przechodzi `git apply --check` na drzewie z warunku wstępnego). `uv run --locked pytest aiops/tests/test_evaluation.py aiops/tests/test_score.py -q` ma teraz paść (`ImportError: cannot import name 'Run'` i różnice w raporcie `aiops.score`).

```diff
--- a/aiops/tests/test_evaluation.py
+++ b/aiops/tests/test_evaluation.py
@@ -1,2 +1,3 @@
 import json
+import re
 from pathlib import Path
@@ -9,2 +10,3 @@
     Label,
+    Run,
     alert_starts,
@@ -13,2 +15,3 @@
     load_labels,
+    load_run,
     matching_label,
@@ -63,9 +66,6 @@
         ("orders", 8.5, True, False),  # koniec + 4,5 min
-        ("orders", 9, False, True),  # koniec + 5 min: otwarty (notebook; decyzja T30)
-        (
-            "orders",
-            -0.5,
-            False,
-            False,
-        ),  # start − 30 s: nie wykrycie, nie fałszywy alarm
+        ("orders", 9, True, False),  # koniec + 5 min: okno domknięte (T30)
+        ("orders", 9.5, False, True),  # po końcu + 5 min
+        ("orders", -0.5, False, False),  # start − 30 s: ani wykrycie, ani alarm
+        ("orders", -1, False, False),  # start − 1 min: okno domknięte (T30)
         ("orders", -1.5, False, True),  # przed start − 1 min
@@ -107,2 +107,3 @@
     assert matching_label(at(5.5), [S1, s2]) == S1
+    assert matching_label(at(14), [S1, s2]) == s2
     assert matching_label(at(14.5), [S1, s2]) is None
@@ -155 +156,74 @@
         load_labels(path)
+
+
+def test_measures_follow_notebook_definitions() -> None:
+    s2 = Label("S2", "memory", "orders", at(20), at(23))
+    alerts = [Alert("orders", at(1)), Alert("frontend", at(2)), Alert("orders", at(40))]
+    evaluation = evaluate(alerts, [S1, s2], at(-30), at(60))
+    assert evaluation.recall == 0.5
+    # frontend w oknie S1 nie jest wykryciem, ale nie jest też fałszywym alarmem.
+    assert evaluation.precision == 2 / 3
+    assert evaluation.f1 == pytest.approx(4 / 7)
+    assert evaluation.mean_delay == pd.Timedelta(minutes=1)
+
+
+def test_measures_without_alerts_or_labels() -> None:
+    quiet = evaluate([], [S1], at(-30), at(30))
+    assert (quiet.recall, quiet.precision, quiet.f1) == (0.0, None, 0.0)
+    assert quiet.mean_delay is None
+    unlabelled = evaluate([Alert("orders", at(1))], [], at(-30), at(30))
+    assert (unlabelled.recall, unlabelled.precision, unlabelled.f1) == (
+        None,
+        0.0,
+        None,
+    )
+
+
+def test_zero_step_counts_hours_between_range_ends() -> None:
+    evaluation = evaluate(
+        [Alert("orders", at(60))], [], at(0), at(60), step=pd.Timedelta(0)
+    )
+    assert evaluation.hours == 1.0
+    assert evaluation.alerts == [Alert("orders", at(60))]
+    with pytest.raises(ValueError, match="empty scored range"):
+        evaluate([], [], at(0), at(0), step=pd.Timedelta(0))
+
+
+RUN = {
+    "commit": "abc1234",
+    "start": "2026-12-01T10:00:00+00:00",
+    "end": "2026-12-01T11:00:00+00:00",
+}
+
+
+def test_run_is_read_from_run_json(tmp_path: Path) -> None:
+    path = tmp_path / "run.json"
+    path.write_text(json.dumps(RUN), encoding="utf-8")
+    assert load_run(path) == Run(
+        "abc1234",
+        pd.Timestamp("2026-12-01T10:00:00Z"),
+        pd.Timestamp("2026-12-01T11:00:00Z"),
+    )
+
+
+@pytest.mark.parametrize(
+    ("content", "message"),
+    [
+        ("{", "Expecting property name"),
+        ('["abc1234"]', "expected a JSON object"),
+        ('{"commit": "abc1234"}', "missing start, end"),
+        (json.dumps(RUN | {"end": None}), "run has not finished (end is null)"),
+        (
+            json.dumps(RUN | {"start": "2026-12-01T10:00:00"}),
+            "expected time with timezone",
+        ),
+        (json.dumps(RUN | {"end": RUN["start"]}), "end is not after start"),
+    ],
+)
+def test_invalid_run_json_is_reported(
+    tmp_path: Path, content: str, message: str
+) -> None:
+    path = tmp_path / "run.json"
+    path.write_text(content, encoding="utf-8")
+    with pytest.raises(ValueError, match=re.escape(f"run.json: {message}")):
+        load_run(path)
```

```diff
--- a/aiops/tests/test_score.py
+++ b/aiops/tests/test_score.py
@@ -78,2 +78,4 @@
     assert (report["false_alarms"], report["false_alarms_per_hour"]) == (0, 0.0)
+    assert (report["recall"], report["precision"], report["f1"]) == (1.0, 1.0, 1.0)
+    assert report["mean_delay_seconds"] == 60.0
     # Każdy oceniany krok ma wynik; flaga w każdym z 6 kroków skoku orders.
@@ -125,2 +127,4 @@
     assert report["false_alarms_per_hour"] == 0.5
+    assert (report["recall"], report["precision"], report["f1"]) == (0.0, 0.0, 0.0)
+    assert report["mean_delay_seconds"] is None
     assert report["detections"][0]["alert"] is None
@@ -146,3 +150,3 @@
 ) -> None:
-    # Dwa kroki bez cechy w oknie wykrycia (6 kroków okna i 10 po nim).
+    # Dwa kroki bez cechy w oknie wykrycia: 6 kroków okna, 10 po nim i end + 5 min.
     orders = synthetic.spike(synthetic.run(STEPS)[1], SPIKE)
@@ -155,3 +159,3 @@
     [detection] = report["detections"]
-    assert detection["scored_share"] == 14 / 16
+    assert detection["scored_share"] == 15 / 17
     assert detection["delay_seconds"] == 60
```

2. Kod: wprowadź zmiany z łat.
   - `aiops.evaluation`: `Run`, `load_run(path) -> Run` (błąd treści: `ValueError("<ścieżka>: <opis>")`; brak pliku: `OSError`), `Evaluation.recall`, `precision`, `f1`, `mean_delay`, okna domknięte, `evaluate(..., step=STEP)`.
   - `aiops.score`: okna domknięte w `_outside` i `_window_share`, bez importu `STEP` (ruff F401), nowe pola raportu po `false_alarms_per_hour`.

```diff
--- a/aiops/src/aiops/evaluation.py
+++ b/aiops/src/aiops/evaluation.py
@@ -1,13 +1,16 @@
-"""Ewaluacja detekcji w T23 według aiops/notebooks/01-prototyp.ipynb.
+"""Ewaluacja detekcji według definicji T30 (#30, docs/detekcja.md).
 
-- alert = flaga utrzymana przez `for` alertu AnomalyDetected (1 min przy ewaluacji co 30 s,
-  czyli w 3 kolejnych krokach); początek alertu to krok, w którym przechodzi w firing;
-- wykrycie = pierwszy początek alertu usługi docelowej w [start, end + 5 min),
+- alert = flaga utrzymana przez `for` alertu; offline (aiops.score) AnomalyDetected
+  `for: 1m` przy ewaluacji co 30 s, czyli flaga w 3 kolejnych krokach; początek alertu
+  to chwila przejścia w firing;
+- wykrycie = pierwszy początek alertu usługi docelowej w [start, end + 5 min],
   opóźnienie = początek alertu − start;
 - fałszywy alarm = początek alertu dowolnej usługi poza wszystkimi oknami
-  [start − 1 min, end + 5 min).
+  [start − 1 min, end + 5 min];
+- recall = wykryte / etykiety, precision = alerty w oknach / wszystkie alerty, F1.
 
-Przedziały w T23 są prawostronnie otwarte jak w notebooku. Konwencję T30 rozstrzygnie #30.
-Etykiety: reports/runs/<id>/labels.jsonl z chaos/run.py (docs/architektura.md,
-„Scenariusze awarii”).
+Oba przedziały są domknięte (decyzja T30); notebook 01 (T09) liczy je jako prawostronnie
+otwarte. Etykiety i przebieg: reports/runs/<id>/labels.jsonl i run.json z chaos/run.py
+(docs/architektura.md, „Scenariusze awarii”). Alerty dają aiops.score (offline, z cech)
+i aiops.evaluate (seria ALERTS z Prometheusa).
 """
@@ -29,2 +32,3 @@
 LABEL_KEYS = ("scenario", "name", "target", "start", "end")
+RUN_KEYS = ("commit", "start", "end")
 
@@ -41,2 +45,11 @@
 @dataclass(frozen=True)
+class Run:
+    """Zakończony przebieg chaos/run.py (run.json)."""
+
+    commit: str
+    start: pd.Timestamp
+    end: pd.Timestamp
+
+
+@dataclass(frozen=True)
 class Alert:
@@ -49,3 +62,3 @@
     label: Label
-    # Pierwszy alert usługi docelowej w [start, end + GRACE_AFTER) albo None.
+    # Pierwszy alert usługi docelowej w [start, end + GRACE_AFTER] albo None.
     alert: Alert | None
@@ -73,3 +86,35 @@
 
+    @property
+    def recall(self) -> float | None:
+        """Wykryte / etykiety; None bez etykiet."""
+        if not self.detections:
+            return None
+        return self.detected / len(self.detections)
 
+    @property
+    def precision(self) -> float | None:
+        """Alerty w oknach / wszystkie alerty; None bez alertów."""
+        if not self.alerts:
+            return None
+        return (len(self.alerts) - len(self.false_alarms)) / len(self.alerts)
+
+    @property
+    def f1(self) -> float | None:
+        """2PR / (P + R); None bez etykiet, 0 bez alertów albo przy P + R = 0."""
+        recall, precision = self.recall, self.precision
+        if recall is None:
+            return None
+        if precision is None or precision + recall == 0:
+            return 0.0
+        return 2 * precision * recall / (precision + recall)
+
+    @property
+    def mean_delay(self) -> pd.Timedelta | None:
+        """Średnie opóźnienie wykrytych scenariuszy; None bez wykryć."""
+        delays = [d.delay for d in self.detections if d.delay is not None]
+        if not delays:
+            return None
+        return sum(delays, pd.Timedelta(0)) / len(delays)
+
+
 def load_labels(path: Path) -> list[Label]:
@@ -90,2 +135,11 @@
 
+def load_run(path: Path) -> Run:
+    """run.json zakończonego przebiegu; błąd treści: ValueError `<ścieżka>: <opis>`."""
+
+    try:
+        return _run(json.loads(path.read_text(encoding="utf-8")))
+    except ValueError as exc:
+        raise ValueError(f"{path}: {exc}") from exc
+
+
 def _label(item: object) -> Label:
@@ -109,2 +163,20 @@
 
+def _run(item: object) -> Run:
+    if not isinstance(item, dict):
+        raise ValueError("expected a JSON object")
+
+    missing = [key for key in RUN_KEYS if key not in item]
+    if missing:
+        raise ValueError(f"missing {', '.join(missing)}")
+
+    if item["end"] is None:
+        raise ValueError("run has not finished (end is null)")
+
+    start, end = _aware(item["start"]), _aware(item["end"])
+    if end <= start:
+        raise ValueError("end is not after start")
+
+    return Run(str(item["commit"]), start, end)
+
+
 def _aware(value: object) -> pd.Timestamp:
@@ -137,6 +209,6 @@
 def matching_label(start: pd.Timestamp, labels: Sequence[Label]) -> Label | None:
-    """Pierwsza etykieta, której okno [start − 1 min, end + 5 min) zawiera `start`."""
+    """Pierwsza etykieta, której okno [start − 1 min, end + 5 min] zawiera `start`."""
 
     for label in labels:
-        if label.start - GRACE_BEFORE <= start < label.end + GRACE_AFTER:
+        if label.start - GRACE_BEFORE <= start <= label.end + GRACE_AFTER:
             return label
@@ -151,2 +223,3 @@
     scored_to: pd.Timestamp,
+    step: pd.Timedelta = STEP,
 ) -> Evaluation:
@@ -154,5 +227,8 @@
 
-    `scored_to` to ostatni oceniany krok; godziny = liczba ocenianych kroków × 30 s.
+    Godziny = (scored_to − scored_from + step) / 1 h. Na siatce kroków (aiops.score)
+    `scored_to` to ostatni oceniany krok, więc godziny = liczba kroków × 30 s; alerty
+    z Prometheusa (aiops.evaluate) mają czas ciągły i step = 0.
     """
-    if scored_to < scored_from:
+    span = scored_to - scored_from + step
+    if scored_to < scored_from or span <= pd.Timedelta(0):
         raise ValueError("empty scored range")
@@ -170,3 +246,3 @@
                 for alert in counted
-                if alert.service == label.target and label.start <= alert.start < end
+                if alert.service == label.target and label.start <= alert.start <= end
             ),
@@ -179,3 +255,3 @@
     ]
-    hours = (scored_to - scored_from + STEP) / pd.Timedelta(hours=1)
+    hours = span / pd.Timedelta(hours=1)
 
```

```diff
--- a/aiops/src/aiops/score.py
+++ b/aiops/src/aiops/score.py
@@ -5,4 +5,4 @@
 Trening na rozgrzewce jak aiops.train, potem wynik każdego kroku po rozgrzewce, flaga
-wynik > próg, alert `for: 1m` i ewaluacja według definicji z notebooka 01
-(aiops.evaluation; konwencję granic rozstrzygnie T30).
+wynik > próg, alert `for: 1m` i ewaluacja według definicji T30 (aiops.evaluation,
+okna domknięte).
 Wypisuje raport JSON; kryterium T23 (co najmniej 5 z 7 przy najwyżej 2 fałszywych
@@ -21,3 +21,2 @@
     GRACE_AFTER,
-    STEP,
     Alert,
@@ -137,2 +136,8 @@
         "false_alarms_per_hour": evaluation.false_alarms_per_hour,
+        "recall": evaluation.recall,
+        "precision": evaluation.precision,
+        "f1": evaluation.f1,
+        "mean_delay_seconds": None
+        if evaluation.mean_delay is None
+        else round(evaluation.mean_delay.total_seconds(), 1),
         "detections": [
@@ -150,3 +155,3 @@
                 else int(detection.delay.total_seconds()),
-                # Kroki okna wykrycia [start, end + 5 min) usługi docelowej z wynikiem:
+                # Kroki okna wykrycia [start, end + 5 min] usługi docelowej z wynikiem:
                 # przy wartości < 1 brak wykrycia może wynikać z luk w danych.
@@ -175,3 +180,3 @@
 ) -> str | None:
-    """Okno w rozgrzewce albo okno wykrycia [start, end + 5 min) za ostatnim krokiem
+    """Okno w rozgrzewce albo okno wykrycia [start, end + 5 min] za ostatnim krokiem
     danych: zły zakres eksportu."""
@@ -185,3 +190,3 @@
         end = label.end + GRACE_AFTER
-        if end > scored_to + STEP:
+        if end > scored_to:
             return (
@@ -194,4 +199,4 @@
 def _window_share(scores: pd.Series, label: Label) -> float:
-    """Odsetek kroków okna wykrycia [start, end + 5 min) z wynikiem (bez NaN)."""
-    inside = (scores.index >= label.start) & (scores.index < label.end + GRACE_AFTER)
+    """Odsetek kroków okna wykrycia [start, end + 5 min] z wynikiem (bez NaN)."""
+    inside = (scores.index >= label.start) & (scores.index <= label.end + GRACE_AFTER)
     return float(scores[inside].notna().mean())
```

3. `uv run --locked pytest aiops/tests -q` → wszystkie zaliczone (155: 143 + 12 nowych w `test_evaluation.py`); `ruff check aiops` i `ruff format --check aiops` czyste.

### Task 2: Surowe próbki ALERTS i alerty detektorów (aiops.alerts)
**Commit:** feat(aiops): epizody alertów i alerty detektorów z surowych próbek ALERTS (T30)

**Files:**
- Modify: `aiops/src/aiops/prometheus.py`
- Create: `aiops/src/aiops/alerts.py`
- Test: `aiops/tests/test_prometheus.py`
- Test: `aiops/tests/test_alerts.py`

1. Testy najpierw: utwórz dwa pliki dokładnie z tą treścią. `uv run --locked pytest aiops/tests/test_prometheus.py aiops/tests/test_alerts.py -q` pada (`AttributeError: … 'query_samples'` i `ModuleNotFoundError: No module named 'aiops.alerts'`).

```python
from datetime import UTC, datetime

import httpx
import pytest

from aiops.prometheus import PrometheusClient, PrometheusError

URL = "http://prometheus:9090"
START = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
END = datetime(2026, 12, 1, 11, 0, 0, 500000, tzinfo=UTC)


def unexpected(request: httpx.Request) -> httpx.Response:
    pytest.fail(f"unexpected request {request.url}")


def test_query_samples_reads_range_selector_at_end() -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        values = [[END.timestamp() - 30, "1"], [END.timestamp(), "1"]]
        result = [{"metric": {"alertname": "HighCPU"}, "values": values}]
        return httpx.Response(
            200,
            json={
                "status": "success",
                "data": {"resultType": "matrix", "result": result},
            },
        )

    with PrometheusClient(URL, transport=httpx.MockTransport(answer)) as client:
        [series] = client.query_samples('ALERTS{detector="rules"}', START, END)

    [request] = requests
    assert request.url.path == "/api/v1/query"
    # 3600,5 s od START do END: zakres zaokrąglony w górę obejmuje START.
    assert request.url.params["query"] == 'ALERTS{detector="rules"}[3601s]'
    assert float(request.url.params["time"]) == END.timestamp()
    assert series.labels == {"alertname": "HighCPU"}
    assert series.values.tolist() == [1.0, 1.0]


def test_query_samples_needs_end_after_start() -> None:
    with PrometheusClient(URL, transport=httpx.MockTransport(unexpected)) as client:
        with pytest.raises(ValueError, match="end must be later than start"):
            client.query_samples("ALERTS", START, START)


def test_query_samples_reports_prometheus_error() -> None:
    def reject(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"status": "error", "errorType": "bad_data", "error": "parse error"},
        )

    with PrometheusClient(URL, transport=httpx.MockTransport(reject)) as client:
        with pytest.raises(PrometheusError, match="400: bad_data: parse error"):
            client.query_samples("ALERTS{", START, END)
```

```python
import pandas as pd
import pytest

from aiops.alerts import (
    DetectorAlert,
    Episode,
    detector_alerts,
    episodes,
    pending_only,
    rule_evaluation_gaps,
)
from aiops.prometheus import PrometheusError, RangeSeries

T0 = pd.Timestamp("2026-12-01T10:00:00Z")


def at(seconds: float) -> pd.Timestamp:
    return T0 + pd.Timedelta(milliseconds=round(seconds * 1000))


def series(
    alertname: str,
    state: str,
    detector: str,
    service: str,
    *seconds: float,
    **extra: str,
) -> RangeSeries:
    labels = {
        "__name__": "ALERTS",
        "alertname": alertname,
        "alertstate": state,
        "detector": detector,
        "service": service,
        **extra,
    }
    index = pd.DatetimeIndex([at(moment) for moment in seconds])
    return RangeSeries(labels, pd.Series(1.0, index=index))


def firing(
    alertname: str, detector: str, service: str, first: float, last: float
) -> Episode:
    return Episode(alertname, service, detector, "firing", at(first), at(last))


def pending(
    alertname: str, detector: str, service: str, first: float, last: float
) -> Episode:
    return Episode(alertname, service, detector, "pending", at(first), at(last))


def test_samples_at_most_45_s_apart_form_one_episode() -> None:
    found = episodes([series("HighCPU", "firing", "rules", "orders", 0, 30, 75)])
    assert found == [firing("HighCPU", "rules", "orders", 0, 75)]


def test_longer_gap_starts_new_episode() -> None:
    found = episodes([series("HighCPU", "firing", "rules", "orders", 0, 30, 90, 120)])
    assert found == [
        firing("HighCPU", "rules", "orders", 0, 30),
        firing("HighCPU", "rules", "orders", 90, 120),
    ]


def test_series_of_one_alert_and_state_are_joined() -> None:
    found = episodes(
        [
            series("HighCPU", "firing", "rules", "orders", 0, 30),
            series("HighCPU", "firing", "rules", "orders", 60, 90, severity="warning"),
            series("HighCPU", "pending", "rules", "orders", -60, -30),
        ]
    )
    assert found == [
        pending("HighCPU", "rules", "orders", -60, -30),
        firing("HighCPU", "rules", "orders", 0, 90),
    ]


def test_series_without_samples_gives_no_episode() -> None:
    assert episodes([series("HighCPU", "firing", "rules", "orders")]) == []


def test_series_without_required_label_is_an_invalid_response() -> None:
    broken = RangeSeries(
        {"alertname": "HighCPU", "detector": "rules", "service": "orders"},
        pd.Series(1.0, index=pd.DatetimeIndex([at(0)])),
    )
    with pytest.raises(PrometheusError, match="ALERTS series without alertstate"):
        episodes([broken])


def test_sample_times_are_rounded_to_milliseconds() -> None:
    # API zwraca czas w sekundach jako float; po konwersji zostają nanosekundy.
    index = pd.to_datetime([T0.timestamp() + 15.013], unit="s", utc=True)
    labels = {
        "alertname": "AnomalyDetected",
        "alertstate": "firing",
        "detector": "ml",
        "service": "orders",
    }
    [found] = episodes([RangeSeries(labels, pd.Series(1.0, index=index))])
    assert found.first == T0 + pd.Timedelta(milliseconds=15013)


def test_rules_of_one_service_form_one_alert_while_they_overlap() -> None:
    found = [
        firing("HighErrorRate", "rules", "orders", 0, 60),
        firing("HighLatency", "rules", "orders", 30, 120),
        firing("HighErrorRate", "rules", "frontend", 0, 60),
    ]
    assert detector_alerts(found, "rules") == [
        DetectorAlert("frontend", at(0), at(60), ("HighErrorRate",)),
        DetectorAlert("orders", at(0), at(120), ("HighErrorRate", "HighLatency")),
    ]


def test_hybrid_or_merges_rules_and_ml_with_other_phase() -> None:
    # Grupy reguł liczą się co 30 s z różną fazą (np. :19,013 i :53,475).
    found = [
        firing("AnomalyDetected", "ml", "orders", 19.013, 109.013),
        firing("HighErrorRate", "rules", "orders", 53.475, 113.475),
    ]
    assert detector_alerts(found, "hybrid-or") == [
        DetectorAlert(
            "orders", at(19.013), at(113.475), ("AnomalyDetected", "HighErrorRate")
        )
    ]
    assert detector_alerts(found, "ml") == [
        DetectorAlert("orders", at(19.013), at(109.013), ("AnomalyDetected",))
    ]


def test_touching_episodes_merge_and_separate_ones_do_not() -> None:
    found = [
        firing("HighCPU", "rules", "orders", 0, 60),
        firing("HighMemory", "rules", "orders", 90, 120),  # 60 s + 30 s: styka się
        firing("HighLatency", "rules", "orders", 151, 151),  # 1 s przerwy
    ]
    assert detector_alerts(found, "rules") == [
        DetectorAlert("orders", at(0), at(120), ("HighCPU", "HighMemory")),
        DetectorAlert("orders", at(151), at(151), ("HighLatency",)),
    ]


def test_pending_alerts_and_other_detectors_are_not_alerts() -> None:
    found = [
        pending("HighCPU", "rules", "orders", 0, 60),
        firing("IncidentConfirmed", "hybrid", "orders", 0, 30),
    ]
    assert detector_alerts(found, "rules") == []
    assert detector_alerts(found, "hybrid-or") == []
    assert detector_alerts(found, "hybrid-and") == [
        DetectorAlert("orders", at(0), at(30), ("IncidentConfirmed",))
    ]


def test_pending_only_lists_alerts_that_never_fired() -> None:
    found = [
        pending("HighCPU", "rules", "orders", 60, 150),
        pending("AnomalyDetected", "ml", "orders", 75, 105),
        firing("AnomalyDetected", "ml", "orders", 135, 255),  # 105 s + 30 s
        pending("HighLatency", "rules", "frontend", -60, 30),  # zaczął się przed oknem
        pending("HighMemory", "rules", "orders", 1000, 1030),  # poza oknem
        pending("PodRestarts", "rules", "orders", 500, 570),  # wynik po końcu danych
    ]
    window = (at(0), at(540), at(600))
    assert pending_only(found, "rules", "orders", *window) == ["HighCPU"]
    assert pending_only(found, "ml", "orders", *window) == []
    assert pending_only(found, "hybrid-or", "orders", *window) == ["HighCPU"]
    assert pending_only(found, "rules", "frontend", *window) == ["HighLatency"]


def test_rule_evaluation_gaps_include_range_ends() -> None:
    watchdog = series("Watchdog", "firing", "none", "", 30, 60, 180, 300, 330)
    # 60 s → 180 s: 2 min, czyli jeszcze bez przerwy; 180 s → 300 s też 2 min.
    assert rule_evaluation_gaps([watchdog], at(0), at(450)) == []
    assert rule_evaluation_gaps([watchdog], at(0), at(451)) == [(at(330), at(451))]
    assert rule_evaluation_gaps([], at(0), at(450)) == [(at(0), at(450))]
```

2. `aiops/src/aiops/prometheus.py`: wprowadź zmiany z łaty: obsługa odpowiedzi przechodzi do `_matrix(path, params)` bez zmiany zachowania `query_range`; nowe `query_samples(selector, start, end)` pyta `GET /api/v1/query` o `selector[Ns]` w chwili `end` (N = sekundy w górę, N < 1 → `ValueError`).

```diff
--- a/aiops/src/aiops/prometheus.py
+++ b/aiops/src/aiops/prometheus.py
@@ -1,2 +1,3 @@
-"""Klient zapytań zakresowych HTTP API Prometheusa (`GET /api/v1/query_range`).
+"""Klient HTTP API Prometheusa: zapytania zakresowe (`GET /api/v1/query_range`) i surowe
+próbki z selektora zakresu (`GET /api/v1/query`, T30).
 
@@ -8,3 +9,3 @@
 from datetime import datetime
-from math import isfinite
+from math import ceil, isfinite
 from typing import Self
@@ -55,3 +56,3 @@
     ) -> list[RangeSeries]:
-        params = {
+        params: dict[str, str | float] = {
             "query": query,
@@ -61,4 +62,25 @@
         }
+        return self._matrix("/api/v1/query_range", params)
+
+    def query_samples(
+        self, selector: str, start: datetime, end: datetime
+    ) -> list[RangeSeries]:
+        """Surowe próbki serii pasujących do `selector` z przedziału (end − N s, end].
+
+        N to sekundy od `start` do `end` zaokrąglone w górę; zapytanie to selektor
+        zakresu `selector[Ns]` w chwili `end`, więc próbki mają czasy z Prometheusa.
+        """
+        seconds = ceil((end - start).total_seconds())
+        if seconds < 1:
+            raise ValueError("end must be later than start")
+        params: dict[str, str | float] = {
+            "query": f"{selector}[{seconds}s]",
+            "time": end.timestamp(),
+        }
+        return self._matrix("/api/v1/query", params)
+
+    def _matrix(self, path: str, params: dict[str, str | float]) -> list[RangeSeries]:
+        """Wynik typu matrix: lista serii z etykietami i próbkami."""
         try:
-            response = self._client.get("/api/v1/query_range", params=params)
+            response = self._client.get(path, params=params)
         except httpx.HTTPError as exc:
```

3. Utwórz `aiops/src/aiops/alerts.py` dokładnie z tą treścią (publiczne nazwy dla Tasku 3: `RULE_INTERVAL`, `EVAL_GAP`, `MAX_RULE_GAP`, `DETECTORS`, `ALERTS_SELECTOR`, `WATCHDOG_SELECTOR`, `REQUIRED_LABELS`, `Episode`, `DetectorAlert`, `fetch_episodes`, `episodes`, `detector_alerts`, `pending_only`, `rule_evaluation_gaps`):

```python
"""Alerty detektorów z serii ALERTS Prometheusa (T30, docs/architektura.md, „Alerty”).

Prometheus zapisuje próbkę ALERTS przy każdej ewaluacji grupy reguł (co RULE_INTERVAL),
dopóki alert jest pending albo firing. Epizod to ciąg próbek jednej pary (alertname,
service) w jednym stanie, w którym kolejne próbki dzieli najwyżej EVAL_GAP; dłuższa
przerwa (rozwiązanie alertu albo brak ewaluacji) zaczyna nowy epizod.

Alert detektora to okres, w którym działa co najmniej jeden epizod firing jego źródeł
(etykieta `detector`, DETECTORS) dla tej samej usługi. Epizod jest aktywny od pierwszej
próbki do RULE_INTERVAL po ostatniej; epizody, które się nakładają albo stykają, tworzą
jeden alert. Początek alertu to pierwsza próbka, koniec to ostatnia próbka firing.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from itertools import groupby
from operator import attrgetter

import pandas as pd

from aiops.prometheus import PrometheusClient, PrometheusError, RangeSeries

# Interval grup rules-baseline, ml-anomaly i hybrid-incident (deploy/observability/).
RULE_INTERVAL = pd.Timedelta(seconds=30)
EVAL_GAP = pd.Timedelta(seconds=45)
# Najdłuższa dopuszczalna przerwa między ewaluacjami reguł (próbki Watchdog).
MAX_RULE_GAP = pd.Timedelta(minutes=2)
# Detektor T30 → wartości etykiety `detector` alertów, które się na niego składają.
DETECTORS = {
    "rules": ("rules",),
    "ml": ("ml",),
    "hybrid-or": ("rules", "ml"),
    "hybrid-and": ("hybrid",),
}
ALERTS_SELECTOR = 'ALERTS{detector=~"rules|ml|hybrid"}'
# Watchdog z reguł kube-prometheus-stack działa zawsze; jego próbki dowodzą, że
# Prometheus liczył reguły w danym czasie.
WATCHDOG_SELECTOR = 'ALERTS{alertname="Watchdog", alertstate="firing"}'
REQUIRED_LABELS = ("alertname", "alertstate", "detector")


@dataclass(frozen=True)
class Episode:
    alertname: str
    service: str
    detector: str  # etykieta detector: rules, ml albo hybrid
    state: str  # alertstate: pending albo firing
    first: pd.Timestamp
    last: pd.Timestamp


@dataclass(frozen=True)
class DetectorAlert:
    service: str
    start: pd.Timestamp
    end: pd.Timestamp  # ostatnia próbka firing
    alertnames: tuple[str, ...]  # posortowane, bez powtórzeń


def fetch_episodes(
    client: PrometheusClient, start: datetime, end: datetime
) -> list[Episode]:
    """Epizody alertów z etykietą detector z próbek w (start, end]."""
    return episodes(client.query_samples(ALERTS_SELECTOR, start, end))


def episodes(series: Sequence[RangeSeries]) -> list[Episode]:
    """Epizody z surowych próbek ALERTS, posortowane po (first, alertname, service, state).

    Serie o tych samych alertname, service, detector i alertstate łączą się przed
    podziałem; seria bez próbek nie daje epizodu. Czasy są zaokrąglone do 1 ms
    (Prometheus zapisuje milisekundy, a API zwraca je jako float). Seria bez etykiety
    z REQUIRED_LABELS to PrometheusError.
    """
    samples: defaultdict[tuple[str, str, str, str], set[pd.Timestamp]] = defaultdict(
        set
    )
    for item in series:
        labels = item.labels
        missing = [key for key in REQUIRED_LABELS if key not in labels]
        if missing:
            raise PrometheusError(
                f"ALERTS series without {', '.join(missing)}: {labels}"
            )
        if item.values.empty:
            continue
        key = (
            labels["alertname"],
            labels.get("service", ""),
            labels["detector"],
            labels["alertstate"],
        )
        samples[key].update(item.values.index.round("ms"))

    found = []
    for (alertname, service, detector, state), moments in samples.items():
        ordered = sorted(moments)
        first = last = ordered[0]
        for moment in ordered[1:]:
            if moment - last > EVAL_GAP:
                found.append(Episode(alertname, service, detector, state, first, last))
                first = moment
            last = moment
        found.append(Episode(alertname, service, detector, state, first, last))

    return sorted(found, key=lambda e: (e.first, e.alertname, e.service, e.state))


def detector_alerts(found: Sequence[Episode], detector: str) -> list[DetectorAlert]:
    """Alerty detektora z DETECTORS, posortowane po (start, service)."""
    sources = DETECTORS[detector]
    firing = sorted(
        (e for e in found if e.state == "firing" and e.detector in sources),
        key=lambda e: (e.service, e.first),
    )
    alerts = []
    for service, group in groupby(firing, key=attrgetter("service")):
        merged: list[Episode] = []
        until: pd.Timestamp | None = None
        for episode in group:
            if until is not None and episode.first > until:
                alerts.append(_alert(service, merged))
                merged, until = [], None
            end = episode.last + RULE_INTERVAL
            until = end if until is None else max(until, end)
            merged.append(episode)
        alerts.append(_alert(service, merged))

    return sorted(alerts, key=lambda alert: (alert.start, alert.service))


def pending_only(
    found: Sequence[Episode],
    detector: str,
    service: str,
    since: pd.Timestamp,
    until: pd.Timestamp,
    cutoff: pd.Timestamp,
) -> list[str]:
    """Alerty źródeł detektora dla usługi, które w [since, until] były pending i nie
    przeszły w firing. Posortowane, bez powtórzeń.

    Liczy się epizod pending, który nakłada się na [since, until]. Przejście w firing to
    epizod firing tej pary (alertname, service) z pierwszą próbką w (last, last + EVAL_GAP]
    epizodu pending. Epizod pending, dla którego last + EVAL_GAP wypada po `cutoff`
    (koniec pobranych próbek), ma nieznany wynik i się nie liczy.
    """
    sources = DETECTORS[detector]
    fired = [e for e in found if e.state == "firing"]
    names = {
        pending.alertname
        for pending in found
        if pending.state == "pending"
        and pending.detector in sources
        and pending.service == service
        and pending.first <= until
        and pending.last >= since
        and pending.last + EVAL_GAP <= cutoff
        and not any(
            episode.alertname == pending.alertname
            and episode.service == pending.service
            and pending.last < episode.first <= pending.last + EVAL_GAP
            for episode in fired
        )
    }
    return sorted(names)


def rule_evaluation_gaps(
    series: Sequence[RangeSeries], start: pd.Timestamp, end: pd.Timestamp
) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Przerwy dłuższe niż MAX_RULE_GAP w próbkach Watchdog z [start, end], także od
    `start` do pierwszej próbki i od ostatniej do `end`. Bez próbek: [(start, end)]."""
    moments = sorted({moment for item in series for moment in item.values.index})
    edges = [start, *moments, end]
    return [
        (left, right)
        for left, right in zip(edges, edges[1:])
        if right - left > MAX_RULE_GAP
    ]


def _alert(service: str, merged: Sequence[Episode]) -> DetectorAlert:
    return DetectorAlert(
        service,
        min(episode.first for episode in merged),
        max(episode.last for episode in merged),
        tuple(sorted({episode.alertname for episode in merged})),
    )
```

4. `uv run --locked pytest aiops/tests -q` → wszystkie zaliczone (170); ruff czysty.

### Task 3: CLI aiops.evaluate z raportem przebiegu
**Commit:** feat(aiops): CLI aiops.evaluate z raportem detekcji przebiegu w Markdown i JSON (T30)

**Files:**
- Create: `aiops/src/aiops/evaluate.py`
- Test: `aiops/tests/test_evaluate.py`

1. Test najpierw: utwórz `aiops/tests/test_evaluate.py` dokładnie z tą treścią; `uv run --locked pytest aiops/tests/test_evaluate.py -q` pada (`ModuleNotFoundError: No module named 'aiops.evaluate'`).

```python
import json
from pathlib import Path

import httpx
import pandas as pd
import pytest

from aiops.evaluate import main

URL = "http://prometheus:9090"
RUN = {
    "commit": "abc1234",
    "start": "2026-12-01T10:00:00+00:00",
    "end": "2026-12-01T11:00:00+00:00",
}
S1 = {
    "scenario": "S1",
    "name": "cpu",
    "target": "orders",
    "start": "2026-12-01T10:10:00+00:00",
    "end": "2026-12-01T10:14:00+00:00",
}
S6 = {
    "scenario": "S6",
    "name": "spike",
    "target": "frontend",
    "start": "2026-12-01T10:30:00+00:00",
    "end": "2026-12-01T10:33:00+00:00",
}


def clock(time: str) -> float:
    """Czas Unix godziny `HH:MM:SS` 2026-12-01 UTC."""
    return pd.Timestamp(f"2026-12-01T{time}Z").timestamp()


def alert(
    alertname: str, state: str, detector: str, service: str, *spans: tuple[str, str]
) -> dict:
    """Seria ALERTS z próbkami co 30 s w każdym przedziale [od, do]."""
    values = [
        [moment, "1"]
        for first, last in spans
        for moment in range(int(clock(first)), int(clock(last)) + 1, 30)
    ]
    metric = {
        "__name__": "ALERTS",
        "alertname": alertname,
        "alertstate": state,
        "detector": detector,
        "service": service,
        "severity": "warning",
    }
    return {"metric": metric, "values": values}


# Przebieg 10:00–11:00 UTC z S1 (orders) i S6 (frontend):
# - S1: HighCPU tylko pending, AnomalyDetected orders pending, potem firing od 10:12:15;
# - S6: AnomalyDetected frontend od 10:31:15;
# - 10:45: HighLatency i AnomalyDetected orders poza oknami (jeden alert hybrid-or);
# - PodRestarts orders działa już przed startem przebiegu, więc się nie liczy.
ALERTS = [
    alert("HighCPU", "pending", "rules", "orders", ("10:11:00", "10:12:30")),
    alert("AnomalyDetected", "pending", "ml", "orders", ("10:11:15", "10:11:45")),
    alert(
        "AnomalyDetected",
        "firing",
        "ml",
        "orders",
        ("10:12:15", "10:14:15"),
        ("10:45:15", "10:45:45"),
    ),
    alert("AnomalyDetected", "firing", "ml", "frontend", ("10:31:15", "10:32:15")),
    alert("HighLatency", "firing", "rules", "orders", ("10:45:00", "10:46:00")),
    alert("PodRestarts", "firing", "rules", "orders", ("09:58:00", "10:01:00")),
]


def watchdog(first: str, last: str = "11:00:00") -> list[dict]:
    """Próbki Watchdog co 30 s od `first` do `last` (ewaluacje reguł)."""
    values = [
        [moment, "1"] for moment in range(int(clock(first)), int(clock(last)) + 1, 30)
    ]
    metric = {"__name__": "ALERTS", "alertname": "Watchdog", "alertstate": "firing"}
    return [{"metric": metric, "values": values}]


# Ewaluacje reguł od początku pobieranego zakresu (5 min przed startem przebiegu).
WATCHDOG = watchdog("09:55:30")


class FakePrometheus:
    """GET /api/v1/query: odpowiada tylko na zapytania aiops.evaluate o przebieg RUN."""

    def __init__(self, alerts: list[dict], watchdog: list[dict]) -> None:
        self.answers = {
            # Oba zapytania: od 5 min przed startem do końca przebiegu, 3900 s.
            'ALERTS{detector=~"rules|ml|hybrid"}[3900s]': alerts,
            'ALERTS{alertname="Watchdog", alertstate="firing"}[3900s]': watchdog,
        }

    def __call__(self, request: httpx.Request) -> httpx.Response:
        params = request.url.params
        if (
            request.url.path == "/api/v1/query"
            and float(params["time"]) == clock("11:00:00")
            and params["query"] in self.answers
        ):
            result = self.answers[params["query"]]
            return httpx.Response(
                200,
                json={
                    "status": "success",
                    "data": {"resultType": "matrix", "result": result},
                },
            )
        return httpx.Response(
            400,
            json={"status": "error", "errorType": "bad_data", "error": "not expected"},
        )


def write_run(tmp_path: Path, run: dict | None = RUN, labels=(S1, S6)) -> Path:
    directory = tmp_path / "t30-test"
    directory.mkdir()
    if run is not None:
        (directory / "run.json").write_text(json.dumps(run), encoding="utf-8")
    (directory / "labels.jsonl").write_text(
        "".join(json.dumps(label) + "\n" for label in labels), encoding="utf-8"
    )
    return directory


def evaluate_run(directory: Path, handler) -> int:
    return main(
        ["--run", str(directory), "--prometheus-url", URL],
        transport=httpx.MockTransport(handler),
    )


def test_report_compares_detectors_on_run_alerts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory = write_run(tmp_path)

    assert evaluate_run(directory, FakePrometheus(ALERTS, WATCHDOG)) == 0

    report = json.loads((directory / "detection-report.json").read_text())
    assert (report["run"], report["commit"]) == ("t30-test", "abc1234")
    assert report["scored"] == {"from": RUN["start"], "to": RUN["end"], "hours": 1.0}
    assert report["truncated_windows"] == []
    summary = {
        name: (
            item["detected"],
            item["recall"],
            item["precision"],
            item["f1"],
            item["mean_delay_seconds"],
            len(item["alerts"]),
            item["false_alarms"],
            item["false_alarms_per_hour"],
        )
        for name, item in report["detectors"].items()
    }
    assert summary == {
        "rules": (0, 0.0, 0.0, 0.0, None, 1, 1, 1.0),
        "ml": (2, 1.0, 2 / 3, pytest.approx(0.8), 105.0, 3, 1, 1.0),
        "hybrid-or": (2, 1.0, 2 / 3, pytest.approx(0.8), 105.0, 3, 1, 1.0),
        "hybrid-and": (0, 0.0, None, 0.0, None, 0, 0, 0.0),
    }
    rules, ml, hybrid_or = (
        report["detectors"][name] for name in ("rules", "ml", "hybrid-or")
    )
    assert [
        (item["scenario"], item["alert"], item["pending_only"])
        for item in rules["detections"]
    ] == [("S1", None, ["HighCPU"]), ("S6", None, [])]
    assert [
        (item["alert"], item["alertnames"], item["delay_seconds"])
        for item in ml["detections"]
    ] == [
        ("2026-12-01T10:12:15+00:00", ["AnomalyDetected"], 135.0),
        ("2026-12-01T10:31:15+00:00", ["AnomalyDetected"], 75.0),
    ]
    assert hybrid_or["alerts"][-1] == {
        "service": "orders",
        "start": "2026-12-01T10:45:00+00:00",
        "end": "2026-12-01T10:46:00+00:00",
        "alertnames": ["AnomalyDetected", "HighLatency"],
        "scenario": None,
    }

    markdown = (directory / "detection-report.md").read_text()
    assert capsys.readouterr().out == markdown
    for line in (
        "| rules | 0 z 2 | 0,00 | 0,00 | 0,00 | — | 1 | 1 | 1,00 |",
        "| ml | 2 z 2 | 1,00 | 0,67 | 0,80 | 105 s | 3 | 1 | 1,00 |",
        "| hybrid-and | 0 z 2 | 0,00 | — | 0,00 | — | 0 | 0 | 0,00 |",
        "| S1 cpu | orders | — (pending: HighCPU) | 135 s: AnomalyDetected "
        "| 135 s: AnomalyDetected | — |",
        "| hybrid-or | orders | 2026-12-01 10:45:00 | 2026-12-01 10:46:00 "
        "| AnomalyDetected, HighLatency | fałszywy alarm |",
    ):
        assert line in markdown.splitlines()


def test_window_cut_by_run_end_is_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    s7 = S1 | {
        "scenario": "S7",
        "name": "scan",
        "start": "2026-12-01T10:54:00+00:00",
        "end": "2026-12-01T10:56:00+00:00",
    }
    directory = write_run(tmp_path, labels=(s7,))

    assert evaluate_run(directory, FakePrometheus([], WATCHDOG)) == 0

    report = json.loads((directory / "detection-report.json").read_text())
    assert report["truncated_windows"] == ["S7"]
    markdown = capsys.readouterr().out
    assert (
        "- Uwaga: okno wykrycia kończy się po końcu przebiegu dla: S7; alerty "
        "z początkiem po 2026-12-01 11:00:00 nie są liczone." in markdown
    )
    assert "Brak alertów." in markdown


def test_alert_active_at_window_start_is_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # AnomalyDetected frontend od 10:28 (poza oknami) trwa na starcie S6 (10:30).
    early = alert(
        "AnomalyDetected", "firing", "ml", "frontend", ("10:28:00", "10:32:00")
    )
    directory = write_run(tmp_path, labels=(S6,))

    assert evaluate_run(directory, FakePrometheus([early], WATCHDOG)) == 0

    report = json.loads((directory / "detection-report.json").read_text())
    [detection] = report["detectors"]["ml"]["detections"]
    assert detection["alert"] is None
    assert detection["active_at_start"] == {
        "start": "2026-12-01T10:28:00+00:00",
        "alertnames": ["AnomalyDetected"],
    }
    assert report["detectors"]["ml"]["false_alarms"] == 1
    assert (
        "| S6 spike | frontend | — | — (aktywny od 2026-12-01 10:28:00: "
        "AnomalyDetected) | — (aktywny od 2026-12-01 10:28:00: AnomalyDetected) | — |"
        in capsys.readouterr().out.splitlines()
    )


def refuse(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("Connection refused", request=request)


@pytest.mark.parametrize(
    ("run", "labels", "handler", "message"),
    [
        (None, (S1,), FakePrometheus(ALERTS, WATCHDOG), "run.json"),
        (
            RUN | {"end": None},
            (S1,),
            FakePrometheus(ALERTS, WATCHDOG),
            "run has not finished (end is null)",
        ),
        (
            RUN,
            (S1 | {"start": "2026-12-01T09:59:00+00:00"},),
            FakePrometheus(ALERTS, WATCHDOG),
            "label S1 (2026-12-01T09:59:00+00:00 – 2026-12-01T10:14:00+00:00) "
            "is outside the run",
        ),
        (
            RUN,
            (S1,),
            FakePrometheus(ALERTS, []),
            "no rule evaluations in Prometheus between 2026-12-01T09:55:00+00:00 "
            "and 2026-12-01T11:00:00+00:00",
        ),
        (
            RUN,
            (S1,),
            FakePrometheus(ALERTS, watchdog("10:30:00")),
            "no rule evaluations in Prometheus between 2026-12-01T09:55:00+00:00 "
            "and 2026-12-01T10:30:00+00:00",
        ),
        (
            RUN,
            (S1,),
            FakePrometheus(
                [
                    {
                        "metric": {"alertname": "HighCPU"},
                        "values": [[clock("10:12:00"), "1"]],
                    }
                ],
                WATCHDOG,
            ),
            "ALERTS series without alertstate, detector",
        ),
        (RUN, (S1,), refuse, "prometheus unreachable"),
    ],
    ids=[
        "missing-run-json",
        "unfinished-run",
        "label-outside-run",
        "no-rule-evaluations",
        "rule-evaluations-start-late",
        "invalid-alerts-series",
        "prometheus-unreachable",
    ],
)
def test_run_problem_is_reported_without_report(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    run: dict | None,
    labels: tuple[dict, ...],
    handler,
    message: str,
) -> None:
    directory = write_run(tmp_path, run, labels)

    assert evaluate_run(directory, handler) == 1

    assert message in capsys.readouterr().err
    assert not (directory / "detection-report.json").exists()
    assert not (directory / "detection-report.md").exists()


def test_run_directory_is_required() -> None:
    with pytest.raises(SystemExit) as exit_info:
        main([])
    assert exit_info.value.code == 2
```

2. Utwórz `aiops/src/aiops/evaluate.py` dokładnie z tą treścią. Kontrakt: `main(argv=None, transport=None) -> int`, `build_report(run_id, run, labels, found) -> dict`, `render_markdown(report) -> str`; pola JSON i układ Markdown jak w kodzie (opis w `docs/architektura.md` z Tasku 4).

```python
"""Ewaluacja detekcji przebiegu chaos/run.py na alertach z Prometheusa (T30).

`uv run --locked python -m aiops.evaluate --run reports/runs/<id>
[--prometheus-url URL]`; Prometheus z hosta: `make prometheus` w drugim terminalu.
Czyta run.json i labels.jsonl przebiegu oraz surowe próbki ALERTS od 5 min przed
startem przebiegu do jego końca, ocenia detektory rules, ml, hybrid-or i hybrid-and
(aiops.alerts) według definicji T30 (aiops.evaluation), zapisuje detection-report.json
i detection-report.md w katalogu przebiegu i wypisuje raport Markdown. Kod 1: błąd
plików przebiegu albo Prometheusa albo przerwa w ewaluacjach reguł (próbki Watchdog)
dłuższa niż 2 min w tym czasie; kod 2: błędne opcje.
Kontrakt: docs/architektura.md („Alerty”).
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import httpx
import pandas as pd

from aiops.alerts import (
    DETECTORS,
    RULE_INTERVAL,
    WATCHDOG_SELECTOR,
    DetectorAlert,
    Episode,
    detector_alerts,
    fetch_episodes,
    pending_only,
    rule_evaluation_gaps,
)
from aiops.evaluation import (
    GRACE_AFTER,
    Alert,
    Label,
    Run,
    evaluate,
    load_labels,
    load_run,
    matching_label,
)
from aiops.export import DEFAULT_PROMETHEUS_URL
from aiops.prometheus import PrometheusClient, PrometheusError

# Próbki sprzed startu: alert aktywny już na starcie przebiegu nie zaczyna się w nim.
LOOKBACK = pd.Timedelta(minutes=5)
REPORT_JSON = "detection-report.json"
REPORT_MARKDOWN = "detection-report.md"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m aiops.evaluate",
        description="Ewaluacja detekcji przebiegu chaos/run.py na alertach "
        "z Prometheusa (ALERTS).",
    )
    parser.add_argument(
        "--run",
        type=Path,
        required=True,
        help="katalog przebiegu z run.json i labels.jsonl, np. reports/runs/<id>",
    )
    parser.add_argument(
        "--prometheus-url",
        default=DEFAULT_PROMETHEUS_URL,
        help="adres Prometheusa (domyślnie port-forward z make prometheus)",
    )
    return parser


def main(
    argv: Sequence[str] | None = None, transport: httpx.BaseTransport | None = None
) -> int:
    """`transport` podmienia połączenia HTTP w testach."""

    args = build_parser().parse_args(argv)
    try:
        run = load_run(args.run / "run.json")
        labels = load_labels(args.run / "labels.jsonl")
        _check_inside(labels, run)
        fetched_from = run.start - LOOKBACK
        with PrometheusClient(args.prometheus_url, transport=transport) as client:
            watchdog = client.query_samples(WATCHDOG_SELECTOR, fetched_from, run.end)
            gaps = rule_evaluation_gaps(watchdog, fetched_from, run.end)
            if gaps:
                left, right = gaps[0]
                raise ValueError(
                    "no rule evaluations in Prometheus between "
                    f"{left.isoformat()} and {right.isoformat()} (Watchdog samples): "
                    "the cluster was recreated, Prometheus was down "
                    "or the data is older than the 3 d retention"
                )
            found = fetch_episodes(client, fetched_from, run.end)
        report = build_report(args.run.name, run, labels, found)
        markdown = render_markdown(report)
        (args.run / REPORT_JSON).write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        (args.run / REPORT_MARKDOWN).write_text(markdown, encoding="utf-8")
    except (OSError, ValueError, PrometheusError) as exc:
        print(exc, file=sys.stderr)
        return 1

    sys.stdout.write(markdown)
    return 0


def build_report(
    run_id: str, run: Run, labels: Sequence[Label], found: Sequence[Episode]
) -> dict:
    """Raport JSON przebiegu (kontrakt: docs/architektura.md, „Alerty”)."""
    return {
        "run": run_id,
        "commit": run.commit,
        "scored": {
            "from": run.start.isoformat(),
            "to": run.end.isoformat(),
            "hours": (run.end - run.start) / pd.Timedelta(hours=1),
        },
        "truncated_windows": [
            label.scenario for label in labels if label.end + GRACE_AFTER > run.end
        ],
        "detectors": {name: _detector(name, run, labels, found) for name in DETECTORS},
    }


def render_markdown(report: dict) -> str:
    """Raport Markdown z raportu JSON: liczby z przecinkiem dziesiętnym, czas UTC."""
    scored = report["scored"]
    detectors = report["detectors"]
    lines = [
        f"# Ewaluacja detekcji: przebieg {report['run']}",
        "",
        f"- Commit: `{report['commit']}`.",
        f"- Oceniany zakres: {_time(scored['from'])} – {_time(scored['to'])} UTC "
        f"({_number(scored['hours'])} h); liczą się alerty z początkiem w tym "
        "zakresie.",
        "- Wykrycie: pierwszy początek alertu detektora dla usługi docelowej "
        "w [start, end + 5 min]; fałszywy alarm: początek alertu poza wszystkimi "
        "oknami [start − 1 min, end + 5 min]; alert detektora: okres, w którym działa "
        "(firing) co najmniej jeden jego alert tej samej usługi.",
        '- Detektory: rules (`detector="rules"`), ml (`detector="ml"`), hybrid-or '
        '(rules lub ml), hybrid-and (`detector="hybrid"`, IncidentConfirmed).',
    ]
    if report["truncated_windows"]:
        lines.append(
            "- Uwaga: okno wykrycia kończy się po końcu przebiegu dla: "
            f"{', '.join(report['truncated_windows'])}; alerty z początkiem po "
            f"{_time(scored['to'])} nie są liczone."
        )
    lines += [
        "",
        "## Miary",
        "",
        "| Detektor | Wykryte | Recall | Precision | F1 | Średnie opóźnienie "
        "| Alerty | Fałszywe alarmy | Fałszywe alarmy / h |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, item in detectors.items():
        lines.append(
            f"| {name} | {item['detected']} z {item['scenarios']} "
            f"| {_number(item['recall'])} | {_number(item['precision'])} "
            f"| {_number(item['f1'])} | {_delay(item['mean_delay_seconds'])} "
            f"| {len(item['alerts'])} | {item['false_alarms']} "
            f"| {_number(item['false_alarms_per_hour'])} |"
        )
    lines += ["", "## Wykrycia według scenariusza", ""]
    rows = list(zip(*(item["detections"] for item in detectors.values())))
    if rows:
        lines += [
            "Opóźnienie od początku okna i alerty, które dały wykrycie; „—” = brak "
            "wykrycia. W nawiasie: alert detektora usługi docelowej, który trwał już "
            "na starcie okna, i alerty, które w oknie wykrycia były w stanie pending "
            "i nie przeszły w firing.",
            "",
            "| Scenariusz | Cel | " + " | ".join(detectors) + " |",
            "|---|---|" + "---|" * len(detectors),
        ]
        for cells in rows:
            label = cells[0]
            lines.append(
                f"| {label['scenario']} {label['name']} | {label['target']} | "
                + " | ".join(_detection(cell) for cell in cells)
                + " |"
            )
    else:
        lines.append("Brak scenariuszy w labels.jsonl.")
    lines += ["", "## Alerty detektorów", ""]
    alerts = [
        (name, alert) for name, item in detectors.items() for alert in item["alerts"]
    ]
    if alerts:
        lines += [
            "| Detektor | Usługa | Początek | Koniec | Alerty | Scenariusz |",
            "|---|---|---|---|---|---|",
        ]
        lines += [
            f"| {name} | {alert['service']} | {_time(alert['start'])} "
            f"| {_time(alert['end'])} | {', '.join(alert['alertnames'])} "
            f"| {alert['scenario'] or 'fałszywy alarm'} |"
            for name, alert in alerts
        ]
    else:
        lines.append("Brak alertów.")
    return "\n".join(lines) + "\n"


def _check_inside(labels: Sequence[Label], run: Run) -> None:
    for label in labels:
        if label.start < run.start or label.end > run.end:
            raise ValueError(
                f"label {label.scenario} ({label.start.isoformat()} – "
                f"{label.end.isoformat()}) is outside the run "
                f"{run.start.isoformat()} – {run.end.isoformat()}"
            )


def _detector(
    name: str, run: Run, labels: Sequence[Label], found: Sequence[Episode]
) -> dict:
    merged = detector_alerts(found, name)
    alerts = {Alert(alert.service, alert.start): alert for alert in merged}
    evaluation = evaluate(
        list(alerts), labels, run.start, run.end, step=pd.Timedelta(0)
    )
    return {
        "sources": list(DETECTORS[name]),
        "scenarios": len(labels),
        "detected": evaluation.detected,
        "recall": evaluation.recall,
        "precision": evaluation.precision,
        "f1": evaluation.f1,
        "mean_delay_seconds": _seconds(evaluation.mean_delay),
        "false_alarms": len(evaluation.false_alarms),
        "false_alarms_per_hour": evaluation.false_alarms_per_hour,
        "detections": [
            {
                "scenario": detection.label.scenario,
                "name": detection.label.name,
                "target": detection.label.target,
                "start": detection.label.start.isoformat(),
                "end": detection.label.end.isoformat(),
                "alert": None
                if detection.alert is None
                else detection.alert.start.isoformat(),
                "alertnames": []
                if detection.alert is None
                else list(alerts[detection.alert].alertnames),
                "delay_seconds": _seconds(detection.delay),
                "active_at_start": _active_at_start(merged, detection.label),
                "pending_only": pending_only(
                    found,
                    name,
                    detection.label.target,
                    detection.label.start,
                    detection.label.end + GRACE_AFTER,
                    run.end,
                ),
            }
            for detection in evaluation.detections
        ],
        "alerts": [
            {
                "service": alert.service,
                "start": alert.start.isoformat(),
                "end": alerts[alert].end.isoformat(),
                "alertnames": list(alerts[alert].alertnames),
                "scenario": _scenario(alert, labels),
            }
            for alert in evaluation.alerts
        ],
    }


def _active_at_start(merged: Sequence[DetectorAlert], label: Label) -> dict | None:
    """Alert detektora usługi docelowej, który działał już na starcie okna: w tym oknie
    nie może zacząć się nowy alert tej usługi, dopóki ten trwa."""
    for alert in merged:
        if (
            alert.service == label.target
            and alert.start < label.start < alert.end + RULE_INTERVAL
        ):
            return {
                "start": alert.start.isoformat(),
                "alertnames": list(alert.alertnames),
            }
    return None


def _seconds(delay: pd.Timedelta | None) -> float | None:
    return None if delay is None else round(delay.total_seconds(), 1)


def _scenario(alert: Alert, labels: Sequence[Label]) -> str | None:
    label = matching_label(alert.start, labels)
    return None if label is None else label.scenario


def _number(value: float | None) -> str:
    return "—" if value is None else f"{value:.2f}".replace(".", ",")


def _delay(seconds: float | None) -> str:
    return "—" if seconds is None else f"{seconds:.0f} s"


def _time(moment: str) -> str:
    return pd.Timestamp(moment).strftime("%Y-%m-%d %H:%M:%S")


def _detection(cell: dict) -> str:
    if cell["alert"] is not None:
        return f"{_delay(cell['delay_seconds'])}: {', '.join(cell['alertnames'])}"
    notes = []
    active = cell["active_at_start"]
    if active is not None:
        notes.append(
            f"aktywny od {_time(active['start'])}: {', '.join(active['alertnames'])}"
        )
    if cell["pending_only"]:
        notes.append(f"pending: {', '.join(cell['pending_only'])}")
    return "—" if not notes else f"— ({'; '.join(notes)})"


if __name__ == "__main__":
    sys.exit(main())
```

3. `uv run --locked pytest aiops/tests -q` → 181 passed; `uv run --locked python -m aiops.evaluate --help` → kod 0, tekst zaczyna się od `usage: python -m aiops.evaluate [-h] --run RUN`; ruff czysty.

### Task 4: Dokumentacja CLI, kontraktu i domkniętych okien; przeliczenie T23
**Commit:** docs: aiops.evaluate i kontrakt raportu (T30), domknięte okna i przeliczone wyniki T23

**Files:**
- Modify: `README.md`
- Modify: `docs/architektura.md`
- Modify: `docs/detekcja.md`

1. **Przeliczenie T23** (bez klastra; dane lokalne z T23). Wyniki trafiają do `reports/t30/` (poza git):

```bash
mkdir -p reports/t30
D=aiops/data/t23-s1-s7.parquet L=reports/runs/t23-s1-s7/labels.jsonl
env -u TRAIN_WINDOW uv run --locked python -m aiops.score --data $D --labels $L > reports/t30/t23-if-p99.5.json
env -u TRAIN_WINDOW uv run --locked python -m aiops.score --data $D --labels $L --percentile 95 > reports/t30/t23-if-p95.json
env -u TRAIN_WINDOW uv run --locked python -m aiops.score --data $D --labels $L --detector zscore > reports/t30/t23-zscore.json
uv run --locked python -c 'import json, sys
for n in sys.argv[1:]:
    a, b = (json.load(open(f"reports/{d}-{n}.json")) for d in ("t30/t23", "t23/run"))
    print(n, [(r["false_alarms"], round(r["false_alarms_per_hour"], 2), {d["scenario"]: round(d["scored_share"], 4) for d in r["detections"]}, [x["scenario"] for x in r["alerts"]]) for r in (b, a)])' if-p99.5 if-p95 zscore
```

   Każda linia: krotka T23 (`reports/t23`), potem przeliczenie: fałszywe alarmy, na godzinę, `scored_share` okien, okno każdego alertu. Oczekiwane (planowanie): `if-p99.5` i `zscore` bez zmian poza S5 `0.875` → `0.8824`; `if-p95`: 3 → 2 fałszywe alarmy, 1,77 → 1,18 na godzinę, drugi alert (frontend 11:52:15) `None` → `S1`, S5 `0.8824`. Inne wartości: liczby w kroku 4 bierz z wyjścia.
2. **README.md:**
   - linia 174: zamień fragment „fałszywymi alarmami na godzinę (`false_alarms_per_hour`), odsetkiem kroków z flagą” na „fałszywymi alarmami na godzinę (`false_alarms_per_hour`), recall, precision, F1 i średnim opóźnieniem (`mean_delay_seconds`), odsetkiem kroków z flagą”;
   - po linii 191 (`W Grafanie (Explore, źródło Loki): …`), przed `## Wdrożenie w chmurze`, wstaw pustą linię i podsekcję:

````markdown
### Ewaluacja detekcji (aiops.evaluate)

Po przebiegu `chaos/run.py` (podsekcja „Scenariusze awarii”) `aiops.evaluate` (T30) ocenia na alertach z Prometheusa (`ALERTS`) cztery detektory: `rules` (alerty regułowe), `ml` (`AnomalyDetected`), `hybrid-or` (reguły lub ML) i `hybrid-and` (`IncidentConfirmed`). Dla każdego liczy wykrycie i opóźnienie każdego scenariusza, recall, precision, F1, średnie opóźnienie i fałszywe alarmy na godzinę, a przy niewykrytym scenariuszu wymienia alerty usługi docelowej, które były tylko w stanie pending. Raport trafia do `detection-report.md` i `detection-report.json` w katalogu przebiegu i na stdout. Definicje: [docs/detekcja.md](docs/detekcja.md#jak-to-sprawdziliśmy), pola raportu: [docs/architektura.md](docs/architektura.md#alerty).

```bash
make prometheus   # drugi terminal: Prometheus na localhost:9090
uv run --locked python -m aiops.evaluate --run reports/runs/<run-id>   # raport Markdown; pliki w reports/runs/<run-id>/
```

Ocena potrzebuje danych Prometheusa od 5 min przed startem przebiegu do jego końca, bez przerwy w ewaluacjach reguł dłuższej niż 2 min. Prometheus trzyma dane 3 dni, więc przebieg trzeba ocenić na tym samym klastrze, zanim od chwili 5 min przed jego startem miną 3 dni. Bez tych danych (np. po `make down && make up`) `aiops.evaluate` kończy się kodem 1.
````

3. **docs/architektura.md:**
   - linia 286: zamień „`false_alarms`, `false_alarms_per_hour`, `detections`” na „`false_alarms`, `false_alarms_per_hour`, `recall`, `precision`, `f1`, `mean_delay_seconds`, `detections`”;
   - linia 288: zamień zdanie „Definicje `aiops.evaluation` w T23 przyjmują granice z kodu notebooka 01 (konwencję granic rozstrzygnie T30): wykrycie = pierwszy początek alertu usługi docelowej w [start, end + 5 min), fałszywy alarm = początek alertu poza wszystkimi oknami [start − 1 min, end + 5 min).” na „Definicje `aiops.evaluation` (T30, oba okna domknięte): wykrycie = pierwszy początek alertu usługi docelowej w [start, end + 5 min], fałszywy alarm = początek alertu poza wszystkimi oknami [start − 1 min, end + 5 min]; recall = wykryte / etykiety (`null` bez etykiet), precision = alerty w oknach / wszystkie alerty (`null` bez alertów), F1 = 2PR / (P + R) (0 bez alertów), `mean_delay_seconds` = średnie opóźnienie wykrytych scenariuszy. Notebook 01 (T09) liczy okna prawostronnie otwarte ([docs/detekcja.md](detekcja.md#jak-to-sprawdziliśmy)).”; reszta linii („Liczą się alerty … kod 2: …”) bez zmian;
   - po linii 391 (akapit „Testy (T27): …”), przed pustą linią i `## Dashboardy`, wstaw pustą linię i:

````markdown
**Ewaluacja detekcji (T30).** `uv run --locked python -m aiops.evaluate --run reports/runs/<id> [--prometheus-url <URL>]` (domyślnie `http://localhost:9090`, `make prometheus`) ocenia alerty przebiegu `chaos/run.py` ([„Scenariusze awarii”](#scenariusze-awarii)). Czyta `run.json` i `labels.jsonl` oraz surowe próbki `ALERTS{detector=~"rules|ml|hybrid"}` z (`start` − 5 min, `end`] przebiegu (`GET /api/v1/query` z selektorem zakresu, `aiops.prometheus.PrometheusClient.query_samples`):
- epizod (`aiops.alerts`) to kolejne próbki tej samej pary (`alertname`, `service`) w jednym stanie (`pending` albo `firing`) oddalone o najwyżej 45 s (grupy reguł liczą się co 30 s); dłuższa przerwa zaczyna nowy epizod;
- detektory i ich źródła (etykieta `detector`): `rules` (`rules`), `ml` (`ml`), `hybrid-or` (`rules` i `ml`), `hybrid-and` (`hybrid`, czyli `IncidentConfirmed`). Alert detektora to okres, w którym działa co najmniej jeden epizod `firing` jego źródeł dla tej samej usługi: epizod trwa od pierwszej próbki do 30 s po ostatniej, a nakładające się albo stykające epizody tworzą jeden alert. Początek alertu to pierwsza próbka;
- liczą się alerty z początkiem w [`start`, `end`] przebiegu, więc alert aktywny już na starcie się nie liczy. Wykrycie, fałszywy alarm i miary jak w `aiops.evaluation` (wyżej, „Model (T23)”); godziny = `end` − `start`;
- próbki `ALERTS{alertname="Watchdog"}` (Watchdog z chartu działa zawsze) muszą pokrywać (`start` − 5 min, `end`] bez przerwy dłuższej niż 2 min, licząc też od brzegów zakresu; inaczej ocena się nie zaczyna;
- wynik: `detection-report.json` i `detection-report.md` w katalogu przebiegu (nadpisywane; Markdown także na stdout). JSON: `run` (nazwa katalogu), `commit`, `scored` (`from`, `to`, `hours`), `truncated_windows` (scenariusze, których okno wykrycia kończy się po `end`) i `detectors.<nazwa>`: `sources`, `scenarios`, `detected`, `recall`, `precision`, `f1`, `mean_delay_seconds`, `false_alarms`, `false_alarms_per_hour`, `detections` (`scenario`, `name`, `target`, `start`, `end`, `alert`, `alertnames`, `delay_seconds`, `active_at_start`: `null` albo `start` i `alertnames` alertu detektora usługi docelowej, który działał już na starcie okna, więc nowy alert nie mógł się w nim zacząć; `pending_only`: alerty źródeł dla usługi docelowej, których epizod `pending` nakłada się na okno wykrycia i nie przeszedł w `firing`, bez epizodów, których wynik wypada po końcu pobranych danych) i `alerts` (`service`, `start`, `end`, `alertnames`, `scenario`; `null` = fałszywy alarm);
- kod 1: brak albo błąd `run.json` (także `end` = `null`, czyli przebieg trwa), błędna linia `labels.jsonl`, etykieta poza przebiegiem, błąd Prometheusa (także seria `ALERTS` bez `alertname`, `alertstate` albo `detector`) albo przerwa w próbkach Watchdog (klaster postawiony od nowa, przerwa w pracy Prometheusa, dane starsze niż retencja 3 dni); kod 2: błędne opcje;
- e2e w CI (T28): po `chaos/run.py --run-id e2e` port-forward Prometheusa i `uv run --locked python -m aiops.evaluate --run reports/runs/e2e`, raporty w artefakcie `reports/`; przy `--gap` krótszym niż 5 min okno ostatniego scenariusza trafia do `truncated_windows`.

Test: `aiops/tests/test_prometheus.py`, `test_alerts.py` i `test_evaluate.py` (bez klastra, `make unit`): zapytanie o surowe próbki, epizody i przerwy, scalanie alertów detektora (także reguł i ML o różnej fazie), alerty tylko pending, alarm trwający na starcie okna, pokrycie próbkami Watchdog, miary czterech detektorów i raport Markdown na syntetycznych odpowiedziach Prometheusa, ucięte okno i błędy CLI.
````

4. **docs/detekcja.md** (liczby z kroku 1):
   - linia 19: całą linię zamień na „- Definicje T30 (#30): wykrycie = początek alertu usługi docelowej w [start, end + 5 min]; fałszywy alarm = początek alertu poza wszystkimi oknami [start − 1 min, end + 5 min]; alert = flaga utrzymana przez `for` reguły; recall = wykryte scenariusze / wszystkie, precision = alerty w oknach / wszystkie alerty. Oba przedziały są domknięte (`aiops.evaluation` od T30; wyniki T23 niżej przeliczono tak samo). Kod notebooka (T09) liczy je jako prawostronnie otwarte: tam alert dokładnie w end + 5 min nie jest wykryciem i jest fałszywym alarmem, jeśli nie mieści się w oknie innego scenariusza. Liczby z sekcji „Wyniki prototypu (T09)” pochodzą z notebooka bez zmian.”;
   - linia 73: „p95 wykrywa 2 z 7 przy 1,77 fałszywego alarmu na godzinę” → „p95 wykrywa 2 z 7 przy 1,18 fałszywego alarmu na godzinę”;
   - linia 88: „według definicji z sekcji „Jak to sprawdziliśmy”, z prawostronnie otwartymi oknami w T23.” → „według definicji z sekcji „Jak to sprawdziliśmy” (okna domknięte; T23 liczył je jako prawostronnie otwarte, a liczby w tej sekcji przeliczono w T30).”;
   - linia 114: `| IsolationForest | p95 | 2 | 3 | 1,77 | nie |` → `| IsolationForest | p95 | 2 | 2 | 1,18 | nie |`;
   - po linii 115 (koniec tej tabeli) wstaw pustą linię i: „Przy domkniętych oknach alert frontend z 11:52:15 UTC (dokładnie koniec S1 + 5 min) należy do okna S1, więc IsolationForest p95 ma 2 zamiast 3 fałszywych alarmów (1,18 zamiast 1,77 na godzinę). Poza tym zmienia się tylko pokrycie okien, które mają jeden krok więcej.”;
   - linia 129: trzy wartości `87,50%` → `88,24%`;
   - linia 188: „(T23, `scored_share` 87,5%)” → „(T23, `scored_share` 88,2%)”.
   Jeśli wyjście kroku 1 różni się od oczekiwanego, wpisz jego wartości (FA/h i odsetki z dwoma miejscami po przecinku) i opisz w zdaniu po linii 115 alerty, którym zmieniło się okno.
5. Kontrola: `grep -n 'rozstrzygnie T30\|1,77\|87,5' docs/detekcja.md docs/architektura.md` → tylko zdanie wstawione po linii 115 (z „1,77”); `make lint` → kod 0.

### Task 5: Dwa przebiegi S1–S7: raporty, porównanie offline i wnioski
**Commit:** docs: ewaluacja reguł, ML i hybrydy na dwóch przebiegach S1–S7 (T30)

**Files:**
- Modify: `docs/detekcja.md`
- Modify: `docs/bezpieczenstwo.md`
- Modify: `docs/architektura.md`
- Modify: `README.md`

Polecenia z korzenia repozytorium w jednej powłoce z `export KUBE_CONTEXT=kind-secure-k8s-aiops` i `export PATH="$(mise bin-paths | tr '\n' ':')$PATH"`. Skrypty jednorazowe trafiają do `reports/t30/` (poza git). Liczby w dokumentach pochodzą wyłącznie z plików z kroków 1–3.

1. **Koniec przebiegów** (do ok. 4,5 h od startu skryptu; wywołanie bez limitu czasu):

```bash
until grep -qE ' done$| exit=[^0]| po 3 h' reports/t30/przebiegi.log || ! kill -0 "$(cat reports/t30/przebiegi.pid)" 2>/dev/null; do sleep 60; done
tail -3 reports/t30/przebiegi.log
RUNS=$(cat reports/t30/przebiegi-*.log reports/t30/przebiegi.log 2>/dev/null | sed -n 's/^.* end \(t30-s1-s7-[0-9]*T[0-9]*Z\) exit=0$/\1/p' | tail -2)
read -r R1 R2 <<< "$(echo $RUNS)"; echo "R1=$R1 R2=$R2"   # dwa identyfikatory
cat reports/t30/deployed-commit.txt
```

   Bez `done` albo bez dwóch identyfikatorów: „Assumptions & contingencies”.
2. **Skrypty jednorazowe**, każdy dokładnie z tą treścią: `prometheus.sh` (własny port-forward dla polecenia), `diagnoza.py` (warunki alertów w chwilach ewaluacji grup w Prometheusie), `diagnoza_offline.py` (wyniki modeli offline w oknach), `zbierz.sh` (raporty, eksport, kontrole i diagnozy obu przebiegów; pierwszy błąd przerywa) i `tabele.py` (tabele do dokumentacji).

```bash
cat > reports/t30/prometheus.sh <<'SH'
#!/usr/bin/env bash
# Polecenie z PROMETHEUS_URL własnego port-forwardu (wolny port z logu kubectl, do 30 s
# na /-/ready, zamknięcie przy wyjściu). Kod: kod polecenia albo 1 bez port-forwardu.
set -euo pipefail
context=${KUBE_CONTEXT:?KUBE_CONTEXT not set}
log=$(mktemp)
kubectl --context "$context" -n monitoring port-forward --address 127.0.0.1 \
  svc/prometheus-operated :9090 > "$log" 2>&1 &
pf=$!
trap 'kill "$pf" 2>/dev/null || true; rm -f "$log"' EXIT
port=
for _ in $(seq 30); do
  kill -0 "$pf" 2>/dev/null || break
  found=$(sed -n 's/^Forwarding from 127\.0\.0\.1:\([0-9][0-9]*\) -> 9090$/\1/p' "$log" | head -1)
  if [ -n "$found" ] && curl -sf "http://127.0.0.1:$found/-/ready" > /dev/null; then
    port=$found
    break
  fi
  sleep 1
done
if [ -z "$port" ]; then
  cat "$log" >&2
  echo "port-forward Prometheusa nie wstał" >&2
  exit 1
fi
PROMETHEUS_URL="http://127.0.0.1:$port" "$@"
SH
cat > reports/t30/diagnoza.py <<'PY'
# Diagnoza niewykryć T30: w oknie wykrycia każdej etykiety warunki alertu regułowego,
# AnomalyDetected i IncidentConfirmed w chwilach ewaluacji ich grup (faza z /api/v1/rules,
# bez restartu Prometheusa od przebiegu); ciąg przerywa ewaluacja bez warunku albo danych.
# Użycie: python reports/t30/diagnoza.py <PROMETHEUS_URL> reports/runs/<id>
import json
import sys
from pathlib import Path

import httpx
import pandas as pd

from aiops.evaluation import GRACE_AFTER, load_labels, load_run
from aiops.prometheus import PrometheusClient

INTERVAL = pd.Timedelta(seconds=30)
FRESH = "and on () (time() - max(aiops_last_evaluation_timestamp_seconds) < 60)"
# Scenariusz → oczekiwany alert regułowy (docs/architektura.md, „Scenariusze awarii”
# i „Alerty”), reguła nagrywająca, próg i liczba kolejnych ewaluacji wymagana przez
# `for` (2m → 5, 1m → 3, 0m → 1). S6 nie ma reguły.
EXPECTED = {
    "S1": ("HighCPU", "service:cpu_usage_ratio_of_limit", 0.8, 5),
    "S2": ("HighMemory", "service:memory_working_set_ratio_of_limit", 0.85, 5),
    "S3": ("HighErrorRate", "service:http_errors_ratio:rate1m", 0.05, 5),
    "S4": ("HighLatency", "service:http_latency_p95_seconds:1m", 0.3, 5),
    "S5": ("PodRestarts", "service:restarts:increase5m", 0, 1),
    "S7": ("PolicyDeniedConnections", "service:policy_drops:rate1m", 0, 3),
}


def first_evaluation(last: pd.Timestamp, start: pd.Timestamp) -> pd.Timestamp:
    """Pierwsza chwila ewaluacji grupy (co 30 s, ostatnia w `last`) nie wcześniejsza niż start."""
    return start + (last - start) % INTERVAL


def evaluations(client, query, last, start, end) -> tuple[pd.Series, int]:
    """Wartości zapytania w chwilach ewaluacji grupy z [start, end] i liczba tych chwil."""
    first = first_evaluation(last, start)
    found = client.query_range(query, first, end, 30)
    values = found[0].values if found else pd.Series(dtype="float64")
    return values, int((end - first) // INTERVAL) + 1


def longest(values: pd.Series) -> dict:
    """Najdłuższy ciąg chwil co 30 s (± 1 s), w których zapytanie zwróciło wartość."""
    best: dict = {"steps": 0, "from": None, "to": None}
    count, first, previous = 0, None, None
    for moment in values.dropna().index:
        if previous is not None and abs(moment - previous - INTERVAL) <= pd.Timedelta(
            seconds=1
        ):
            count += 1
        else:
            count, first = 1, moment
        previous = moment
        if count > best["steps"]:
            best = {
                "steps": count,
                "from": first.round("ms").isoformat(),
                "to": moment.round("ms").isoformat(),
            }
    return best


def maximum(values: pd.Series) -> float | None:
    values = values.dropna()
    return None if values.empty else float(values.max())


def main(
    url: str, directory: Path, transport: httpx.BaseTransport | None = None
) -> dict:
    run = load_run(directory / "run.json")
    with httpx.Client(base_url=url, transport=transport, timeout=30) as http:
        response = http.get("/api/v1/rules", params={"type": "alert"})
        response.raise_for_status()
        groups = response.json()["data"]["groups"]
    last = {group["name"]: pd.Timestamp(group["lastEvaluation"]) for group in groups}
    report: dict = {
        "run": directory.name,
        "last_evaluation": {name: last[name].isoformat() for name in sorted(last)},
        "scenarios": [],
    }
    with PrometheusClient(url, transport=transport) as client:
        for label in load_labels(directory / "labels.jsonl"):
            start, end, target = label.start, label.end + GRACE_AFTER, label.target
            item: dict = {"scenario": label.scenario, "target": target}
            if label.scenario in EXPECTED:
                alert, rule, threshold, required = EXPECTED[label.scenario]
                selector = f'{rule}{{service="{target}"}}'
                phase = last["rules-baseline"]
                metric, steps = evaluations(client, selector, phase, start, end)
                above, _ = evaluations(
                    client, f"{selector} > {threshold}", phase, start, end
                )
                item["rule"] = {
                    "alert": alert,
                    "threshold": threshold,
                    "required_steps": required,
                    "metric_max": maximum(metric),
                    "metric_coverage": len(metric.dropna()) / steps,
                    "longest_true": longest(above),
                }
            flag = (
                f'max by (service) (aiops_anomaly{{service="{target}"}}) == 1 {FRESH}'
            )
            ratio, steps = evaluations(
                client,
                f'max(aiops_anomaly_score{{service="{target}"}})'
                f' / max(aiops_anomaly_threshold{{service="{target}"}})',
                last["ml-anomaly"],
                start,
                end,
            )
            flagged, _ = evaluations(client, flag, last["ml-anomaly"], start, end)
            item["ml"] = {
                "required_steps": 3,
                "max_score_to_threshold": maximum(ratio),
                "coverage": len(ratio.dropna()) / steps,
                "longest_true": longest(flagged),
            }
            hybrid = (
                f"({flag}) and on (service) count by (service) "
                f'(ALERTS{{alertstate="firing", detector="rules", service="{target}"}})'
            )
            confirmed, _ = evaluations(
                client, hybrid, last["hybrid-incident"], start, end
            )
            item["hybrid"] = {"evaluations_true": len(confirmed.dropna())}
            report["scenarios"].append(item)
        health = client.query_samples(
            'ALERTS{component="anomaly-detector", alertstate="firing"}',
            run.start,
            run.end,
        )
    report["detector_health_alerts"] = sorted({s.labels["alertname"] for s in health})
    return report


if __name__ == "__main__":
    print(
        json.dumps(main(sys.argv[1], Path(sys.argv[2])), indent=2, ensure_ascii=False)
    )
PY
cat > reports/t30/diagnoza_offline.py <<'PY'
# Diagnoza niewykryć offline T30: modele jak w aiops.score; w oknie wykrycia pokrycie,
# max wynik/próg, najdłuższy ciąg flag (alert: 3) i stałość kluczowej cechy w rozgrzewce.
# Użycie: python reports/t30/diagnoza_offline.py aiops/data/<id>.parquet reports/runs/<id>
import json
import sys
from pathlib import Path

import pandas as pd

from aiops.evaluation import GRACE_AFTER, load_labels
from aiops.model import load_features, train_services, train_window, warmup

# Cecha, którą scenariusz zmienia najbardziej (docs/architektura.md, „Scenariusze awarii”).
KEY_FEATURE = {
    "S1": "cpu_usage_ratio_of_limit",
    "S2": "memory_working_set_ratio_of_limit",
    "S3": "http_errors_ratio_rate1m",
    "S4": "http_latency_p95_seconds_1m",
    "S5": "restarts_increase5m",
    "S6": "http_requests_rate1m",
    "S7": "policy_drops_rate1m",
}


def longest(flags: pd.Series) -> int:
    """Najdłuższy ciąg kolejnych kroków siatki z flagą (krok bez wyniku przerywa ciąg)."""
    best = count = 0
    for flag in flags:
        count = count + 1 if flag else 0
        best = max(best, count)
    return best


def main(data: Path, directory: Path) -> dict:
    frame = load_features(data)
    window = train_window({})
    labels = load_labels(directory / "labels.jsonl")
    report: dict = {"run": directory.name, "detectors": {}}
    for name in ("isolation-forest", "zscore"):
        detectors = train_services(frame, name, window)
        rows = []
        for label in labels:
            service = frame.xs(label.target, level="service")
            detector = detectors[label.target]
            scores = detector.score(service)
            inside = scores[
                (scores.index >= label.start)
                & (scores.index <= label.end + GRACE_AFTER)
            ]
            feature = KEY_FEATURE[label.scenario]
            rows.append(
                {
                    "scenario": label.scenario,
                    "coverage": float(inside.notna().mean()),
                    "max_score_to_threshold": None
                    if inside.dropna().empty
                    else float(inside.max() / detector.threshold),
                    "longest_flag_steps": longest(inside > detector.threshold),
                    "key_feature": feature,
                    "key_feature_constant_in_warmup": bool(
                        warmup(service, window)[feature].std() == 0
                    ),
                }
            )
        report["detectors"][name] = rows
    return report


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]), Path(sys.argv[2])), indent=2))
PY
cat > reports/t30/zbierz.sh <<'SH'
#!/usr/bin/env bash
# Dane T30 przebiegów z argumentów; pierwszy błąd przerywa.
# Użycie: bash reports/t30/prometheus.sh bash reports/t30/zbierz.sh <run-id>…
set -euo pipefail
url=${PROMETHEUS_URL:?uruchamiaj przez reports/t30/prometheus.sh}
py() { env -u TRAIN_WINDOW uv run --locked python "$@"; }
for run in "$@"; do
  dir="reports/runs/$run"
  data="aiops/data/$run.parquet"
  py -m aiops.evaluate --run "$dir" --prometheus-url "$url" > /dev/null
  py - "$dir/detection-report.json" <<'PY'
import json
import sys

report = json.load(open(sys.argv[1]))
expected = [f"S{n}" for n in range(1, 8)]
for name, item in report["detectors"].items():
    found = [d["scenario"] for d in item["detections"]]
    assert found == expected, f"{name}: {found}"
assert report["truncated_windows"] == [], report["truncated_windows"]
print(f"{sys.argv[1]}: S1–S7, pełne okna wykrycia")
PY
  read -r from to < <(py - "$dir/run.json" <<'PY'
import json
import sys
from datetime import datetime, timedelta

run = json.load(open(sys.argv[1]))
print((datetime.fromisoformat(run["start"]) - timedelta(minutes=30)).isoformat(), run["end"])
PY
)
  py -m aiops.export --prometheus-url "$url" --from "$from" --to "$to" --out "$data"
  py -m aiops.train --data "$data" > "reports/t30/$run-train.json"
  py -m aiops.score --data "$data" --labels "$dir/labels.jsonl" > "reports/t30/$run-if-p99.5.json"
  py -m aiops.score --data "$data" --labels "$dir/labels.jsonl" --detector zscore > "reports/t30/$run-zscore.json"
  py reports/t30/diagnoza.py "$url" "$dir" > "reports/t30/$run-diagnoza.json"
  py reports/t30/diagnoza_offline.py "$data" "$dir" > "reports/t30/$run-diagnoza-offline.json"
  py - "reports/t30/$run-train.json" <<'PY'
import json
import sys

rows = {name: item["rows"] for name, item in json.load(open(sys.argv[1]))["services"].items()}
print(f"{sys.argv[1]}: pełne wiersze rozgrzewki {rows} (oczekiwane 60 każdej usługi)")
PY
done
SH
cat > reports/t30/tabele.py <<'PY'
# Tabele T30 do docs/detekcja.md: miary (przebiegi i razem), wykrycia według scenariusza,
# kolumna „W klastrze”. Użycie: python reports/t30/tabele.py R1 R2
import json
import sys
from pathlib import Path

RUNS = sys.argv[1:]
CLUSTER = ("rules", "ml", "hybrid-or", "hybrid-and")
OFFLINE = {
    "if-p99.5": "IsolationForest p99,5 (offline)",
    "zscore": "z-score p99,5 (offline)",
}
FAMILIES = {"rules": "rules", "ml": "ml", "hybrid-and": "hybrid"}


def load(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def number(value: float | None) -> str:
    return "—" if value is None else f"{value:.2f}".replace(".", ",")


def seconds(value: float | None) -> str:
    return "—" if value is None else f"{value:.0f}"


reports = [load(f"reports/runs/{run}/detection-report.json") for run in RUNS]
# Detektor → [(raport detektora, godziny oceny)] w kolejności przebiegów.
detectors = {
    name: [(report["detectors"][name], report["scored"]["hours"]) for report in reports]
    for name in CLUSTER
}
for key, title in OFFLINE.items():
    scored = [load(f"reports/t30/{run}-{key}.json") for run in RUNS]
    detectors[title] = [(item, item["scored"]["hours"]) for item in scored]

scenarios = [
    f"{d['scenario']} {d['name']}"
    for d in reports[0]["detectors"]["rules"]["detections"]
]
for items in detectors.values():
    for item, _ in items:
        found = [f"{d['scenario']} {d['name']}" for d in item["detections"]]
        assert found == scenarios, (found, scenarios)

print(
    "| Detektor | Przebieg | Wykryte | Recall | Precision | F1 "
    "| Średnie opóźnienie (s) | Fałszywe alarmy / h |"
)
print("|---|---|---|---|---|---|---|---|")
for name, items in detectors.items():
    for run, (item, _) in zip(RUNS, items):
        print(
            f"| {name} | `{run}` | {item['detected']} z {item['scenarios']} "
            f"| {number(item['recall'])} | {number(item['precision'])} "
            f"| {number(item['f1'])} | {seconds(item['mean_delay_seconds'])} "
            f"| {number(item['false_alarms_per_hour'])} |"
        )
    detected = sum(item["detected"] for item, _ in items)
    total = sum(item["scenarios"] for item, _ in items)
    alerts = sum(len(item["alerts"]) for item, _ in items)
    false_alarms = sum(item["false_alarms"] for item, _ in items)
    hours = sum(hours for _, hours in items)
    recall = detected / total
    precision = None if not alerts else (alerts - false_alarms) / alerts
    f1 = (
        0.0
        if not precision or precision + recall == 0
        else 2 * precision * recall / (precision + recall)
    )
    delays = [
        d["delay_seconds"]
        for item, _ in items
        for d in item["detections"]
        if d["delay_seconds"] is not None
    ]
    mean = None if not delays else sum(delays) / len(delays)
    print(
        f"| {name} | razem | {detected} z {total} | {number(recall)} "
        f"| {number(precision)} | {number(f1)} | {seconds(mean)} "
        f"| {number(false_alarms / hours)} |"
    )

print()
print("| Scenariusz | " + " | ".join(detectors) + " |")
print("|---|" + "---|" * len(detectors))
for index, scenario in enumerate(scenarios):
    cells = []
    for items in detectors.values():
        delays = [item["detections"][index]["delay_seconds"] for item, _ in items]
        found = [delay for delay in delays if delay is not None]
        cell = f"{len(found)}/{len(items)}"
        if found:
            cell += " (" + "; ".join(f"{delay:.0f} s" for delay in found) + ")"
        cells.append(cell)
    print(f"| {scenario} | " + " | ".join(cells) + " |")

print()
print("W klastrze (alerty usługi docelowej z wykrycia; w nawiasie liczba przebiegów):")
for index, scenario in enumerate(scenarios):
    parts = []
    for name, family in FAMILIES.items():
        counts: dict[str, int] = {}
        for item, _ in detectors[name]:
            for alertname in item["detections"][index]["alertnames"]:
                counts[alertname] = counts.get(alertname, 0) + 1
        text = ", ".join(f"{a} ({n}/{len(RUNS)})" for a, n in sorted(counts.items()))
        parts.append(f"{family}: {text or '—'}")
    print(f"- {scenario}: " + "; ".join(parts))
PY
```

3. **Dane i tabele:**

```bash
bash reports/t30/prometheus.sh bash reports/t30/zbierz.sh "$R1" "$R2"; echo "exit=$?"   # exit=0
uv run --locked python reports/t30/tabele.py "$R1" "$R2" > reports/t30/tabele.md && cat reports/t30/tabele.md
kubectl --context "$KUBE_CONTEXT" -n aiops get deployment anomaly-detector -o jsonpath='{range .spec.template.spec.containers[0].env[*]}{.name}={.value}{"\n"}{end}' | grep -E '^(DETECTOR|TRAIN_WINDOW)='   # DETECTOR=zscore, TRAIN_WINDOW=30m
```

   - `zbierz.sh` wypisuje dla każdego przebiegu linię `…/detection-report.json: S1–S7, pełne okna wykrycia`, JSON eksportu (`max_gap_seconds`) i linię `pełne wiersze rozgrzewki {'frontend': …, 'orders': …} (oczekiwane 60 każdej usługi)`. Kod ≠ 0: usuń przyczynę z komunikatu i uruchom polecenie jeszcze raz (pliki są nadpisywane).
   - `max_gap_seconds` > 60, mniej niż 60 pełnych wierszy rozgrzewki albo `coverage` < 1 w `reports/t30/<id>-diagnoza-offline.json` opisz przy wynikach offline jako lukę w danych.
   - `tabele.md` ma tabelę miar (każdy detektor: dwa przebiegi i „razem”), tabelę wykryć według scenariusza i linie „W klastrze”; niewykrycia opisuje krok 5 z `detection-report.json` i diagnoz.
4. **docs/detekcja.md, nowa sekcja** przed `## Ryzyka dla innych zadań` (linia 194). Treść w `<…>` uzupełnij z plików z kroków 1–3; tabele kopiuj z `reports/t30/tabele.md` bez zmian:

````markdown
## Ewaluacja na klastrze (T30)

Dwa pełne przebiegi S1–S7 (`chaos/run.py`, S1–S7 po kolei, `--gap 10m`): `<R1>` (<data> <GG:MM>–<GG:MM> UTC) i `<R2>` (<data> <GG:MM>–<GG:MM> UTC). Platformę postawił `make up` od zera z commitu `<reports/t30/deployed-commit.txt>`; `run.json` przebiegów zapisał commity `<commit R1>` i `<commit R2>` (w T30 zmieniają się tylko `aiops.evaluation`, `aiops.score`, nowe moduły CLI i dokumentacja). W klastrze działał detektor `DETECTOR=zscore` z `TRAIN_WINDOW=30m`. Pierwszy przebieg zaczął się po rozgrzewce detektora, drugi 30 min po końcu pierwszego, gdy przez 30 min nie było alertów z etykietą `detector` ani flagi anomalii. <Alerty stanu detektora (`component=anomaly-detector`) w czasie przebiegów: brak. | Alerty stanu detektora w czasie przebiegów: <nazwy z `detector_health_alerts`, przebieg>.>

Ocenę liczy `python -m aiops.evaluate` (kontrakt: [docs/architektura.md](architektura.md#alerty)) według definicji z sekcji „Jak to sprawdziliśmy”: rules to alerty `detector="rules"`, ml to `AnomalyDetected` (kroczący z-score w klastrze), hybrid-or to rules lub ml, hybrid-and to `IncidentConfirmed`. Alert detektora to okres, w którym działa co najmniej jeden jego alert tej samej usługi, więc np. `HighMemory` i `AnomalyDetected` orders w S2 to jeden alert hybrid-or. Raporty `detection-report.md` i `detection-report.json` są w `reports/runs/<id>/` (poza git, kopie w komentarzu w #30). Te same przebiegi oceniono offline: `aiops.export` od 30 min przed startem przebiegu do jego końca i `aiops.score` z IsolationForest p99,5 oraz kroczącym z-score p99,5. Alerty offline liczą się na siatce cech co 30 s, bez opóźnień scrape'u, kroku detektora i ewaluacji alertu, więc ich opóźnienia są krótsze niż w klastrze.

### Miary

<tabela miar z reports/t30/tabele.md>

Wiersz „razem”: recall = wykryte w obu przebiegach / 14, precision = alerty w oknach / wszystkie alerty obu przebiegów, F1 z tych dwóch wartości, średnie opóźnienie ze wszystkich wykryć, fałszywe alarmy / suma godzin oceny.

### Wykrycia według scenariusza

W ilu przebiegach scenariusz został wykryty; w nawiasie opóźnienia od początku okna w kolejnych przebiegach z wykryciem.

<tabela wykryć z reports/t30/tabele.md>

### Które scenariusze gubi każdy detektor i dlaczego

Przyczyny pochodzą z raportów (`active_at_start`, `pending_only`) i diagnoz: warunki alertów policzone w chwilach ewaluacji ich grup w Prometheusie oraz wyniki modeli offline w oknach wykrycia.

- **rules:** <punkty według kroku 5>
- **ml:** <…>
- **hybrid-or:** <…>
- **hybrid-and:** <…>
- **IsolationForest p99,5 (offline):** <…>
- **z-score p99,5 (offline):** <…>

### Wartość ML względem reguł

<akapit według kroku 6>
````

5. **Przyczyny niewykryć.** Dla każdego detektora i każdego scenariusza, którego nie wykrył w co najmniej jednym przebiegu, jeden punkt: „S<n> <nazwa> (<k> z 2 przebiegów): <przyczyna>”; detektor bez niewykryć: „nie gubi żadnego scenariusza”. Przyczynę dla każdego przebiegu z niewykryciem wybierz z pierwszego pasującego wiersza tabeli (dane: wiersz wykrycia w `detection-report.json`, `reports/t30/<id>-diagnoza.json`, `reports/t30/<id>-diagnoza-offline.json`); różne przyczyny w dwóch przebiegach wymień obie, z liczbami z tych plików:

| Detektor | Warunek | Przyczyna |
|---|---|---|
| rules, ml, hybrid-or, hybrid-and | `active_at_start` nie jest `null` | alarm detektora trwał już od `<start>` (`<alertnames>`), więc w oknie nie zaczął się nowy alert |
| rules | S6 | reguły nie mają progu na skok ruchu (tabela „Scenariusze awarii” w architekturze) |
| rules | `rule.metric_coverage` < 0,9 | brak wartości reguły w części ewaluacji (pokrycie `<x>`); przyczyna nieustalona |
| rules | `rule.longest_true.steps` = 0 | warunek `<reguła> > <próg>` nie był spełniony w żadnej ewaluacji grupy (max `<metric_max>`) |
| rules | `rule.longest_true.steps` < `rule.required_steps` | warunek był spełniony najwyżej w `<steps>` z `<required_steps>` kolejnych ewaluacji (max `<metric_max>`), więc `for` zerował licznik; `<alert>` w `pending_only` to potwierdza |
| ml | `ml.coverage` < 0,9 | brak wyniku detektora w części ewaluacji (pokrycie `<x>`, alerty stanu detektora: `<detector_health_alerts>`); przyczyna nieustalona |
| ml | `ml.longest_true.steps` = 0 | świeża flaga nie zapaliła się w żadnej ewaluacji (max wynik/próg `<max_score_to_threshold>`) |
| ml | `ml.longest_true.steps` < 3 | flaga trwała najwyżej `<steps>` ewaluacje, krócej niż `for: 1m` (3 ewaluacje) |
| hybrid-and | rules nie wykrył w tym przebiegu i `hybrid.evaluations_true` = 0 | brak alertu regułowego `firing`, który potwierdziłby incydent |
| hybrid-and | `hybrid.evaluations_true` = 0 | świeża flaga ML i alert regułowy `firing` tej usługi nie wystąpiły w tej samej ewaluacji grupy `hybrid-incident` (najdłuższy ciąg flagi `<ml.longest_true.from>`–`<ml.longest_true.to>`, alert rules od `<alert z wiersza rules>`) |
| hybrid-or | brak `active_at_start` | nie wykryły ani rules, ani ml: przyczyny z ich punktów |
| IsolationForest, z-score (offline) | `longest_flag_steps` = 0 i `key_feature_constant_in_warmup` | `<key_feature>` była stała w rozgrzewce, więc model nie widzi jej zmiany (sekcja „Dlaczego IsolationForest wypada słabo”, punkt 1); max wynik/próg `<x>` |
| IsolationForest, z-score (offline) | `longest_flag_steps` = 0 | wynik nie przekroczył progu (max wynik/próg `<x>`) |
| IsolationForest, z-score (offline) | `longest_flag_steps` < 3 | flaga trwała `<n>` kroki, krócej niż alert `for: 1m` (3 kroki) |
| każdy | żaden wiersz nie pasuje (np. warunek spełniony wystarczająco długo, a alertu brak) | fakty z diagnozy i „przyczyna nieustalona” |

   Przy wierszach offline z `coverage` < 1 dopisz pokrycie okna (np. „pokrycie okna 88,24%”).
6. **Wartość ML względem reguł:** akapit z sześcioma zdaniami, każde z liczbami z tabel: (1) scenariusze wykryte przez ml, a nie przez rules, i odwrotnie (tabela wykryć); (2) średnie opóźnienie ml i rules (wiersze „razem”); (3) fałszywe alarmy na godzinę ml i rules („razem”); (4) recall hybrid-or wobec rules, czyli zysk z dodania ML do reguł; (5) scenariusze z alertem krytycznym `IncidentConfirmed` (hybrid-and) i te, w których nie może powstać, bo brak alertu regułowego; (6) IsolationForest p99,5 offline wobec z-score offline (recall i F1 „razem”) jako uzasadnienie `DETECTOR=zscore`.
7. **docs/detekcja.md, pozostałe miejsca:**
   - linia 3: „Alerty z klastra oceni T30.” → „Alerty z klastra ocenia T30 (sekcja [„Ewaluacja na klastrze (T30)”](#ewaluacja-na-klastrze-t30)).”;
   - linia 9: „oraz detektory hybrydowe (T25) oceni T30 na alertach z klastra.” → „oraz detektory hybrydowe (T25) ocenia T30 na alertach z klastra (sekcja „Ewaluacja na klastrze (T30)”).”;
   - linia 10: „`DETECTOR=isolation-forest` pozostaje do demonstracji metody z karty projektu i do porównań w T30; model uczy się raz po rozgrzewce.” → „`DETECTOR=isolation-forest` pozostaje do demonstracji metody z karty projektu (model uczy się raz po rozgrzewce); T30 porównał go offline z kroczącym z-score na przebiegach z klastra (sekcja „Ewaluacja na klastrze (T30)”).”;
   - linia 180: zdanie „Kolumnę „W klastrze” wypełnia przebieg S1–S7 po wdrożeniu T25 (nie wykonano go jeszcze, patrz niżej).” → „Kolumna „W klastrze” podaje alerty usługi docelowej, które dały wykrycie w dwóch przebiegach T30 (w nawiasie: w ilu przebiegach; sekcja [„Ewaluacja na klastrze (T30)”](#ewaluacja-na-klastrze-t30)).”;
   - linie 184–190: ostatnia komórka `do uzupełnienia` każdego wiersza → tekst po „S<n> <nazwa>: ” z linii „W klastrze” w `reports/t30/tabele.md` (np. `rules: HighMemory (2/2); ml: AnomalyDetected (2/2); hybrid: IncidentConfirmed (2/2)`);
   - linia 192: gdy hybrid-and wykrył S3, S4 i S5 w obu przebiegach, zamień fragment od „Przebieg w klastrze pokaże” do końca akapitu na „W obu przebiegach T30 wspólne okno istniało w S3, S4 i S5 (sekcja „Ewaluacja na klastrze (T30)”).”; w przeciwnym razie zamień „Przebieg w klastrze pokaże, czy wspólne okno istnieje; jeśli nie,” na „W przebiegach T30 wspólnego okna zabrakło w: <scenariusz (przebieg), …>;” i zostaw resztę akapitu;
   - linia 197: „alerty z Prometheusa oceni T30.” → „alerty z Prometheusa ocenia sekcja „Ewaluacja na klastrze (T30)”.”.
8. **docs/bezpieczenstwo.md:**
   - linia 3: „: otwarty pozostaje wiersz T30 (ewaluacja detekcji).” → „; od T30 żaden wiersz nie czeka na zadanie.”;
   - linia 86: cały wiersz → `| Z2 | wychodzący ruch poda jako cecha ML (`service:network_tx_bytes:rate1m`) | T16, T23, T30 | ewaluacja detekcji `python -m aiops.evaluate` na dwóch przebiegach S1–S7 ([docs/detekcja.md](detekcja.md#ewaluacja-na-klastrze-t30)): detektor ml wykrył S6 (skok ruchu frontendu, w którym rośnie m.in. `network_tx_bytes_rate1m`) w <n> z 2 przebiegów; żaden scenariusz S1–S7 nie symuluje eksfiltracji, więc ewaluacja nie mierzy jej wykrycia | działa |` (`<n>` z kolumny ml wiersza S6 w tabeli wykryć).
9. **README.md:** w akapicie podsekcji „Ewaluacja detekcji (aiops.evaluate)” po „pola raportu: [docs/architektura.md](docs/architektura.md#alerty).” dopisz „ Wyniki dwóch przebiegów S1–S7: [docs/detekcja.md](docs/detekcja.md#ewaluacja-na-klastrze-t30).”.
10. **docs/architektura.md:** na końcu linii „Test: `aiops/tests/test_prometheus.py`, …” z Tasku 4 dopisz „ Wyniki na klastrze: [docs/detekcja.md](detekcja.md#ewaluacja-na-klastrze-t30).”.
11. Kontrola: `grep -n 'oceni T30\|do uzupełnienia\|otwarty pozostaje wiersz T30' docs/detekcja.md docs/bezpieczenstwo.md` → brak wyników; `grep -c 'ewaluacja-na-klastrze-t30' README.md docs/architektura.md docs/bezpieczenstwo.md docs/detekcja.md` → co najmniej 1 w każdym; `make lint` → kod 0.

## Critical files & anchors

- `aiops/src/aiops/evaluation.py` — `matching_label` (linia 141) i `evaluate` (147–182): okna domknięte i `step`; z nich korzystają `aiops.score` i `aiops.evaluate`.
- `aiops/src/aiops/score.py` — `_outside` (186: `scored_to + STEP` → `scored_to`), `_window_share` (196), import `STEP` (22) do usunięcia.
- `aiops/src/aiops/prometheus.py` — `query_range` (53–92): obsługa odpowiedzi przenosi się do `_matrix`, bez zmiany zachowania dla `aiops.features` i detektora.
- `docs/detekcja.md` — linie 19, 73, 88, 114–115, 129, 180–192 i nowa sekcja przed linią 194: definicje, przeliczenie T23, kolumna „W klastrze”, wyniki T30.
- `docs/bezpieczenstwo.md` — linie 3 i 86 (wiersz Z2).

## Verification

Z korzenia repozytorium na gałęzi `t30-ewaluacja-detekcji` po Tasku 5, z `export PATH="$(mise bin-paths | tr '\n' ':')$PATH"` i `export KUBE_CONTEXT=kind-secure-k8s-aiops`; klaster z warunku wstępnego działa, skrypty z kroku 2 Tasku 5 są w `reports/t30/`.

1. Statycznie i jednostkowo: `make lint` → kod 0; `make unit` → kod 0 (w `aiops/tests` 181 testów).
2. Nowe zachowanie i przypadki brzegowe (testy z Tasków 1–3): `uv run --locked pytest aiops/tests/test_evaluation.py aiops/tests/test_score.py aiops/tests/test_prometheus.py aiops/tests/test_alerts.py aiops/tests/test_evaluate.py -q` → 71 passed. Obejmują przypadki brzegowe z Tasków 1–3: granice okien (`test_detection_and_false_alarm_definitions[orders-9-True-False]`, `[orders--1-False-False]`), scalanie alertów, pending, alarm na starcie okna, ucięte okno, pokrycie próbkami Watchdog i błędy CLI.
3. CLI: `uv run --locked python -m aiops.evaluate --help` → kod 0, tekst zaczyna się od `usage: python -m aiops.evaluate [-h] --run RUN` (dalej `[--prometheus-url PROMETHEUS_URL]`, zależnie od szerokości terminala w tej samej albo następnej linii).
4. Na klastrze, w podpowłoce z własnym katalogiem tymczasowym: powtarzalność raportu pierwszego przebiegu i przebieg sprzed retencji.

```bash
(
  set -euo pipefail
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  R1=$({ cat reports/t30/przebiegi-*.log 2>/dev/null || true; cat reports/t30/przebiegi.log; } | sed -n 's/^.* end \(t30-s1-s7-[0-9]*T[0-9]*Z\) exit=0$/\1/p' | tail -2 | head -1)
  cp "reports/runs/$R1/detection-report.json" "$work/r1.json"
  bash reports/t30/prometheus.sh sh -c 'uv run --locked python -m aiops.evaluate --run "$1" --prometheus-url "$PROMETHEUS_URL" > /dev/null' _ "reports/runs/$R1"
  cmp "reports/runs/$R1/detection-report.json" "$work/r1.json" && echo "raport identyczny"
  uv run --locked python -c 'import json, sys; r = json.load(open(sys.argv[1])); print([d["scenarios"] for d in r["detectors"].values()], r["truncated_windows"])' "reports/runs/$R1/detection-report.json"   # [7, 7, 7, 7] []
  mkdir "$work/stary"
  printf '{"commit": "x", "start": "2026-12-01T10:00:00+00:00", "end": "2026-12-01T11:00:00+00:00"}\n' > "$work/stary/run.json"
  : > "$work/stary/labels.jsonl"
  if bash reports/t30/prometheus.sh sh -c 'uv run --locked python -m aiops.evaluate --run "$1" --prometheus-url "$PROMETHEUS_URL"' _ "$work/stary"; then echo "BŁĄD: oczekiwany kod 1"; else echo "kod $?"; fi
  ls "$work/stary"
)
# "raport identyczny"; [7, 7, 7, 7] []; stderr "no rule evaluations in Prometheus between 2026-12-01T09:55:00+00:00 and 2026-12-01T11:00:00+00:00 …", "kod 1"; ls: labels.jsonl run.json
```

5. Dokumenty: `git diff --stat origin/main...HEAD` → tylko pliki z Tasków 1–5 (plus plan w `docs/plans/`); kontrole z kroku 5 Tasku 4 i kroku 11 Tasku 5 dają opisane wyniki.

## Assumptions & contingencies

- **Przebieg nieudany:** linia `end … exit=1` albo `exit=130` w `reports/t30/przebiegi.log` oznacza przebieg odrzucony (nie trafia do dokumentów). Przeczytaj log orkiestratora i usuń przyczynę (np. niegotowy orders). Potem `mv reports/t30/przebiegi.log "reports/t30/przebiegi-$(date -u +%Y%m%dT%H%M%SZ).log"` i start jak w kroku 3 warunku wstępnego z liczbą brakujących przebiegów jako argumentem, a gdy jeden przebieg ma już `exit=0`, także ze zmienną `PREVIOUS_END` = `end` z jego `run.json` (`PREVIOUS_END=… nohup .venv/bin/python reports/t30/przebiegi.py 1 > reports/t30/przebiegi.log 2>&1 &`). Do dokumentów idą dwa ostatnie przebiegi z `exit=0` ze wszystkich logów (krok 1 Tasku 5). Zatrzymanie trwającego przebiegu: `pkill -INT -f 'chaos/run.py --run-id t30-'` i czekanie do 120 s na `exit=130`.
- **Brak spokojnego okna przez 3 h** (linia `nie można zacząć przebiegu po 3 h`): znajdź alert z etykietą `detector` z ostatnich 30 min (`max_over_time(ALERTS{detector!=""}[30m])`) i zapytaj użytkownika, czy czekać dalej; reguł ani detektora nie zmieniaj.
- **Detektor niegotowy** ponad 50 min po starcie poda: logi `kubectl -n aiops logs deploy/anomaly-detector`, raz `kubectl -n aiops rollout restart deployment/anomaly-detector`; skrypt przebiegów sam poczeka.
- **Retencja:** krok 3 Tasku 5 musi się skończyć, zanim od chwili 5 min przed startem pierwszego przebiegu miną 3 dni; potem dane trzeba nagrać od nowa.
- **Restart Prometheusa po przebiegach:** faza grup w `diagnoza.py` może być inna, więc przyczyny z kroku 5 Tasku 5 oznacz jako nieustalone.
- **Wyniki inne niż podgląd z T25:** dokumentuj je bez zmian kodu, reguł i progów, z przyczynami według kroku 5 Tasku 5; zmiana detektora albo reguł to decyzja właściciela poza T30.
- **Brak alertów hybrid-and w przebiegu:** precision `null`, w tabelach „—”.

## Po scaleniu (właściciel)

- #30: komentarz z treścią obu `reports/runs/<id>/detection-report.md` i odnośnikiem do sekcji „Ewaluacja na klastrze (T30)”; oba kryteria akceptacji odhaczone.
- #28: komentarz z krokiem dla `e2e.yml` po `chaos/run.py --run-id e2e`:

```yaml
- name: Ewaluacja detekcji (T30)
  run: |
    kubectl --context kind-secure-k8s-aiops -n monitoring port-forward svc/prometheus-operated 9090:9090 > reports/port-forward-prometheus.log 2>&1 &
    for _ in $(seq 30); do curl -sf http://localhost:9090/-/ready > /dev/null && break; sleep 1; done
    uv run --locked python -m aiops.evaluate --run reports/runs/e2e | tee -a "$GITHUB_STEP_SUMMARY"
```

## Open review findings

Plan Review (openai-codex/gpt-6.2-sol, round 3 of 3) found no blockers. These concerns remain open and do not block approval: decide on them when you approve the plan. The plan-review plugin wrote this section; any later review of the plan replaces it.

- [concern] Warunek wstępny, kroki 1–2; Task 5, krok 4: Plan dopuszcza użycie istniejącego klastra, ale `git rev-parse HEAD` zapisuje commit drzewa roboczego, nie wersję działających obrazów i reguł. `make up` buduje i wdraża obrazy z tagiem `:dev`; sukces polecenia nie dowodzi, że istniejące pody używają tych obrazów. Dokumentacja ma mimo to stwierdzić, że klaster postawiono od zera z zapisanego commitu. Fix: Przed rozpoczęciem pomiaru potwierdź wersję faktycznie uruchomionych obrazów, reguł i konfiguracji albo użyj świeżego, dedykowanego klastra. Zapisz potwierdzone pochodzenie wdrożenia i opisz, czy klaster był nowy, czy użyty ponownie.
- [concern] Approach — Pokrycie danymi; Task 3: Watchdog potwierdza dostępność próbek własnej grupy, nie pracę grup `rules-baseline`, `ml-anomaly` i `hybrid-incident`. Jeśli jedna z tych grup nie była załadowana lub nie była oceniana, CLI może zwrócić sukces i policzyć brak telemetrii jako brak wykryć. Fix: Traktuj Watchdog jako kontrolę dostępności danych Prometheusa. Osobno potwierdź pokrycie i stan ocenianych grup dla obu przebiegów; brak takiego potwierdzenia oznacz jako nieznane pokrycie, nie jako wynik detektora.
- [concern] Task 2 — `detector_alerts`; Task 3 — `_detector`; Task 5, kroki 4 i 7: `alertnames` zawiera źródła z całego scalonego okresu. Raport wykrycia i kolumna „W klastrze” nazywają je alertami, które dały wykrycie, choć część mogła dołączyć później, nawet po końcu okna. Test hybrid-or sprawdza poprawne scalanie, ale nie rozróżnia członkostwa w okresie od źródła jego początku. Fix: Rozdziel źródła aktywne przy początku alertu od pełnego składu scalonego okresu. Do wykrycia i kolumny „W klastrze” użyj pierwszej listy; dodaj przypadek, w którym drugie źródło dołącza po oknie.
- [concern] Task 5, krok 2 — `diagnoza.py`; krok 5 — Przyczyny niewykryć: `diagnoza.py` ekstrapoluje historyczne chwile ewaluacji z jednego bieżącego `lastEvaluation` i odpytuje warunki na odtworzonej siatce. To nie jest zapis faktycznych ewaluacji: przesunięcie względem zapisu próbki może zmienić wynik selektora, a brak rzeczywistej ewaluacji nie musi dać pustej wartości w `query_range`. Tabela przedstawia te wyniki jako dowód, że `for` nie został spełniony. Fix: Potwierdzaj przyczyny dostępnymi historycznymi próbkami i stanami alertów; odtworzone warunki opisuj jako przybliżenie. Jeśli diagnoza zależy od niepotwierdzonej fazy lub ciągłości ewaluacji, oznacz przyczynę jako nieustaloną.
- [concern] Task 5, krok 5 — Przyczyny niewykryć; `aiops/src/aiops/model.py:195–233`: Tabela przypisuje obu modelom offline tę samą przyczynę: stała cecha w rozgrzewce oznacza, że model nie widzi jej zmiany. Kroczący z-score używa bieżącej wartości i poprzednich kroków, z dolnym ograniczeniem odchylenia; stała historia nie wyłącza cechy. Dla IsolationForest stałość też należy sprawdzać na pełnych wierszach użytych do treningu, nie na całym oknie przed odrzuceniem braków. Fix: Ogranicz tę interpretację do IsolationForest i sprawdzaj stałość na jego faktycznym zbiorze treningowym. Niewykrycia z-score opisuj wynikiem względem progu, długością flagi i pokryciem.
- [concern] Task 5, krok 6 — Wartość ML względem reguł: Tabela per scenariusz podaje sumy 0/2–2/2 i opóźnienia tylko udanych wykryć. Nie wystarcza do ustalenia, gdzie ML wykrył scenariusz, a reguły nie: dwa wyniki 1/2 mogą oznaczać wykrycie w tym samym lub w przeciwnych przebiegach. Porównanie średnich opóźnień z wierszy „razem” może też zestawiać różne zbiory wykryć. Fix: Ustal zysk i straty na parach `(przebieg, scenariusz)` z raportów JSON. Do porównania szybkości użyj wspólnych wykryć albo wyraźnie zaznacz, że średnie dotyczą różnych zbiorów.
- [concern] Assumptions & contingencies — Przebieg nieudany: Przy wznowieniu `PREVIOUS_END` jest brany z ostatniego udanego przebiegu, nie z ostatniej próby. `chaos/run.py` może zapisać `end` także po przerwaniu. Nieudana próba może zmienić cechy bez wywołania flagi ani alertu, więc jej dane mogą wejść do 30-minutowej rozgrzewki kolejnego zaakceptowanego przebiegu. Fix: Licz przerwę od zakończenia i sprzątnięcia ostatniej próby, również odrzuconej. Oddziel ten znacznik od wyboru dwóch udanych przebiegów do raportu.
- [concern] Task 5, krok 3; Verification, krok 4: Polecenie zbierania danych kończy się przez `; echo "exit=$?"`, więc błąd zbierania nie blokuje generowania tabel z częściowych lub starszych plików. W weryfikacji test retencji tylko wypisuje kod i uruchamia `ls`: kod 0, kod inny niż 1 lub utworzenie raportów nie powodują porażki sprawdzenia. Fix: Uruchamiaj tabelę tylko po udanym zebraniu kompletu danych dla obu identyfikatorów. W teście retencji wymagaj dokładnie kodu 1, oczekiwanego komunikatu i braku obu raportów; każda rozbieżność ma zakończyć sprawdzenie błędem.
- [concern] Task 5, krok 8 — `docs/bezpieczenstwo.md:86`: Wykrycie S6 przez detektor wielocechowy nie dowodzi, że wykorzystał `network_tx_bytes_rate1m`, a szablon wpisuje „działa” nawet przy 0/2 wykryć. To nie jest dowód działania pozycji macierzy dotyczącej wychodzącego ruchu jako cechy ML. Fix: Potwierdź obecność i zmianę tej cechy w rzeczywistych danych wejściowych detektora, niezależnie od wyniku S6. Raportuj wynik detekcji oddzielnie i nie przedstawiaj go jako testu wykrywania eksfiltracji.
