# T23 · Model IsolationForest i trening na rozgrzewce (issue #23)

## Context

Issue #23 (R4 AI/ML, Sprint 3; zależy od T09 i T20, oba zamknięte) wymaga:
- `aiops/model.py` z potokiem na usługę: `StandardScaler` + `IsolationForest(n_estimators=200, random_state=42)`, wynik = −`score_samples`, próg = 99,5. percentyl wyników z rozgrzewki;
- treningu na oknie `TRAIN_WINDOW` (domyślnie 30m, w CI 10m);
- CLI `python -m aiops.train --data <plik>.parquet` i `python -m aiops.score --data <plik>.parquet --labels <labels.jsonl>`;
- testów na danych syntetycznych: skok jest wykrywany, a próg przekracza najwyżej 1% punktów normalnych.

Kryterium akceptacji: offline na nagranym przebiegu S1–S7 wykryte co najmniej 5 z 7 scenariuszy przy najwyżej 2 fałszywych alarmach na godzinę. Jeśli nie, `docs/detekcja.md` opisuje przyczynę i próbę poprawy.

Gałąź T23 powstaje z odświeżonego `main`, nie z bieżącej gałęzi `t22-dashboardy-grafana`. PR #79 (T22) scalono 2026-12-05 o 10:09 UTC (squash `c146c50`), więc `main` ma już dashboardy T22. T23 nie zmienia treści T22, a jego kontrakt (dashboard AIOps) uwzględnia.

Decyzje użytkownika (2026-12-05):
- **Próg:** domyślnie p99,5, jak w issue. Test „≤ 1%” sprawdza pojedyncze punkty. `--percentile 95` służy do porównania offline. Decyzja T09 (p95) w `docs/detekcja.md` zmienia się na podstawie danych z klastra.
- **Próba poprawy:** kroczący z-score jako drugi detektor offline (`--detector zscore`), zawsze oceniany na tym samym przebiegu i porównany z IsolationForest w `docs/detekcja.md`. IsolationForest zostaje modelem T23 (karta projektu). O detektorze w klastrze decyduje T24.

Stan docelowy:
- moduły `aiops.evaluation`, `aiops.model`, `aiops.train` i `aiops.score` z testami (`make unit`);
- przebieg `t23-s1-s7` nagrany na klastrze i oceniony oboma detektorami;
- `docs/detekcja.md` z wynikami na klastrze i nową regułą progu;
- kontrakt modelu w `docs/architektura.md` i polecenia w README.

### Ustalone fakty (sprawdzone 2026-12-05)

- **Repozytorium:**
  - HEAD lokalnie to `t22-dashboardy-grafana` (`2a81dd3`), drzewo czyste.
  - Lokalny `main` i `origin/main` są nieaktualne (`4e946a7`, T21); zdalny `main` = `c146c50` („T22 · Dashboardy Grafana… (#79)”, rodzic `4e946a7`).
  - Drzewo `c146c50` jest identyczne z drzewem `2a81dd3` (`5eb6c84`), więc treść plików na nowym `main` = bieżące drzewo robocze.
  - Numery linii w planie pochodzą z `c146c50`.
  - T22 zmienił `README.md` (podsekcja „### Dashboardy (Grafana)” przed „### Dane i cechy (aiops)”), `docs/architektura.md` (zdanie o kontenerze `anomaly-detector` w linii 290, sekcja „## Dashboardy” w linii 316), `deploy/observability/`, `tests/observability/test_dashboards.py` oraz dokumenty i zrzuty.
  - Nie dotknął `aiops/`, `chaos/`, `pyproject.toml`, `uv.lock`, `Makefile`, `.github/` ani `docs/detekcja.md`.
- **Kontrakt T22 ważny dla T23:** dashboard AIOps (`deploy/observability/dashboards/aiops.json`; `docs/architektura.md`, „Dashboardy”) rysuje dla każdej usługi `max(aiops_anomaly_score{service=…})` i `max(aiops_anomaly_threshold{service=…})` na jednym panelu (`unit: none`, `min: 0`, bez `max`).
  - Wynik musi więc być ≥ 0 i w skali progu. Oba detektory to spełniają: IsolationForest daje ok. 0,5–0,7, z-score liczbę odchyleń.
  - Panele `aiops_*` czekają na T24.
- **Pakiet `aiops`** (`aiops/src/aiops/`):
  - `features.py`: `SERVICES = ("frontend", "orders")`, `STEP_SECONDS = 30`, `FEATURE_COLUMNS` (9 kolumn), `fetch_features`, `max_gap_seconds`;
  - `prometheus.py`;
  - `export.py`: CLI z pomocą po polsku i błędami po angielsku, `main(argv, transport)`, kody 0/1/2.
  - Ramka w Parquet ma `MultiIndex` (`service`, `timestamp` UTC) i pełną siatkę. NaN oznacza brak ewaluacji reguły; bez ruchu `http_*` = 0.
  - Zależności scikit-learn 1.9.1, pandas 3.1.1, numpy 2.5.5 i pyarrow 26.0.1 są już w `aiops/pyproject.toml` i `uv.lock`. T23 nie dodaje zależności.
- **Testy:**
  - `aiops/tests/` ma `__init__.py`, `conftest.py` (`FakePrometheus`, fixtury `recording`, `prometheus`, `window`) i dziś 17 testów.
  - pytest używa `--import-mode=importlib` (`pyproject.toml:46`), więc moduły pomocnicze w katalogu testów nie są importowalne; wspólne dane testowe idą do `conftest.py` jako fixtura.
  - `make unit` = `uv run --locked pytest` (testpaths `aiops`, `chaos`, `libs`, `services`).
  - `make lint` = `ruff check` + `ruff format --check` (ruff 0.17.3, reguły E4, E7, E9, F).
- **Definicje ewaluacji T30** (`aiops/notebooks/01-prototyp.ipynb`; issue #30 powtarza je):
  - komórka 6: `STD_FLOOR`, `Z_MIN_HISTORY = 10`, `firing` (flaga w `for_minutes·2 + 1` kolejnych krokach);
  - komórka 8 (`evaluate`): wykrycie = początek alertu usługi docelowej w [start, end + 5 min); fałszywy alarm = początek alertu poza wszystkimi [start − 1 min, end + 5 min); alerty liczą się od końca rozgrzewki; godziny = kroki po rozgrzewce × 30 s.
- **Etykiety (T21):**
  - `chaos/run.py:338-358` zapisuje `reports/runs/<run-id>/labels.jsonl` (jedna linia JSON na okno: `scenario`, `name`, `target`, `start`, `end`, czasy z `+00:00`) i `run.json` (`commit`, `start`, `end`).
  - Domyślnie biegną S1–S7 po kolei z `--gap 10m`, razem 101 min. `start` w `run.json` to chwila przed pierwszą przerwą.
  - Kontekst kubectl to zmienna `KUBE_CONTEXT` (`chaos/run.py:36`, domyślnie `kind-secure-k8s-aiops`). Grafana: `127.0.0.1:3000`.
  - Ctrl+C (SIGINT) uruchamia sprzątanie i kończy przebieg kodem 130.
  - `reports/` i `aiops/data/` są w `.gitignore`. Katalog `reports/runs/` jest dziś pusty.
- **Dane:**
  - `aiops/data/baseline.parquet` (T20): 2026-11-23 13:16:30–15:16:30 UTC, 241 kroków na usługę, bez luk. Pamięć orders rośnie w nim z 0,152 do 0,181 limitu, bo orders trzyma w pamięci do `MAX_ORDERS` = 10 000 zamówień (`services/orders/src/orders/app.py:29-31,73-74`).
  - EDA (`02-eda.ipynb`, „Wnioski”): `http_errors_ratio_rate1m`, `restarts_increase5m` i `policy_drops_rate1m` mają w ruchu bazowym odchylenie 0 w obu usługach.
- **Klaster (2026-12-05 ok. 10:00 UTC):**
  - kontekst `kind-secure-k8s-aiops` jest w kubeconfig, `/readyz` = `ok`, zmienna `KUBE_CONTEXT` w powłoce nie jest ustawiona;
  - kontenery locust i orders działają od 2026-12-04T19:19:35Z bez restartu; namespace `aiops` jest pusty;
  - Prometheus, 2026-12-05 02:01–09:01 UTC: maksimum `restarts`, `policy_drops` i `http_errors_ratio` = 0 w obu usługach, pamięć orders 0,1735–0,180 limitu;
  - ostatnie 35 min przed 10:20 UTC: 70 ewaluacji reguły CPU na usługę i zera w tych trzech cechach.
  - Retencja Prometheusa: 3 dni.
- **Pomiary szkicem kodu z tego planu** (`aiops.score --labels /dev/null`, `TRAIN_WINDOW=30m`, o ile nie podano inaczej):

| Detektor | Próg | `baseline.parquet` (dryf, 1,51 h): FA/h (alerty) | odsetek punktów z flagą frontend / orders | 2026-12-05 02:01–09:01 (ustalony ruch, 6,51 h): FA/h (alerty) | odsetek punktów z flagą frontend / orders | ustalony ruch, `TRAIN_WINDOW=10m`: FA/h (alerty) |
|---|---|---|---|---|---|---|
| IsolationForest | p99,5 | 3,31 (5) | 18,23% / 19,89% | 0,15 (1) | 2,30% / 0,38% | 2,05 (14) |
| IsolationForest | p95 | 11,93 (18) | 34,25% / 43,09% | 1,54 (10) | 7,43% / 12,68% | 8,77 (60) |
| kroczący z-score | p99,5 | 0,00 (0) | 0% / 0% | 0,00 (0) | 0% / 0,13% | 0,00 (0) |

  - Gdyby historia z-score była równa `TRAIN_WINDOW` (10 min), na tych samych danych dałby 3,95 alarmu na godzinę (27). Z historią 30 min daje 0.
  - Epizod 50% błędów orders 2026-12-04 22:39–22:48 UTC (QA T22, bez etykiety) przy rozgrzewce 21:50–22:20:
    - IsolationForest p99,5 nie podniósł alarmu;
    - z-score podniósł alarm dla frontend i orders o 22:40 (opóźnienie 60 s), `top_features[0]` = `http_errors_ratio_rate1m`.
- **Dane syntetyczne** (generator z Tasku 2, 20 ziaren):
  - IsolationForest uczony na 60 krokach (30 min): średnio 1,33% normalnych punktów powyżej p99,5 (12 z 20 ziaren > 1%). Skok z Tasku 2 nie daje alertu przy 1–2 ziarnach, bo punkt poza zakresem treningu dostaje wynik skrajnego punktu treningowego (nasycenie), a p99,5 z 60 wyników to praktycznie maksimum.
  - Na 480 krokach (4 h): średnio 0,66%, skok wykryty przy 20/20 ziaren, ziarno 0: 0,21%.
  - Z-score na 30 min rozgrzewki: 0% i 20/20, także przy skoku samego udziału 5xx.
- **Szkic kodu z tego planu sprawdzony** w kopii `aiops/` poza repozytorium (`.venv` repozytorium, ruff 0.17.3 z konfiguracją repo):
  - `ruff check` i `ruff format --check` czyste;
  - `pytest -W error` na `aiops/tests` → 91 passed (17 istniejących + 74 nowe);
  - `--help` obu CLI działa;
  - na `baseline.parquet` `aiops.train` daje progi 0.5786657118207204 (frontend) i 0.5906665956877514 (orders);
  - błędne `TRAIN_WINDOW` → kod 2, brakujący plik → kod 1;
  - skrypt eksportu `reports/t23-export.sh` na klastrze (eksport, błąd eksportu, zły i brakujący kontekst), skrypty pomocnicze z kroków 2–3 Tasku 4 (kontrola danych we wszystkich trzech wariantach ustalonego ruchu, podsumowanie raportów) i launcher przebiegu (na procesie zastępczym: PID, SIGINT, `exit=130`) działają.
- **Konwencje:**
  - gałąź `txx-krotki-opis`, PR z `Closes #N`, commity `typ(zakres): opis (Txx)`, PR-y scalane squashem (#75, #79);
  - delivery zapisuje plan w `docs/plans/<data>-<slug>.md` (commit `docs: add delivery plan <slug>`);
  - dokumentacja po polsku, liczby z przecinkiem dziesiętnym;
  - dowód kryteriów akceptacji trafia do komentarza w issue (definicja ukończenia, `docs/karta-projektu.md:163-167`).

## Warunek wstępny (główny agent, przed startem delivery)

1. Gałąź z aktualnego `origin/main` (z T22), nie z `t22-dashboardy-grafana`. Polecenie uruchom z gałęzi innej niż `main` (dziś `t22-dashboardy-grafana`). Łańcuch `&&` zatrzymuje się na brudnym drzewie, błędzie `fetch`, lokalnym `main` z własnymi commitami, bazie bez squasha T22 (`c146c50`) albo już istniejącej gałęzi:

```bash
test -z "$(git status --porcelain)" && test "$(git branch --show-current)" != main \
  && git fetch origin && git fetch origin main:main \
  && test "$(git rev-parse main)" = "$(git rev-parse origin/main)" \
  && git merge-base --is-ancestor c146c50 main \
  && ! git show-ref --verify --quiet refs/heads/t23-model-isolationforest \
  && git switch -c t23-model-isolationforest main \
  && echo "OK: t23-model-isolationforest = main = origin/main $(git rev-parse --short HEAD)"
git merge-base --is-ancestor 2a81dd3 HEAD; test $? -eq 1 && echo "OK: bez commitów gałęzi t22-dashboardy-grafana"
```

   - `git fetch origin main:main` przesuwa lokalny `main` tylko do przodu i odmawia, gdy `main` ma własne commity. Równość z `origin/main` gwarantuje, że ani gałąź, ani diff względem `main` nie zawierają niczego spoza zdalnego `main`.
   - Wymagane są obie linie `OK:`.
   - Bez pierwszej gałąź nie powstała w tym wywołaniu: usuń przyczynę i powtórz krok. Istniejącej gałęzi nie usuwaj bez zgody użytkownika.
   - Bez drugiej (kod 0 albo błąd git) zatrzymaj się.

2. Klaster i stały kontekst. Każde polecenie kubectl, przebieg i eksport w T23 używa kontekstu `kind-secure-k8s-aiops`; jeśli kontekstu nie ma, przerwij. Ten sam zestaw poleceń jest kontrolą stanu klastra przed każdą próbą przebiegu.

```bash
export KUBE_CONTEXT=kind-secure-k8s-aiops
mise exec -- kubectl config get-contexts "$KUBE_CONTEXT" -o name   # kind-secure-k8s-aiops
K="mise exec -- kubectl --context $KUBE_CONTEXT"
P=/api/v1/namespaces/monitoring/services/prometheus-operated:9090/proxy/api/v1/query
$K get --raw /readyz; echo                                         # ok
mkdir -p reports
{ $K -n shop get pods -l app.kubernetes.io/name=orders -o jsonpath='orders {.items[0].status.containerStatuses[0].state.running.startedAt}{"\n"}'
  $K -n loadgen get pods -l app.kubernetes.io/name=locust -o jsonpath='locust {.items[0].status.containerStatuses[0].state.running.startedAt}{"\n"}'
  date -u +'now %FT%TZ'; } | tee reports/t23-precheck.txt
# orders i locust: start co najmniej 6 h przed "now" (2026-12-05: 2026-12-04T19:19:35Z).
# Gdy okno 02:01–09:01 z punktu 3 jest niedostępne: co najmniej 9 h 30 min (wariant awaryjny).
$K get --raw "$P?query=sum%20by(service)(count_over_time(service:cpu_usage_ratio_of_limit%7Bnamespace=%22shop%22%7D%5B35m%5D))"; echo
# frontend i orders, każda wartość ≥ 69 (70 ewaluacji w 35 min)
for rule in service:http_errors_ratio:rate1m service:restarts:increase5m service:policy_drops:rate1m; do
  $K get --raw "$P?query=max%20by(service)(max_over_time(${rule}%7Bnamespace=%22shop%22%7D%5B35m%5D))"; echo
done   # trzy odpowiedzi, każda z frontend i orders o wartości "0"
```

3. Skrypt eksportu i od razu eksport ustalonego ruchu, zanim minie retencja (3 dni: okno jest w Prometheusie do ok. 2026-12-08 02:00 UTC).
   - Skrypt uruchamia własny port-forward na `127.0.0.1` z portem wybranym przez kubectl i bierze ten port z logu swojego wywołania, więc nie trafi do innego Prometheusa na zajętym porcie.
   - Zamyka tylko swój port-forward. Przed eksportem usuwa plik wyjściowy, a po błędzie pliku nie ma.
   - Sprawdzony na klastrze: eksport 30 min (61/61 kroków, kod 0), błąd eksportu (kod 2), zły kontekst i brak `KUBE_CONTEXT` (kod 1); bez pozostawionego pliku i procesu.

```bash
cat > reports/t23-export.sh <<'SH'
#!/usr/bin/env bash
# Użycie: bash reports/t23-export.sh FROM TO OUT. Eksport aiops.export przez własny
# port-forward: kubectl wybiera wolny port na 127.0.0.1, skrypt czyta go z logu tego
# wywołania i zamyka tylko ten port-forward. Po błędzie pliku OUT nie ma.
set -euo pipefail
from=$1 to=$2 out=$3
context=${KUBE_CONTEXT:?KUBE_CONTEXT not set}
kubectl=$(mise which kubectl)
log=$(mktemp)
rm -f "$out"
"$kubectl" --context "$context" -n monitoring \
  port-forward --address 127.0.0.1 svc/prometheus-operated :9090 > "$log" 2>&1 &
pf=$!
trap 'status=$?; kill "$pf" 2>/dev/null || true; rm -f "$log"; [ "$status" -eq 0 ] || rm -f "$out"' EXIT
port=
for _ in $(seq 30); do
  kill -0 "$pf" 2>/dev/null || break
  port=$(sed -n 's/^Forwarding from 127\.0\.0\.1:\([0-9][0-9]*\) -> 9090$/\1/p' "$log" | head -1)
  [ -n "$port" ] && break
  sleep 1
done
if [ -z "$port" ] || ! kill -0 "$pf" 2>/dev/null; then cat "$log" >&2; exit 1; fi
mise exec -- uv run --locked python -m aiops.export \
  --prometheus-url "http://127.0.0.1:$port" --from "$from" --to "$to" --out "$out"
SH
bash reports/t23-export.sh 2026-12-05T02:01:00Z 2026-12-05T09:01:00Z aiops/data/t23-plateau.parquet
# JSON z "rows": {"frontend": 841, "orders": 841} i "max_gap_seconds": {"frontend": 0, "orders": 0}
```

   Kod ≠ 0 albo inne liczby nie wstrzymują przebiegu: Task 4 (krok 2) zapisze przyczynę w `reports/t23/plateau.reason` i użyje wariantu awaryjnego z „Assumptions & contingencies”.

4. Start przebiegu w tle (ok. 101 min, równolegle z Taskami 1–3, bo nie zależy od kodu T23).
   - Start wymaga wolnego katalogu przebiegu, logu i pliku PID oraz udanego `uv sync`; inaczej nic nie startuje.
   - `set -m` w powłoce i w `bash -c` sprawia, że zadanie w tle nie ignoruje SIGINT, więc `kill -INT` uruchamia sprzątanie orkiestratora (sprawdzone na procesie zastępczym: handler `default_int_handler`, w logu `exit=130`).
   - Plik PID zapisuje sam launcher (`$!` procesu Pythona).

```bash
RUN_ID=t23-s1-s7
if [ -e "reports/runs/$RUN_ID" ] || [ -e "reports/$RUN_ID.log" ] || [ -e "reports/$RUN_ID.pid" ]; then
  echo "BŁĄD: RUN_ID $RUN_ID zajęty, weź następny (t23-s1-s7-2, …)"
elif ! mise exec -- uv sync --locked; then
  echo "BŁĄD: uv sync"
else
  set -m
  nohup bash -c 'set -m; PATH="$(dirname "$(mise which kubectl)"):$PATH" .venv/bin/python chaos/run.py --run-id "$0" & echo $! > "reports/$0.pid"; wait $!; echo "exit=$?"' "$RUN_ID" > "reports/$RUN_ID.log" 2>&1 &
  set +m
  started=no
  for _ in $(seq 60); do
    grep -q " run $RUN_ID " "reports/$RUN_ID.log" && { started=yes; break; }
    grep -q '^exit=' "reports/$RUN_ID.log" && break
    sleep 1
  done
  echo "start: $started"; cat "reports/$RUN_ID.log"; ps -o args= -p "$(cat "reports/$RUN_ID.pid")"
fi
# start: yes; w logu "<czas> run t23-s1-s7 …/reports/runs/t23-s1-s7"; ps: .venv/bin/python chaos/run.py --run-id t23-s1-s7
```

   - `BŁĄD:` albo `start: no` oznacza nieudany start. Przy żywym procesie zatrzymaj go jak niżej, wyjaśnij przyczynę (log) i dopiero wtedy ponów start z nowym `RUN_ID`.
   - Zatrzymanie przebiegu (np. błąd klastra w trakcie):
     - sprawdź tożsamość procesu poleceniem `ps` jak wyżej, wyślij `kill -INT "$(cat reports/$RUN_ID.pid)"` i czekaj (do 120 s) na `exit=130`;
     - sprzątanie jest czyste, gdy log nie ma linii `warning: … in loadgen/fault-runner failed` ani `warning: … in intruder/intruder failed`; gdy `fault-runner stop` albo `kill` procesu S6/S7 zawiedzie, orkiestrator tylko ostrzega i i tak kończy się kodem 130 (`chaos/run.py:321-328`);
     - przy takim ostrzeżeniu zatrzymaj się i powtarzaj polecenie z linii ostrzeżenia w jego podzie, np. `$K -n loadgen exec deploy/fault-runner -- fault-runner stop` albo `$K -n intruder exec deploy/intruder -- sh -c 'read pid < /tmp/chaos-s7.pid && kill "$pid"'`, aż przejdzie albo `kill` zgłosi, że procesu już nie ma;
     - następna próba dopiero po kontroli z punktu 2 (orders bez restartu co najmniej 6 h, 35 min bez błędów, restartów i odrzuceń), z nowym `RUN_ID`.
   - W Tasku 4 i w dokumentacji obowiązuje identyfikator przebiegu z `exit=0`.

5. Od startu do linii `exit=` w logu na klastrze działa tylko ruch Locusta i przebieg. Nie uruchamiaj `tests/observability`, `make test-security`, `tests/security/mutation_check.sh`, `make deploy/up/down`, `rollout restart`, poleceń w podach fault-runner i intruder ani drugiego `chaos/run.py`. QA T23 jest offline.

6. Zaraz po `exit=0` (sprawdzaj log między taskami) wyeksportuj przebieg, póki jego rozgrzewka jest w retencji. Zakres: od 30 min przed `start` z `run.json` do `end`, który orkiestrator zapisuje po przerwie `--gap` za S7 (`chaos/run.py:255-262`), więc eksport obejmuje okno wykrycia S7 (koniec + 5 min). Kod ≠ 0: powtórz polecenie. Jeśli Task 4 zastanie brak pliku, wykonuje ten blok w kroku 1:

```bash
read -r FROM TO < <(mise exec -- uv run --locked python -c 'import json, sys, datetime as dt; r = json.load(open(sys.argv[1])); print((dt.datetime.fromisoformat(r["start"]) - dt.timedelta(minutes=30)).isoformat(), r["end"])' "reports/runs/$RUN_ID/run.json")
bash reports/t23-export.sh "$FROM" "$TO" "aiops/data/$RUN_ID.parquet"   # ok. 263 kroki na usługę, max_gap_seconds ≤ 60
```

- Jeśli warunki z punktu 2 nie są spełnione, poczekaj, aż będą (uptime albo czyste 35 min), i powtórz punkt 2.
- Gdy klastra nie ma (`kind get clusters` bez `secure-k8s-aiops`), uruchom `make up` i odczekaj wymagany uptime.
- Gdy klaster nie odpowiada, `make down && make up` uruchamiaj tylko za zgodą użytkownika, bo kasuje historię Prometheusa.
- Jeśli `main` ma nowsze commity w plikach z planu, przeczytaj je ponownie. Edycje są opisane treścią, a numery linii to tylko wskazówki.

## Approach

Kolejność 1 → 2 → 3 → 4.
- Taski 1–3 (Python, pakiet `aiops`) zaczynają od testów, które padają na imporcie (`ModuleNotFoundError`), i kończą się zielonymi testami swoich plików.
- Task 2 używa `aiops.evaluation.alert_state` z Tasku 1, a Task 3 korzysta z obu modułów.
- Task 4 (dokumentacja) wymaga CLI z Tasku 3 i zakończonego przebiegu z warunku wstępnego.

Decyzje wspólne:
- **Moduły i nazwy (kontrakt dla T24 i T30):**
  - `aiops.evaluation`: `Label`, `Alert`, `Detection`, `Evaluation`, `load_labels`, `alert_state`, `alert_starts`, `matching_label`, `evaluate`;
  - `aiops.model`: `TRAIN_WINDOW_ENV`, `THRESHOLD_PERCENTILE = 99.5`, `MIN_TRAIN_ROWS = 10`, `STD_FLOOR`, `ZSCORE_HISTORY = 30 min`, `Z_MIN_HISTORY = 10`, `DETECTORS = ("isolation-forest", "zscore")`;
  - `Detector` (Protocol: `threshold`, `train_rows`, `fit`, `score`, `zscores`), `IsolationForestDetector`, `RollingZScoreDetector`, `parse_window`, `train_window`, `load_features`, `warmup`, `make_detector`, `train_services`;
  - CLI `aiops.train` i `aiops.score`.
  - `aiops/model.py` z issue to `aiops/src/aiops/model.py`, jak reszta pakietu.
- **Bez zapisu modelu.** `aiops.train` wypisuje JSON z oknem rozgrzewki, liczbą wyników i progiem. `aiops.score` uczy sam na rozgrzewce tego samego pliku (potok jest deterministyczny); T24 też uczy w klastrze na rozgrzewce. Nic nie deserializuje modelu z dysku (bez pickle i joblib), a issue nie przewiduje `--model`.
- **Próg i flaga:**
  - próg = `THRESHOLD_PERCENTILE` (99,5) wyników z rozgrzewki;
  - flaga = wynik > próg (ostro, jak w notebooku); wynik NaN nie daje flagi;
  - `--percentile` w obu CLI służy tylko do porównania (p95 z T09).
- **Rozgrzewka:**
  - `TRAIN_WINDOW` = `<N>s` albo `<N>m` (N ≥ 1), domyślnie `30m`, jak `--gap` w `chaos/run.py`;
  - rozgrzewka = [pierwszy krok, pierwszy krok + okno) ramki każdej usługi;
  - mniej niż 10 wyników w rozgrzewce → `ValueError` z nazwą usługi.
  - Historia z-score ma stałe 30 min (`ZSCORE_HISTORY`), czyli pełny okres wahań ruchu Locusta, niezależnie od `TRAIN_WINDOW`; rozgrzewka wyznacza dla z-score tylko próg. Podstawą jest pomiar szkicem z planowania na ustalonym ruchu 2026-12-05 02:01–09:01: historia 10 min dała 3,95 fałszywego alarmu na godzinę, 30 min 0. `aiops.score` nie ma opcji historii, więc dokumentacja podaje ten pomiar jako wynik z planowania.
- **NaN:** IsolationForest uczy się na pełnych wierszach (komentarz T20 w #23). Wiersz z NaN nie ma wyniku. Z-score nie ocenia też kroków z mniej niż 10 wcześniejszymi wartościami.
- **Wejście:** `load_features` przyjmuje tylko ramkę z `aiops.export`: indeks (`service`, `timestamp`) z czasem UTC (`DatetimeIndex`), kolumny `FEATURE_COLUMNS`, dokładnie usługi `frontend` i `orders` i jedną wspólną siatkę z krokiem 30 s (rosnącą, bez powtórzeń i luk). Inna ramka daje kod 1. Oceniany zakres i godziny pochodzą z tej sprawdzonej siatki, a alert `for` liczy kolejne wiersze jako kolejne kroki.
- **Ewaluacja (`aiops.score`):**
  - Granice przedziałów pochodzą z kodu notebooka 01 (komórka 8: `row.start <= start < row.end + GRACE_AFTER`, `lo <= start < hi`): wykrycie w [start, end + 5 min), okno fałszywego alarmu [start − 1 min, end + 5 min), oba prawostronnie otwarte.
  - Issue #30 i `docs/detekcja.md:18` zapisują przedziały domknięte; różnica dotyczy tylko alertu dokładnie w end + 5 min. T23 nie rozstrzyga tego za T30: `docs/detekcja.md` dostaje zdanie o konwencji T23, komentarz w #30 prosi o decyzję, a przypadek „koniec + 5 min” w `test_detection_and_false_alarm_definitions` pilnuje konwencji do tego czasu.
  - Alert `for: 1m` = flaga w 3 kolejnych krokach.
  - Oceniany zakres to kroki siatki od pierwszego kroku ≥ początek + okno do ostatniego, a godziny = liczba tych kroków × 30 s. Pusty zakres (eksport tylko z rozgrzewką) → kod 1.
  - Etykieta poza zakresem → kod 1, bo oznacza zły zakres eksportu: start przed początkiem zakresu albo okno wykrycia [start, end + 5 min) wychodzące za ostatni krok danych (ucięty eksport nie może dać „niewykrytego” scenariusza).
  - Raport podaje `scored_share` (odsetek kroków z wynikiem) i `flagged_share` (odsetek kroków z flagą) każdej usługi oraz `scored_share` okna wykrycia każdej etykiety (`detections`). Mianownikiem obu odsetków i godzin w `false_alarms_per_hour` są wszystkie kroki ocenianego zakresu, także bez wyniku. Na ruchu bez scenariuszy `flagged_share` to odsetek normalnych punktów powyżej progu przy danej rozgrzewce.
- **`top_features`:** 3 cechy o największym |z| w kroku początku alertu, do opisu przyczyn i logu T24. Dla IsolationForest |z| liczy się względem rozgrzewki z odchyleniem ≥ `STD_FLOOR`.
- **Testy syntetyczne:** fixtura `synthetic` w `conftest.py` (ruch w skali z klastra, sinusoida 30 min).
  - Testy IsolationForest „skok wykryty” i „≤ 1%” dotyczą wyłącznie konfiguracji z 4 h danych treningowych; nazwy i komentarze testów to mówią. Dla z-score te same własności sprawdzane są przy 30 min rozgrzewki.
  - Domyślnej 30-min rozgrzewki IsolationForest nie testujemy na „≤ 1%”, bo w ogólności jej nie spełnia. Charakteryzuje ją powtarzalny pomiar:
    - polecenie z punktu 7 Verification: 20 ziaren generatora, oczekiwane średnio 1,33% i > 1% przy 12/20 ziaren, przy 4 h 0,66% i 3/20;
    - `flagged_share` w ustalonym ruchu z klastra.
  - Oba wyniki trafiają do dokumentacji i opisu PR jako ograniczenie, a nie zostają ukryte w wyborze ziarna.
- **T22 na `main`:**
  - edycje T23 nie zmieniają treści T22;
  - `README.md`: tylko linia 168 i nowy akapit z blokiem za nią;
  - `docs/architektura.md`: tylko wstawka między liniami 279 a 280, plus łącze do sekcji „Dashboardy” w tej wstawce.
- Bez zmian: `Makefile`, CI, `pyproject.toml`, `uv.lock`, `deploy/`, notebooki, `docs/backlog.md`, `aiops/src/aiops/{features,prometheus,export}.py`. Przykład eksportu T20 w README (stałe daty listopada) zostaje: T23 dodaje osobny blok, który na nim nie bazuje.

### Task 1: Ewaluacja według definicji T30 (aiops.evaluation)
**Commit:** feat(aiops): ewaluacja detekcji według definicji T30 (T23)

**Files:**
- Create: `aiops/src/aiops/evaluation.py`
- Test: `aiops/tests/test_evaluation.py`

1. Utwórz `aiops/tests/test_evaluation.py`. Polecenie `mise exec -- uv run --locked pytest aiops/tests/test_evaluation.py -q` kończy się błędem zbierania `ModuleNotFoundError: No module named 'aiops.evaluation'`.

```python
import json

import pandas as pd
import pytest
from aiops.evaluation import (
    Alert,
    Label,
    alert_starts,
    alert_state,
    evaluate,
    load_labels,
    matching_label,
)

T0 = pd.Timestamp("2026-12-01T10:00:00Z")
# Przykład linii z docs/architektura.md („Scenariusze awarii”, labels.jsonl).
LINE = {
    "scenario": "S1",
    "name": "cpu",
    "target": "orders",
    "start": "2026-11-24T10:10:00+00:00",
    "end": "2026-11-24T10:14:00+00:00",
}


def at(minutes: float) -> pd.Timestamp:
    return T0 + pd.Timedelta(minutes=minutes)


S1 = Label("S1", "cpu", "orders", at(0), at(4))


def test_alert_fires_when_flag_holds_for_one_minute():
    index = pd.date_range(T0, periods=9, freq="30s")
    flags = pd.Series([False, True, True, True, True, False, True, True, False], index)
    state = alert_state(flags)
    assert state.tolist() == [
        False,
        False,
        False,
        True,
        True,
        False,
        False,
        False,
        False,
    ]
    assert alert_starts(state) == [index[3]]


def test_each_firing_period_has_its_own_start():
    index = pd.date_range(T0, periods=10, freq="30s")
    flags = pd.Series([True] * 4 + [False] + [True] * 5, index)
    assert alert_starts(alert_state(flags)) == [index[2], index[7]]


@pytest.mark.parametrize(
    ("service", "minutes", "detected", "false_alarm"),
    [
        ("orders", 1, True, False),  # w oknie, opóźnienie 1 min
        ("orders", 8.5, True, False),  # koniec + 4,5 min
        ("orders", 9, False, True),  # koniec + 5 min: otwarty (notebook; decyzja T30)
        (
            "orders",
            -0.5,
            False,
            False,
        ),  # start − 30 s: nie wykrycie, nie fałszywy alarm
        ("orders", -1.5, False, True),  # przed start − 1 min
        ("frontend", 1, False, False),  # inna usługa w oknie
    ],
)
def test_detection_and_false_alarm_definitions(service, minutes, detected, false_alarm):
    evaluation = evaluate([Alert(service, at(minutes))], [S1], at(-30), at(30))
    assert evaluation.detected == int(detected)
    assert len(evaluation.false_alarms) == int(false_alarm)


def test_first_target_alert_is_the_detection():
    alerts = [Alert("orders", at(3)), Alert("orders", at(2)), Alert("frontend", at(1))]
    evaluation = evaluate(alerts, [S1], at(-30), at(30))
    [detection] = evaluation.detections
    assert detection.alert == Alert("orders", at(2))
    assert detection.delay == pd.Timedelta(minutes=2)
    assert evaluation.alerts == sorted(alerts, key=lambda alert: alert.start)


def test_only_alerts_in_scored_range_count_and_hours_are_steps():
    alerts = [Alert("orders", at(-31)), Alert("orders", at(10))]
    evaluation = evaluate(alerts, [], at(-30), at(29.5))
    assert evaluation.alerts == [Alert("orders", at(10))]
    assert evaluation.hours == 1.0
    assert evaluation.false_alarms_per_hour == 1.0


def test_empty_scored_range_is_rejected():
    with pytest.raises(ValueError, match="empty scored range"):
        evaluate([], [], at(1), at(0))


def test_alert_matches_first_label_window():
    s2 = Label("S2", "memory", "orders", at(6), at(9))
    assert matching_label(at(5.5), [S1, s2]) == S1
    assert matching_label(at(14.5), [S1, s2]) is None


def test_labels_are_read_from_orchestrator_jsonl(tmp_path):
    path = tmp_path / "labels.jsonl"
    path.write_text(json.dumps(LINE) + "\n\n")
    assert load_labels(path) == [
        Label(
            "S1",
            "cpu",
            "orders",
            pd.Timestamp("2026-11-24T10:10:00Z"),
            pd.Timestamp("2026-11-24T10:14:00Z"),
        )
    ]


def test_empty_labels_file_has_no_labels(tmp_path):
    path = tmp_path / "labels.jsonl"
    path.write_text("")
    assert load_labels(path) == []


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("{", "Expecting property name"),
        ('["S1"]', "expected a JSON object"),
        ('{"scenario": "S1"}', "missing name, target, start, end"),
        (json.dumps(LINE | {"target": "db"}), "unknown target 'db'"),
        (
            json.dumps(LINE | {"start": "2026-11-24T10:10:00"}),
            "expected time with timezone",
        ),
        (
            json.dumps(LINE | {"end": "2026-11-24T10:09:00+00:00"}),
            "end is before start",
        ),
        (json.dumps(LINE | {"start": 1}), "expected ISO 8601 time"),
    ],
)
def test_invalid_label_is_reported_with_line_number(tmp_path, line, message):
    path = tmp_path / "labels.jsonl"
    path.write_text(json.dumps(LINE) + "\n" + line + "\n")
    with pytest.raises(ValueError, match=f"labels.jsonl:2: {message}"):
        load_labels(path)
```

2. Utwórz `aiops/src/aiops/evaluation.py`:

```python
"""Ewaluacja detekcji według definicji T30 (docs/detekcja.md, aiops/notebooks/01-prototyp.ipynb).

- alert = flaga utrzymana przez `for` alertu AnomalyDetected (1 min przy ewaluacji co 30 s,
  czyli w 3 kolejnych krokach); początek alertu to krok, w którym przechodzi w firing;
- wykrycie = pierwszy początek alertu usługi docelowej w [start, end + 5 min),
  opóźnienie = początek alertu − start;
- fałszywy alarm = początek alertu dowolnej usługi poza wszystkimi oknami
  [start − 1 min, end + 5 min).

Etykiety: reports/runs/<id>/labels.jsonl z chaos/run.py (docs/architektura.md,
„Scenariusze awarii”).
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

from aiops.features import SERVICES, STEP_SECONDS

ALERT_FOR = pd.Timedelta(minutes=1)
GRACE_BEFORE = pd.Timedelta(minutes=1)
GRACE_AFTER = pd.Timedelta(minutes=5)
STEP = pd.Timedelta(seconds=STEP_SECONDS)
LABEL_KEYS = ("scenario", "name", "target", "start", "end")


@dataclass(frozen=True)
class Label:
    scenario: str
    name: str
    target: str
    start: pd.Timestamp
    end: pd.Timestamp


@dataclass(frozen=True)
class Alert:
    service: str
    start: pd.Timestamp


@dataclass(frozen=True)
class Detection:
    label: Label
    # Pierwszy alert usługi docelowej w [start, end + GRACE_AFTER) albo None.
    alert: Alert | None

    @property
    def delay(self) -> pd.Timedelta | None:
        return None if self.alert is None else self.alert.start - self.label.start


@dataclass(frozen=True)
class Evaluation:
    detections: list[Detection]
    # Alerty z początkiem w ocenianym zakresie, posortowane po czasie.
    alerts: list[Alert]
    false_alarms: list[Alert]
    hours: float

    @property
    def detected(self) -> int:
        return sum(detection.alert is not None for detection in self.detections)

    @property
    def false_alarms_per_hour(self) -> float:
        return len(self.false_alarms) / self.hours


def load_labels(path: Path) -> list[Label]:
    """Okna scenariuszy z labels.jsonl; pusta linia jest pomijana."""
    labels = []
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        if not line.strip():
            continue
        try:
            labels.append(_label(json.loads(line)))
        except ValueError as exc:
            raise ValueError(f"{path}:{number}: {exc}") from None
    return labels


def _label(item: object) -> Label:
    if not isinstance(item, dict):
        raise ValueError("expected a JSON object")
    missing = [key for key in LABEL_KEYS if key not in item]
    if missing:
        raise ValueError(f"missing {', '.join(missing)}")
    if item["target"] not in SERVICES:
        raise ValueError(f"unknown target {item['target']!r}")
    start, end = _aware(item["start"]), _aware(item["end"])
    if end < start:
        raise ValueError("end is before start")
    return Label(str(item["scenario"]), str(item["name"]), item["target"], start, end)


def _aware(value: object) -> pd.Timestamp:
    if not isinstance(value, str):
        raise ValueError(f"expected ISO 8601 time, got {value!r}")
    moment = datetime.fromisoformat(value)
    if moment.tzinfo is None:
        raise ValueError(f"expected time with timezone, got {value!r}")
    return pd.Timestamp(moment).tz_convert("UTC")


def alert_state(flags: pd.Series, alert_for: pd.Timedelta = ALERT_FOR) -> pd.Series:
    """Stan firing w każdym kroku: flaga prawdziwa w alert_for / STEP + 1 kolejnych krokach.

    `flags`: wartości logiczne na pełnej siatce kroków (kolejne wiersze = kolejne kroki).
    """
    flags = flags.astype(bool)
    run = flags.astype(int).groupby((~flags).cumsum()).cumsum()
    return run > int(alert_for / STEP)


def alert_starts(state: pd.Series) -> list[pd.Timestamp]:
    """Kroki, w których stan przechodzi w firing."""
    started = state & ~state.shift(1, fill_value=False)
    return list(state.index[started])


def matching_label(start: pd.Timestamp, labels: Sequence[Label]) -> Label | None:
    """Pierwsza etykieta, której okno [start − 1 min, end + 5 min) zawiera `start`."""
    for label in labels:
        if label.start - GRACE_BEFORE <= start < label.end + GRACE_AFTER:
            return label
    return None


def evaluate(
    alerts: Sequence[Alert],
    labels: Sequence[Label],
    scored_from: pd.Timestamp,
    scored_to: pd.Timestamp,
) -> Evaluation:
    """Wykrycia i fałszywe alarmy dla alertów z początkiem w [scored_from, scored_to].

    `scored_to` to ostatni oceniany krok; godziny = liczba ocenianych kroków × 30 s.
    """
    if scored_to < scored_from:
        raise ValueError("empty scored range")
    counted = sorted(
        (alert for alert in alerts if scored_from <= alert.start <= scored_to),
        key=lambda alert: (alert.start, alert.service),
    )
    detections = []
    for label in labels:
        hits = [
            alert
            for alert in counted
            if alert.service == label.target
            and label.start <= alert.start < label.end + GRACE_AFTER
        ]
        detections.append(Detection(label, hits[0] if hits else None))
    false_alarms = [
        alert for alert in counted if matching_label(alert.start, labels) is None
    ]
    hours = (scored_to - scored_from + STEP) / pd.Timedelta(hours=1)
    return Evaluation(detections, counted, false_alarms, hours)
```

3. `mise exec -- uv run --locked pytest aiops/tests/test_evaluation.py -q` → `21 passed`; `make lint` → kod 0.

### Task 2: Model IsolationForest i kroczący z-score (aiops.model)
**Commit:** feat(aiops): model IsolationForest i kroczący z-score uczone na rozgrzewce (T23)

**Files:**
- Create: `aiops/src/aiops/model.py`
- Modify: `aiops/tests/conftest.py`
- Test: `aiops/tests/test_model.py`

1. `aiops/tests/conftest.py`:
   - w importach między `import httpx` a `import pytest` dopisz `import numpy as np` i `import pandas as pd`;
   - pod `import pytest` dodaj `from aiops.features import FEATURE_COLUMNS`;
   - na końcu pliku, po fixturze `window`, dopisz dwie puste linie i blok:

```python
# Syntetyczny ruch bazowy w skali z klastra (aiops/notebooks/02-eda.ipynb, „Wnioski”):
# sinusoida 30 min (Locust, T18), CPU, sieć i żądania rosną razem z ruchem, pamięć i p95
# są prawie stałe, błędy, restarty i odrzucenia są zerowe.
SYNTHETIC_START = pd.Timestamp("2026-12-01T00:00:00Z")
RPS_MEAN = {"frontend": 5.0, "orders": 1.5}


class Synthetic:
    """Ramki cech dla testów modelu, ewaluacji i CLI (deterministyczne ziarna)."""

    @staticmethod
    def traffic(steps: int, seed: int, rps_mean: float = 5.0) -> pd.DataFrame:
        """Jedna usługa: indeks `timestamp` co 30 s od SYNTHETIC_START, FEATURE_COLUMNS."""
        rng = np.random.default_rng(seed)
        t = np.arange(steps) * 30.0
        users = rps_mean * (1 + 0.8 * np.sin(2 * np.pi * t / 1800))
        noisy = np.clip(
            users + rng.normal(0, 0.06 * rps_mean, steps), 0.1 * rps_mean, None
        )
        # rate1m: średnia z dwóch kroków, jak w regułach nagrywających.
        rps = pd.Series(noisy).rolling(2, min_periods=1).mean().to_numpy()
        frame = pd.DataFrame(
            {
                "cpu_usage_ratio_of_limit": 0.0028
                + 0.0028 * rps
                + rng.normal(0, 0.0005, steps),
                "memory_working_set_ratio_of_limit": 0.17
                + rng.normal(0, 0.0005, steps),
                "network_rx_bytes_rate1m": 550 * rps * (1 + rng.normal(0, 0.03, steps)),
                "network_tx_bytes_rate1m": 760 * rps * (1 + rng.normal(0, 0.03, steps)),
                "http_requests_rate1m": rps,
                "http_errors_ratio_rate1m": 0.0,
                "http_latency_p95_seconds_1m": 0.00475,
                "restarts_increase5m": 0.0,
                "policy_drops_rate1m": 0.0,
            },
            index=pd.date_range(
                SYNTHETIC_START, periods=steps, freq="30s", name="timestamp"
            ),
        )
        return frame[FEATURE_COLUMNS]

    @staticmethod
    def spike(frame: pd.DataFrame, first: int, steps: int = 6) -> pd.DataFrame:
        """Kopia ze skokiem w krokach [first, first + steps): żądania, CPU i sieć ×5,
        pamięć +0,05 limitu, p95 ×3."""
        spiked = frame.copy()
        rows = spiked.index[first : first + steps]
        for column in (
            "http_requests_rate1m",
            "cpu_usage_ratio_of_limit",
            "network_rx_bytes_rate1m",
            "network_tx_bytes_rate1m",
        ):
            spiked.loc[rows, column] *= 5
        spiked.loc[rows, "memory_working_set_ratio_of_limit"] += 0.05
        spiked.loc[rows, "http_latency_p95_seconds_1m"] *= 3
        return spiked

    @staticmethod
    def features(frontend: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
        """Ramka w formacie aiops.export: MultiIndex (service, timestamp)."""
        return pd.concat({"frontend": frontend, "orders": orders}, names=["service"])

    @classmethod
    def run(cls, steps: int, seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Ruch bazowy frontend i orders z RPS_MEAN, osobne ziarna."""
        return (
            cls.traffic(steps, seed, RPS_MEAN["frontend"]),
            cls.traffic(steps, seed + 1, RPS_MEAN["orders"]),
        )


@pytest.fixture
def synthetic() -> Synthetic:
    return Synthetic()
```

2. Utwórz `aiops/tests/test_model.py`; pytest tego pliku kończy się teraz `ModuleNotFoundError: No module named 'aiops.model'`:

```python
import numpy as np
import pandas as pd
import pytest
from aiops.evaluation import alert_state
from aiops.features import FEATURE_COLUMNS
from aiops.model import (
    DETECTORS,
    STD_FLOOR,
    IsolationForestDetector,
    RollingZScoreDetector,
    make_detector,
    parse_window,
    train_services,
    train_window,
    warmup,
)
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

WINDOW = pd.Timedelta(minutes=30)
WARMUP = 60  # kroki 30 s w domyślnym TRAIN_WINDOW
SPIKE = WARMUP + 120  # skok 1 h po rozgrzewce, 6 kroków (3 min)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("30m", pd.Timedelta(minutes=30)),
        ("10m", pd.Timedelta(minutes=10)),
        ("90s", pd.Timedelta(seconds=90)),
    ],
)
def test_window_is_seconds_or_minutes(value, expected):
    assert parse_window(value) == expected


@pytest.mark.parametrize("value", ["", "30", "0m", "1h", "-5m", "5 m", "1.5m"])
def test_invalid_window_is_rejected(value):
    with pytest.raises(ValueError, match="expected <N>s or <N>m"):
        parse_window(value)


def test_train_window_defaults_to_30m_and_reads_environment():
    assert train_window({}) == WINDOW
    assert train_window({"TRAIN_WINDOW": "10m"}) == pd.Timedelta(minutes=10)


def test_warmup_is_first_window_of_service_frame(synthetic):
    frame = synthetic.traffic(120, seed=0)
    rows = warmup(frame, WINDOW)
    assert len(rows) == WARMUP
    assert rows.index[-1] == frame.index[0] + pd.Timedelta(minutes=29, seconds=30)


def test_isolation_forest_is_pipeline_from_issue(synthetic):
    # Issue #23: StandardScaler + IsolationForest(n_estimators=200, random_state=42),
    # wynik = −score_samples, próg = 99,5. percentyl wyników z rozgrzewki.
    frame = synthetic.traffic(WARMUP + 120, seed=0)
    train = frame.iloc[:WARMUP]
    detector = IsolationForestDetector().fit(train)
    reference = make_pipeline(
        StandardScaler(), IsolationForest(n_estimators=200, random_state=42)
    ).fit(train)
    np.testing.assert_array_equal(
        detector.score(frame).to_numpy(), -reference.score_samples(frame)
    )
    assert detector.threshold == np.percentile(-reference.score_samples(train), 99.5)
    assert detector.train_rows == WARMUP


def test_isolation_forest_skips_rows_with_missing_features(synthetic):
    frame = synthetic.traffic(120, seed=0)
    frame.iloc[[5, 6], 0] = np.nan  # brak ewaluacji reguły w dwóch krokach rozgrzewki
    frame.iloc[100, 4] = np.nan
    detector = IsolationForestDetector().fit(frame.iloc[:WARMUP])
    assert detector.train_rows == WARMUP - 2
    missing = detector.score(frame).isna()
    assert list(np.flatnonzero(missing)) == [5, 6, 100]


def test_isolation_forest_zscores_are_relative_to_warmup_with_floor(synthetic):
    frame = synthetic.traffic(120, seed=0)
    train = frame.iloc[:WARMUP]
    detector = IsolationForestDetector().fit(train)
    expected = (frame - train.mean()) / np.maximum(train.std(ddof=0), STD_FLOOR)
    pd.testing.assert_frame_equal(detector.zscores(frame), expected, rtol=1e-9)


# Issue #23 dla IsolationForest: 4 h danych treningowych (480 kroków), bo z 60 wyników
# 30-min rozgrzewki próg p99,5 to praktycznie najwyższy wynik. Punkt poza zakresem treningu
# ma wynik skrajnego punktu treningowego (nasycenie), więc jeden odstający punkt rozgrzewki
# podnosi próg ponad wynik skoku (docs/detekcja.md, „Wyniki na klastrze (T23)”).
IF_TRAIN = 480


def test_isolation_forest_trained_on_4h_detects_traffic_spike(synthetic):
    frame = synthetic.traffic(IF_TRAIN + 960, seed=0)
    detector = IsolationForestDetector().fit(frame.iloc[:IF_TRAIN])
    spiked = synthetic.spike(frame, first=IF_TRAIN + 120)
    state = alert_state(detector.score(spiked) > detector.threshold)
    # Alert `for: 1m` w [początek, koniec + 5 min), przed skokiem bez alertu.
    assert state.iloc[IF_TRAIN + 120 : IF_TRAIN + 136].any()
    assert not state.iloc[IF_TRAIN : IF_TRAIN + 120].any()


def test_isolation_forest_trained_on_4h_flags_at_most_1_percent_of_normal_points(
    synthetic,
):
    frame = synthetic.traffic(IF_TRAIN + 960, seed=0)
    detector = IsolationForestDetector().fit(frame.iloc[:IF_TRAIN])
    scores = detector.score(frame.iloc[IF_TRAIN:])
    assert (scores > detector.threshold).mean() <= 0.01


def test_zscore_detects_traffic_spike(synthetic):
    frame = synthetic.spike(synthetic.traffic(SPIKE + 120, seed=0), first=SPIKE)
    detector = RollingZScoreDetector().fit(frame.iloc[:WARMUP])
    state = alert_state(detector.score(frame) > detector.threshold)
    assert state.iloc[SPIKE : SPIKE + 16].any()
    assert not state.iloc[WARMUP:SPIKE].any()


def test_zscore_flags_at_most_1_percent_of_normal_points(synthetic):
    frame = synthetic.traffic(WARMUP + 960, seed=0)
    detector = RollingZScoreDetector().fit(frame.iloc[:WARMUP])
    scores = detector.score(frame).iloc[WARMUP:]
    assert (scores > detector.threshold).mean() <= 0.01


def test_zscore_sees_feature_constant_in_warmup(synthetic):
    # S3: udział 5xx jest w rozgrzewce stale 0, więc IsolationForest nie ma po nim podziałów.
    frame = synthetic.traffic(SPIKE + 120, seed=0)
    errors = FEATURE_COLUMNS.index("http_errors_ratio_rate1m")
    frame.iloc[SPIKE : SPIKE + 6, errors] = 0.5
    detector = RollingZScoreDetector().fit(frame.iloc[:WARMUP])
    state = alert_state(detector.score(frame) > detector.threshold)
    assert state.iloc[SPIKE : SPIKE + 6 + 10].any()
    top = detector.zscores(frame).iloc[SPIKE].abs().idxmax()
    assert top == "http_errors_ratio_rate1m"


def test_zscore_scores_only_rows_with_history(synthetic):
    frame = synthetic.traffic(WARMUP, seed=0)
    detector = RollingZScoreDetector().fit(frame)
    assert detector.score(frame).isna().tolist() == [True] * 10 + [False] * 50
    assert detector.train_rows == 50


@pytest.mark.parametrize(
    ("name", "rows", "message"),
    [
        (
            "isolation-forest",
            9,
            "9 complete rows in the training window, need at least 10",
        ),
        ("zscore", 19, "9 scored rows in the training window, need at least 10"),
    ],
)
def test_training_needs_ten_scores(synthetic, name, rows, message):
    frame = synthetic.traffic(rows, seed=0)
    with pytest.raises(ValueError, match=message):
        make_detector(name).fit(frame)


def test_zscore_history_is_previous_30_minutes(synthetic):
    frame = synthetic.traffic(120, seed=0)
    history = frame.iloc[40:100]  # 60 kroków przed krokiem 100, bez niego
    expected = (frame.iloc[100] - history.mean()) / np.maximum(history.std(), STD_FLOOR)
    actual = RollingZScoreDetector().zscores(frame).iloc[100]
    pd.testing.assert_series_equal(actual, expected, check_names=False, rtol=1e-9)


@pytest.mark.parametrize("name", DETECTORS)
def test_each_service_is_trained_on_its_warmup(synthetic, name):
    frame = synthetic.features(*synthetic.run(120))
    detectors = train_services(frame, name, WINDOW)
    assert list(detectors) == ["frontend", "orders"]
    for service, detector in detectors.items():
        own = make_detector(name).fit(frame.xs(service, level="service").iloc[:WARMUP])
        assert detector.threshold == own.threshold


def test_service_without_enough_rows_is_named(synthetic):
    frontend, orders = synthetic.run(120)
    orders.iloc[:55, 0] = np.nan
    with pytest.raises(ValueError, match="^orders: 5 complete rows"):
        train_services(synthetic.features(frontend, orders), "isolation-forest", WINDOW)
```

3. Utwórz `aiops/src/aiops/model.py`:

```python
"""Model detekcji anomalii (T23): osobny detektor dla każdej usługi, uczony na rozgrzewce.

Detektory (docs/detekcja.md):
- `isolation-forest`: StandardScaler + IsolationForest(n_estimators=200, random_state=42),
  wynik = −score_samples (większy = bardziej anomalny);
- `zscore`: kroczący z-score, max |z| po cechach względem poprzednich 30 min danych.

Próg = THRESHOLD_PERCENTILE wyników z rozgrzewki. Rozgrzewka to pierwsze TRAIN_WINDOW
danych usługi: zmienna środowiska, domyślnie 30m (e2e w CI: 10m, T28). Wejście: ramka
aiops.features (indeks service, timestamp, pełna siatka co STEP_SECONDS).
"""

import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol, Self

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from aiops.features import FEATURE_COLUMNS, SERVICES, STEP_SECONDS

TRAIN_WINDOW_ENV = "TRAIN_WINDOW"
DEFAULT_TRAIN_WINDOW = "30m"
STEP = pd.Timedelta(seconds=STEP_SECONDS)
# Próg: percentyl wyników z rozgrzewki (docs/detekcja.md, „Decyzja”).
THRESHOLD_PERCENTILE = 99.5
# Najmniej wyników z rozgrzewki, z których liczy się próg (5 min danych).
MIN_TRAIN_ROWS = 10
N_ESTIMATORS = 200
RANDOM_STATE = 42
# Dolna granica odchylenia cechy dla |z| (aiops/notebooks/01-prototyp.ipynb, komórka 6):
# błędy, restarty i odrzucenia są w ruchu bazowym stale zerowe, więc ich odchylenie to 0.
STD_FLOOR = pd.Series(
    {
        "cpu_usage_ratio_of_limit": 0.02,
        "memory_working_set_ratio_of_limit": 0.02,
        "network_rx_bytes_rate1m": 200.0,
        "network_tx_bytes_rate1m": 500.0,
        "http_requests_rate1m": 0.5,
        "http_errors_ratio_rate1m": 0.01,
        "http_latency_p95_seconds_1m": 0.01,
        "restarts_increase5m": 0.5,
        "policy_drops_rate1m": 0.5,
    }
)[FEATURE_COLUMNS]
# Kroczący z-score: historia punktu to poprzednie 30 min (okres ruchu Locusta, T18),
# niezależnie od TRAIN_WINDOW: 10 min (e2e w CI) nie obejmuje okresu ruchu. Wynik ma
# punkt z co najmniej Z_MIN_HISTORY wcześniejszymi krokami (5 min).
ZSCORE_HISTORY = pd.Timedelta(minutes=30)
Z_MIN_HISTORY = 10
DETECTORS = ("isolation-forest", "zscore")


class Detector(Protocol):
    threshold: float
    # Liczba wyników z rozgrzewki, z których policzono próg.
    train_rows: int

    def fit(self, train: pd.DataFrame) -> Self: ...

    def score(self, frame: pd.DataFrame) -> pd.Series: ...

    def zscores(self, frame: pd.DataFrame) -> pd.DataFrame: ...


def parse_window(value: str) -> pd.Timedelta:
    """`<N>s` albo `<N>m` (N ≥ 1), jak `--gap` w chaos/run.py."""
    match = re.fullmatch(r"(\d+)([sm])", value)
    if match is None or int(match[1]) == 0:
        raise ValueError(f"expected <N>s or <N>m with N >= 1, got {value!r}")
    return pd.Timedelta(int(match[1]), unit="min" if match[2] == "m" else "s")


def train_window(environ: Mapping[str, str] = os.environ) -> pd.Timedelta:
    """Okno rozgrzewki ze zmiennej TRAIN_WINDOW, domyślnie DEFAULT_TRAIN_WINDOW."""
    return parse_window(environ.get(TRAIN_WINDOW_ENV, DEFAULT_TRAIN_WINDOW))


def load_features(path: Path) -> pd.DataFrame:
    """Ramka cech z pliku Parquet zapisanego przez aiops.export."""
    if not path.is_file():
        raise ValueError(f"{path}: no such file")
    frame = pd.read_parquet(path)
    if (
        list(frame.index.names) != ["service", "timestamp"]
        or list(frame.columns) != FEATURE_COLUMNS
    ):
        raise ValueError(
            f"{path}: expected an aiops.export frame "
            f"(index service, timestamp; columns {', '.join(FEATURE_COLUMNS)})"
        )
    present = set(frame.index.get_level_values("service"))
    if present != set(SERVICES):
        raise ValueError(
            f"{path}: expected services {', '.join(SERVICES)}, "
            f"got {', '.join(sorted(present))}"
        )
    # Kolejne wiersze muszą być kolejnymi krokami: alert `for` i godziny oceny liczą kroki.
    grids = [frame.xs(service, level="service").index for service in SERVICES]
    first = grids[0]
    if (
        not isinstance(first, pd.DatetimeIndex)
        or str(first.tz) != "UTC"
        or not first.is_unique
        or not (first[1:] - first[:-1] == STEP).all()
        or not all(grid.equals(first) for grid in grids[1:])
    ):
        raise ValueError(
            f"{path}: expected one UTC grid with a {STEP_SECONDS} s step "
            f"shared by {', '.join(SERVICES)}"
        )
    return frame


def warmup(frame: pd.DataFrame, window: pd.Timedelta) -> pd.DataFrame:
    """Wiersze ramki jednej usługi z [pierwszy krok, pierwszy krok + window)."""
    return frame[frame.index < frame.index[0] + window]


class IsolationForestDetector:
    """StandardScaler + IsolationForest; wynik = −score_samples."""

    def __init__(self, percentile: float = THRESHOLD_PERCENTILE) -> None:
        self.percentile = percentile
        self.pipeline = make_pipeline(
            StandardScaler(),
            IsolationForest(n_estimators=N_ESTIMATORS, random_state=RANDOM_STATE),
        )
        self.threshold = float("nan")
        self.train_rows = 0

    def fit(self, train: pd.DataFrame) -> Self:
        """Uczy na pełnych wierszach (NaN = brak ewaluacji reguły, aiops.features)."""
        rows = train[FEATURE_COLUMNS].dropna()
        if len(rows) < MIN_TRAIN_ROWS:
            raise ValueError(
                f"{len(rows)} complete rows in the training window, "
                f"need at least {MIN_TRAIN_ROWS}"
            )
        self.pipeline.fit(rows)
        scores = -self.pipeline.score_samples(rows)
        self.threshold = float(np.percentile(scores, self.percentile))
        self.train_rows = len(rows)
        return self

    def score(self, frame: pd.DataFrame) -> pd.Series:
        """Wynik każdego wiersza; wiersz z NaN nie ma wyniku (NaN)."""
        features = frame[FEATURE_COLUMNS]
        complete = features.notna().all(axis=1)
        scores = pd.Series(np.nan, index=frame.index, name="score")
        if complete.any():
            scores[complete] = -self.pipeline.score_samples(features[complete])
        return scores

    def zscores(self, frame: pd.DataFrame) -> pd.DataFrame:
        """z każdej cechy względem rozgrzewki; odchylenie nie mniejsze niż STD_FLOOR."""
        scaler = self.pipeline[0]
        std = np.maximum(np.sqrt(scaler.var_), STD_FLOOR.to_numpy())
        return (frame[FEATURE_COLUMNS] - scaler.mean_) / std


class RollingZScoreDetector:
    """Kroczący z-score (docs/detekcja.md, „Alternatywa: kroczący z-score”).

    z = (x − średnia) / odchylenie z poprzednich ZSCORE_HISTORY danych (bez bieżącego
    kroku), odchylenie nie mniejsze niż STD_FLOOR; wynik = max |z| po cechach. Wiersz bez
    Z_MIN_HISTORY wcześniejszych wartości którejś cechy albo z NaN nie ma wyniku. Rozgrzewka
    wyznacza tylko próg.
    """

    def __init__(self, percentile: float = THRESHOLD_PERCENTILE) -> None:
        self.percentile = percentile
        self.threshold = float("nan")
        self.train_rows = 0

    def fit(self, train: pd.DataFrame) -> Self:
        scores = self.score(train).dropna()
        if len(scores) < MIN_TRAIN_ROWS:
            raise ValueError(
                f"{len(scores)} scored rows in the training window, "
                f"need at least {MIN_TRAIN_ROWS}"
            )
        self.threshold = float(np.percentile(scores, self.percentile))
        self.train_rows = len(scores)
        return self

    def score(self, frame: pd.DataFrame) -> pd.Series:
        return self.zscores(frame).abs().max(axis=1, skipna=False).rename("score")

    def zscores(self, frame: pd.DataFrame) -> pd.DataFrame:
        features = frame[FEATURE_COLUMNS]
        history = features.shift(1).rolling(
            int(ZSCORE_HISTORY / STEP), min_periods=Z_MIN_HISTORY
        )
        std = history.std().clip(lower=STD_FLOOR, axis=1)
        return (features - history.mean()) / std


def make_detector(name: str, percentile: float = THRESHOLD_PERCENTILE) -> Detector:
    if name == "isolation-forest":
        return IsolationForestDetector(percentile)
    if name == "zscore":
        return RollingZScoreDetector(percentile)
    raise ValueError(
        f"unknown detector {name!r}, expected one of {', '.join(DETECTORS)}"
    )


def train_services(
    frame: pd.DataFrame,
    name: str,
    window: pd.Timedelta,
    percentile: float = THRESHOLD_PERCENTILE,
) -> dict[str, Detector]:
    """Detektor każdej usługi z SERVICES uczony na rozgrzewce jej ramki."""
    detectors = {}
    for service in SERVICES:
        try:
            detectors[service] = make_detector(name, percentile).fit(
                warmup(frame.xs(service, level="service"), window)
            )
        except ValueError as exc:
            raise ValueError(f"{service}: {exc}") from exc
    return detectors
```

4. `mise exec -- uv run --locked pytest aiops/tests/test_model.py -q` → `27 passed`; `mise exec -- uv run --locked pytest aiops -q` → `65 passed`; `make lint` → kod 0.

### Task 3: CLI aiops.train i aiops.score
**Commit:** feat(aiops): CLI aiops.train i aiops.score do oceny modelu offline (T23)

**Files:**
- Create: `aiops/src/aiops/train.py`
- Create: `aiops/src/aiops/score.py`
- Test: `aiops/tests/test_train.py`
- Test: `aiops/tests/test_score.py`

Testy podają `environ={}` albo jawne `TRAIN_WINDOW`, więc zmienna z powłoki nie zmienia wyniku. `test_train.py` używa `np` w `test_service_without_enough_training_rows_exits_with_error` (`np.nan`); `ruff check` szkicu nie zgłasza F401.

1. Utwórz `aiops/tests/test_train.py`:

```python
import json

import numpy as np
import pandas as pd
import pytest
from aiops.train import main


def write(tmp_path, frame: pd.DataFrame):
    path = tmp_path / "run.parquet"
    frame.to_parquet(path)
    return path


def train(capsys, *args: str, environ: dict[str, str] | None = None) -> dict:
    assert main(list(args), environ={} if environ is None else environ) == 0
    return json.loads(capsys.readouterr().out)


def test_summary_has_warmup_and_threshold_of_each_service(tmp_path, synthetic, capsys):
    data = write(tmp_path, synthetic.features(*synthetic.run(240)))
    summary = train(capsys, "--data", str(data))
    assert summary["data"] == str(data)
    assert summary["detector"] == "isolation-forest"
    assert summary["percentile"] == 99.5
    assert summary["train_window_seconds"] == 1800
    assert list(summary["services"]) == ["frontend", "orders"]
    for service in summary["services"].values():
        assert service["from"] == "2026-12-01T00:00:00+00:00"
        assert service["to"] == "2026-12-01T00:29:30+00:00"
        assert service["rows"] == 60
        assert service["threshold"] > 0


@pytest.mark.parametrize(
    ("detector", "rows"), [("isolation-forest", 20), ("zscore", 10)]
)
def test_train_window_comes_from_environment(
    tmp_path, synthetic, capsys, detector, rows
):
    data = write(tmp_path, synthetic.features(*synthetic.run(240)))
    summary = train(
        capsys,
        "--data",
        str(data),
        "--detector",
        detector,
        environ={"TRAIN_WINDOW": "10m"},
    )
    assert summary["train_window_seconds"] == 600
    assert summary["services"]["orders"]["to"] == "2026-12-01T00:09:30+00:00"
    assert summary["services"]["orders"]["rows"] == rows


def test_lower_percentile_gives_lower_threshold(tmp_path, synthetic, capsys):
    data = write(tmp_path, synthetic.features(*synthetic.run(240)))
    default = train(capsys, "--data", str(data))
    p95 = train(capsys, "--data", str(data), "--percentile", "95")
    for service in ("frontend", "orders"):
        assert (
            p95["services"][service]["threshold"]
            < default["services"][service]["threshold"]
        )


def test_invalid_train_window_is_usage_error(tmp_path, synthetic, capsys):
    data = write(tmp_path, synthetic.features(*synthetic.run(240)))
    with pytest.raises(SystemExit) as exit_info:
        main(["--data", str(data)], environ={"TRAIN_WINDOW": "1h"})
    assert exit_info.value.code == 2
    assert "TRAIN_WINDOW: expected <N>s or <N>m" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["0", "100.5", "abc"])
def test_invalid_percentile_is_usage_error(tmp_path, capsys, value):
    with pytest.raises(SystemExit) as exit_info:
        main(["--data", str(tmp_path / "x.parquet"), "--percentile", value], environ={})
    assert exit_info.value.code == 2
    assert "expected a percentile in (0, 100]" in capsys.readouterr().err


def test_missing_file_exits_with_error(tmp_path, capsys):
    assert main(["--data", str(tmp_path / "missing.parquet")], environ={}) == 1
    assert "missing.parquet: no such file" in capsys.readouterr().err


def test_frame_other_than_export_is_rejected(tmp_path, capsys):
    data = write(tmp_path, pd.DataFrame({"x": [1.0]}))
    assert main(["--data", str(data)], environ={}) == 1
    assert "expected an aiops.export frame" in capsys.readouterr().err


@pytest.mark.parametrize("change", ["missing", "duplicate"])
def test_timestamps_off_the_shared_grid_are_rejected(
    tmp_path, synthetic, capsys, change
):
    # Kolejne wiersze to kolejne kroki: luka albo powtórzony krok zmieniłby czas alertu.
    frontend, orders = synthetic.run(240)
    if change == "missing":
        orders = orders.drop(orders.index[100])
    else:
        orders = pd.concat([orders.iloc[:101], orders.iloc[100:]])
    data = write(tmp_path, synthetic.features(frontend, orders))
    assert main(["--data", str(data)], environ={}) == 1
    assert "expected one UTC grid with a 30 s step" in capsys.readouterr().err


def test_extra_service_is_rejected(tmp_path, synthetic, capsys):
    frontend, orders = synthetic.run(240)
    frame = pd.concat(
        {"db": orders, "frontend": frontend, "orders": orders}, names=["service"]
    )
    data = write(tmp_path, frame)
    assert main(["--data", str(data)], environ={}) == 1
    err = capsys.readouterr().err
    assert "expected services frontend, orders, got db, frontend, orders" in err


def test_non_datetime_timestamps_are_rejected(tmp_path, synthetic, capsys):
    frame = synthetic.features(*synthetic.run(240))
    frame.index = frame.index.set_levels(range(240), level="timestamp")
    data = write(tmp_path, frame)
    assert main(["--data", str(data)], environ={}) == 1
    assert "expected one UTC grid with a 30 s step" in capsys.readouterr().err


def test_service_without_enough_training_rows_exits_with_error(
    tmp_path, synthetic, capsys
):
    frontend, orders = synthetic.run(240)
    orders.iloc[:55, 0] = np.nan
    data = write(tmp_path, synthetic.features(frontend, orders))
    assert main(["--data", str(data)], environ={}) == 1
    assert capsys.readouterr().err.startswith("orders: 5 complete rows")
```

2. Utwórz `aiops/tests/test_score.py`. Pytest obu plików kończy się teraz `ModuleNotFoundError` dla `aiops.train` i `aiops.score`:

```python
import json

import pytest
from aiops.model import DETECTORS
from aiops.score import main

WARMUP = 60
SPIKE = WARMUP + 120  # skok orders 1 h po rozgrzewce, 6 kroków (3 min)
STEPS = WARMUP + 240  # 2 h po rozgrzewce


def label(frame, scenario: str, first: int, steps: int = 6) -> str:
    timestamps = frame.index
    return json.dumps(
        {
            "scenario": scenario,
            "name": "spike",
            "target": "orders",
            "start": timestamps[first].isoformat(),
            "end": timestamps[first + steps].isoformat(),
        }
    )


def write_run(tmp_path, synthetic, *lines: str, orders=None):
    frontend, normal = synthetic.run(STEPS)
    orders = synthetic.spike(normal, SPIKE) if orders is None else orders
    data = tmp_path / "run.parquet"
    synthetic.features(frontend, orders).to_parquet(data)
    labels = tmp_path / "labels.jsonl"
    labels.write_text("".join(line + "\n" for line in lines))
    return data, labels


def score(capsys, data, labels, *args: str) -> dict:
    argv = ["--data", str(data), "--labels", str(labels), *args]
    assert main(argv, environ={}) == 0
    return json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("detector", DETECTORS)
def test_labelled_spike_is_detected_without_false_alarms(
    tmp_path, synthetic, capsys, detector
):
    orders = synthetic.spike(synthetic.run(STEPS)[1], SPIKE)
    data, labels = write_run(tmp_path, synthetic, label(orders, "S9", SPIKE))
    report = score(capsys, data, labels, "--detector", detector)
    assert report["detector"] == detector
    assert report["train_window_seconds"] == 1800
    assert report["scored"] == {
        "from": "2026-12-01T00:30:00+00:00",
        "to": "2026-12-01T02:29:30+00:00",
        "hours": 2.0,
    }
    assert (report["detected"], report["scenarios"]) == (1, 1)
    assert (report["false_alarms"], report["false_alarms_per_hour"]) == (0, 0.0)
    # Każdy oceniany krok ma wynik; flaga w każdym z 6 kroków skoku orders.
    assert report["scored_share"] == {"frontend": 1.0, "orders": 1.0}
    assert report["flagged_share"]["frontend"] == 0.0
    assert report["flagged_share"]["orders"] >= 6 / 240
    [detection] = report["detections"]
    # Flaga w 3 kolejnych krokach: alert minutę po początku skoku (`for: 1m`).
    assert detection["delay_seconds"] == 60
    assert detection["scored_share"] == 1.0
    [alert] = [alert for alert in report["alerts"] if alert["service"] == "orders"]
    assert alert["start"] == detection["alert"]
    assert alert["scenario"] == "S9"
    assert len(alert["top_features"]) == 3


def test_unlabelled_spike_is_false_alarm(tmp_path, synthetic, capsys):
    orders = synthetic.run(STEPS)[1]
    data, labels = write_run(tmp_path, synthetic, label(orders, "S9", WARMUP + 20))
    report = score(capsys, data, labels)
    assert report["detected"] == 0
    assert report["false_alarms"] == 1
    assert report["false_alarms_per_hour"] == 0.5
    assert report["detections"][0]["alert"] is None
    assert report["detections"][0]["delay_seconds"] is None
    assert [alert["scenario"] for alert in report["alerts"]] == [None]


def test_alert_names_features_with_largest_z(tmp_path, synthetic, capsys):
    orders = synthetic.run(STEPS)[1]
    orders.iloc[SPIKE : SPIKE + 6, 0] = 0.97  # S1: CPU orders na limicie
    data, labels = write_run(
        tmp_path, synthetic, label(orders, "S1", SPIKE), orders=orders
    )
    report = score(capsys, data, labels, "--detector", "zscore")
    [alert] = report["alerts"]
    assert alert["top_features"][0] == "cpu_usage_ratio_of_limit"


def test_window_coverage_counts_steps_without_score(tmp_path, synthetic, capsys):
    # Dwa kroki bez cechy w oknie wykrycia (6 kroków okna i 10 po nim).
    orders = synthetic.spike(synthetic.run(STEPS)[1], SPIKE)
    orders.iloc[SPIKE + 8 : SPIKE + 10, 0] = float("nan")
    data, labels = write_run(
        tmp_path, synthetic, label(orders, "S9", SPIKE), orders=orders
    )
    report = score(capsys, data, labels)
    assert report["scored_share"]["orders"] == pytest.approx(238 / 240)
    [detection] = report["detections"]
    assert detection["scored_share"] == 14 / 16
    assert detection["delay_seconds"] == 60


@pytest.mark.parametrize(
    ("first", "message"),
    [
        (
            WARMUP - 2,
            "starts at 2026-12-01T00:29:00+00:00, before the end of the training window 2026-12-01T00:30:00+00:00",
        ),
        # Okno poza danymi i okno, którego 5 min po końcu wychodzi poza dane.
        (STEPS - 4, "after the last data point 2026-12-01T02:29:30+00:00"),
        (STEPS - 12, "detection window ends at 2026-12-01T02:32:00+00:00"),
    ],
)
def test_label_outside_scored_range_is_rejected(
    tmp_path, synthetic, capsys, first, message
):
    orders = synthetic.run(STEPS + 10)[1]  # znaczniki czasu także za końcem danych
    data, labels = write_run(tmp_path, synthetic, label(orders, "S1", first))
    assert main(["--data", str(data), "--labels", str(labels)], environ={}) == 1
    assert message in capsys.readouterr().err


def test_invalid_labels_are_reported(tmp_path, synthetic, capsys):
    data, labels = write_run(tmp_path, synthetic, "{")
    assert main(["--data", str(data), "--labels", str(labels)], environ={}) == 1
    assert "labels.jsonl:1:" in capsys.readouterr().err


def test_export_with_only_warmup_is_rejected(tmp_path, synthetic, capsys):
    data = tmp_path / "warmup.parquet"
    synthetic.features(*synthetic.run(WARMUP)).to_parquet(data)
    labels = tmp_path / "labels.jsonl"
    labels.write_text("")
    assert main(["--data", str(data), "--labels", str(labels)], environ={}) == 1
    assert "no data after the training window (1800s)" in capsys.readouterr().err


def test_scored_range_starts_at_first_step_after_warmup(tmp_path, synthetic, capsys):
    # Okno spoza siatki 30 s: oceniany zakres zaczyna się w pierwszym kroku po nim.
    data, labels = write_run(tmp_path, synthetic)
    argv = ["--data", str(data), "--labels", str(labels)]
    assert main(argv, environ={"TRAIN_WINDOW": "1801s"}) == 0
    assert json.loads(capsys.readouterr().out)["scored"] == {
        "from": "2026-12-01T00:30:30+00:00",
        "to": "2026-12-01T02:29:30+00:00",
        "hours": 239 * 30 / 3600,
    }
```

3. Utwórz `aiops/src/aiops/train.py`:

```python
"""Trening detektora na rozgrzewce z pliku Parquet (T23), bez zapisu modelu.

`uv run python -m aiops.train --data aiops/data/<nazwa>.parquet [--detector zscore]
[--percentile 95]`. Rozgrzewka: pierwsze TRAIN_WINDOW danych każdej usługi (zmienna
środowiska, domyślnie 30m). Wypisuje JSON z oknem, liczbą wyników i progiem każdej usługi.
"""

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from aiops.model import (
    DETECTORS,
    THRESHOLD_PERCENTILE,
    TRAIN_WINDOW_ENV,
    load_features,
    train_services,
    train_window,
    warmup,
)


def add_model_arguments(parser: argparse.ArgumentParser) -> None:
    """Opcje wspólne dla aiops.train i aiops.score."""
    parser.add_argument(
        "--data",
        type=Path,
        required=True,
        help="ramka cech z aiops.export, np. aiops/data/t23-s1-s7.parquet",
    )
    parser.add_argument(
        "--detector",
        choices=DETECTORS,
        default=DETECTORS[0],
        help="isolation-forest (model T23, domyślny) albo zscore (kroczący z-score)",
    )
    parser.add_argument(
        "--percentile",
        type=_percentile,
        default=THRESHOLD_PERCENTILE,
        help=f"percentyl wyników z rozgrzewki jako próg (domyślnie {THRESHOLD_PERCENTILE})",
    )


def _percentile(value: str) -> float:
    try:
        number = float(value)
    except ValueError:
        number = float("nan")
    if not 0 < number <= 100:
        raise argparse.ArgumentTypeError(
            f"expected a percentile in (0, 100], got {value!r}"
        )
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m aiops.train",
        description=f"Trening detektora na rozgrzewce ({TRAIN_WINDOW_ENV}, domyślnie 30m).",
    )
    add_model_arguments(parser)
    return parser


def main(
    argv: Sequence[str] | None = None, environ: Mapping[str, str] = os.environ
) -> int:
    """`environ` podmienia zmienne środowiska w testach."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        window = train_window(environ)
    except ValueError as exc:
        parser.error(f"{TRAIN_WINDOW_ENV}: {exc}")

    try:
        frame = load_features(args.data)
        detectors = train_services(frame, args.detector, window, args.percentile)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1

    services = {}
    for service, detector in detectors.items():
        rows = warmup(frame.xs(service, level="service"), window)
        services[service] = {
            "from": rows.index[0].isoformat(),
            "to": rows.index[-1].isoformat(),
            "rows": detector.train_rows,
            "threshold": detector.threshold,
        }
    summary = {
        "data": str(args.data),
        "detector": args.detector,
        "percentile": args.percentile,
        "train_window_seconds": int(window.total_seconds()),
        "services": services,
    }
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

4. Utwórz `aiops/src/aiops/score.py`:

```python
"""Ocena detektora offline na nagranym przebiegu (T23).

`uv run python -m aiops.score --data aiops/data/<nazwa>.parquet
--labels reports/runs/<id>/labels.jsonl [--detector zscore] [--percentile 95]`.
Trening na rozgrzewce jak aiops.train, potem wynik każdego kroku po rozgrzewce, flaga
wynik > próg, alert `for: 1m` i ewaluacja według definicji T30 (aiops.evaluation).
Wypisuje raport JSON; kryterium T23 (co najmniej 5 z 7 przy najwyżej 2 fałszywych
alarmach na godzinę) czyta się z pól `detected` i `false_alarms_per_hour`.
"""

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import pandas as pd

from aiops.evaluation import (
    GRACE_AFTER,
    STEP,
    Alert,
    Label,
    alert_starts,
    alert_state,
    evaluate,
    load_labels,
    matching_label,
)
from aiops.model import TRAIN_WINDOW_ENV, load_features, train_services, train_window
from aiops.train import add_model_arguments

# Cechy o największym |z| w kroku początku alertu (ten sam wybór zrobi log T24).
TOP_FEATURES = 3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m aiops.score",
        description="Ocena detektora na nagranym przebiegu S1–S7 z etykietami okien.",
    )
    add_model_arguments(parser)
    parser.add_argument(
        "--labels",
        type=Path,
        required=True,
        help="okna scenariuszy z chaos/run.py, np. reports/runs/<id>/labels.jsonl",
    )
    return parser


def main(
    argv: Sequence[str] | None = None, environ: Mapping[str, str] = os.environ
) -> int:
    """`environ` podmienia zmienne środowiska w testach."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        window = train_window(environ)
    except ValueError as exc:
        parser.error(f"{TRAIN_WINDOW_ENV}: {exc}")

    try:
        frame = load_features(args.data)
        labels = load_labels(args.labels)
        detectors = train_services(frame, args.detector, window, args.percentile)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1

    grid = frame.index.get_level_values("timestamp").unique().sort_values()
    scored = grid[grid >= grid[0] + window]
    if scored.empty:
        print(
            f"{args.data}: no data after the training window "
            f"({int(window.total_seconds())}s)",
            file=sys.stderr,
        )
        return 1
    scored_from, scored_to = scored[0], scored[-1]
    problem = _outside(labels, scored_from, scored_to)
    if problem is not None:
        print(problem, file=sys.stderr)
        return 1

    alerts: list[Alert] = []
    top_features: dict[Alert, list[str]] = {}
    service_scores: dict[str, pd.Series] = {}
    scored_share: dict[str, float] = {}
    flagged_share: dict[str, float] = {}
    for service, detector in detectors.items():
        service_frame = frame.xs(service, level="service")
        scores = service_scores[service] = detector.score(service_frame)
        flags = scores > detector.threshold
        scored_share[service] = float(scores.loc[scored_from:].notna().mean())
        flagged_share[service] = float(flags.loc[scored_from:].mean())
        state = alert_state(flags)
        zscores = detector.zscores(service_frame)
        for start in alert_starts(state):
            alert = Alert(service, start)
            alerts.append(alert)
            top = zscores.loc[start].abs().nlargest(TOP_FEATURES)
            top_features[alert] = top.index.tolist()

    evaluation = evaluate(alerts, labels, scored_from, scored_to)
    report = {
        "data": str(args.data),
        "labels": str(args.labels),
        "detector": args.detector,
        "percentile": args.percentile,
        "train_window_seconds": int(window.total_seconds()),
        "thresholds": {
            service: detector.threshold for service, detector in detectors.items()
        },
        # Mianownik obu odsetków i godzin (`scored.hours`) to wszystkie kroki
        # ocenianego zakresu. scored_share: kroki z wynikiem (bez NaN); flagged_share:
        # kroki z flagą (wynik > próg), na ruchu bez scenariuszy to odsetek normalnych
        # punktów powyżej progu.
        "scored_share": scored_share,
        "flagged_share": flagged_share,
        "scored": {
            "from": scored_from.isoformat(),
            "to": scored_to.isoformat(),
            "hours": evaluation.hours,
        },
        "detected": evaluation.detected,
        "scenarios": len(labels),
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
                "delay_seconds": None
                if detection.delay is None
                else int(detection.delay.total_seconds()),
                # Kroki okna wykrycia [start, end + 5 min) usługi docelowej z wynikiem:
                # przy wartości < 1 brak wykrycia może wynikać z luk w danych.
                "scored_share": _window_share(
                    service_scores[detection.label.target], detection.label
                ),
            }
            for detection in evaluation.detections
        ],
        "alerts": [
            {
                "service": alert.service,
                "start": alert.start.isoformat(),
                "scenario": _scenario(alert, labels),
                "top_features": top_features[alert],
            }
            for alert in evaluation.alerts
        ],
    }
    print(json.dumps(report, indent=2))
    return 0


def _outside(
    labels: Sequence[Label], scored_from: pd.Timestamp, scored_to: pd.Timestamp
) -> str | None:
    """Okno w rozgrzewce albo okno wykrycia [start, end + 5 min) za ostatnim krokiem
    danych: zły zakres eksportu."""
    for label in labels:
        if label.start < scored_from:
            return (
                f"label {label.scenario} starts at {label.start.isoformat()}, "
                f"before the end of the training window {scored_from.isoformat()}"
            )
        if label.end + GRACE_AFTER > scored_to + STEP:
            return (
                f"label {label.scenario}: detection window ends at "
                f"{(label.end + GRACE_AFTER).isoformat()}, "
                f"after the last data point {scored_to.isoformat()}"
            )
    return None


def _window_share(scores: pd.Series, label: Label) -> float:
    """Odsetek kroków okna wykrycia [start, end + 5 min) z wynikiem (bez NaN)."""
    inside = (scores.index >= label.start) & (scores.index < label.end + GRACE_AFTER)
    return float(scores[inside].notna().mean())


def _scenario(alert: Alert, labels: Sequence[Label]) -> str | None:
    label = matching_label(alert.start, labels)
    return None if label is None else label.scenario


if __name__ == "__main__":
    sys.exit(main())
```

5. Sprawdzenie:
   - `mise exec -- uv run --locked pytest aiops/tests/test_train.py aiops/tests/test_score.py -q` → `26 passed`;
   - `mise exec -- uv run --locked pytest aiops -q` → `91 passed`;
   - `make lint` → kod 0;
   - `TRAIN_WINDOW=30m mise exec -- uv run --locked python -m aiops.train --data aiops/data/baseline.parquet` → JSON z `"rows": 60` i progami `0.5786657118207204` (frontend) oraz `0.5906665956877514` (orders).

### Task 4: Ocena na przebiegu S1–S7 i dokumentacja modelu
**Commit:** docs: wyniki modelu na klastrze, kontrakt modelu i CLI (T23)

**Files:**
- Modify: `docs/detekcja.md`
- Modify: `docs/architektura.md`
- Modify: `README.md`

Konwencje kroku:
- Polecenia uruchamiaj w korzeniu repozytorium z `export KUBE_CONTEXT=kind-secure-k8s-aiops` i `RUN_ID=<identyfikator z warunku wstępnego>` (domyślnie `t23-s1-s7`).
- Gdy `RUN_ID` jest inny, zamień `t23-s1-s7` na niego we wszystkich tekstach niżej.
- Wyniki trafiają do `reports/t23/` i `aiops/data/`, oba poza git.
- Liczby w dokumentacji mają przecinek dziesiętny i 2 miejsca po przecinku (opóźnienia 1 miejsce, w minutach; odsetki z „%”). Czasy UTC zapisuj jako `RRRR-MM-DD GG:MM`.
- Znaczniki `‹…›` zastępujesz wartościami z pomiarów; w plikach nie może zostać żaden `‹`.

1. Koniec przebiegu, z limitem 150 min:

```bash
PID=$(cat "reports/$RUN_ID.pid")
for _ in $(seq 150); do grep -q '^exit=' "reports/$RUN_ID.log" && break; kill -0 "$PID" 2>/dev/null || { sleep 5; break; }; sleep 60; done
tail -1 "reports/$RUN_ID.log"                 # exit=0
wc -l < "reports/runs/$RUN_ID/labels.jsonl"   # 7
cat "reports/runs/$RUN_ID/run.json"           # "end" nie jest null
ls "aiops/data/$RUN_ID.parquet"               # eksport z punktu 6 warunku wstępnego
```

   Brak `exit=` po pętli przy żywym procesie oznacza zawieszenie. Sprawdź tożsamość procesu (`ps -o args= -p "$PID"` → `.venv/bin/python chaos/run.py --run-id $RUN_ID`), wyślij `kill -INT "$PID"`, poczekaj na `exit=130` i postępuj jak przy nieudanym przebiegu („Assumptions & contingencies”). Brak pliku `aiops/data/$RUN_ID.parquet` przy `exit=0`: wykonaj blok z punktu 6 warunku wstępnego.

2. Kontrola danych. Oba pliki pochodzą ze skryptu `reports/t23-export.sh` (punkty 3 i 6 warunku wstępnego); w tym kroku nic się nie eksportuje.

```bash
mkdir -p reports/t23
rm -f reports/t23/plateau.ok reports/t23/plateau.reason
validate() {
  mise exec -- uv run --locked python - "$@" <<'EOF'
import sys
from pathlib import Path

from aiops.features import max_gap_seconds
from aiops.model import load_features

path, kind = Path(sys.argv[1]), sys.argv[2]
frame = load_features(path)  # usługi, kolumny i wspólna siatka 30 s
zero = ["http_errors_ratio_rate1m", "restarts_increase5m", "policy_drops_rate1m"]
limit = 60 if kind == "run" else 0
problems = [f"{s}: luka {g} s" for s, g in max_gap_seconds(frame).items() if g > limit]
for service in ("frontend", "orders"):
    part = frame.xs(service, level="service")
    complete = part.notna().all(axis=1)
    if kind == "run" and complete.mean() < 0.95:
        problems.append(f"{service}: pełne wiersze {complete.mean():.2%} < 95%")
    checked = part.iloc[:60] if kind == "run" else part
    if checked.isna().any(axis=1).any():
        problems.append(f"{service}: wiersze z NaN w sprawdzanym zakresie")
    if (checked[zero] != 0).any().any():
        problems.append(f"{service}: błędy, restarty albo odrzucenia ≠ 0")
memory = frame.xs("orders", level="service")["memory_working_set_ratio_of_limit"]
spread = memory.max() - memory.min()
if kind == "plateau" and spread > 0.01:
    problems.append(f"orders: zakres pamięci {spread:.4f} > 0,01")
print(
    "OK" if not problems else "; ".join(problems),
    f"(pamięć orders {memory.min():.4f}–{memory.max():.4f})",
)
sys.exit(1 if problems else 0)
EOF
}
validate "aiops/data/$RUN_ID.parquet" run   # OK (pamięć orders …)
if [ ! -e aiops/data/t23-plateau.parquet ]; then
  echo "brak pliku aiops/data/t23-plateau.parquet (eksport z punktu 3 warunku wstępnego)" > reports/t23/plateau.reason
elif out=$(validate aiops/data/t23-plateau.parquet plateau); then
  echo "$out" > reports/t23/plateau.ok
else
  echo "$out" > reports/t23/plateau.reason
fi
cat reports/t23/plateau.ok reports/t23/plateau.reason 2>/dev/null   # oczekiwane: OK (pamięć orders 0.1735–0.1800)
```

   - Kryteria kontroli (obie przechodzą przez `load_features`, więc sprawdzają też usługi, kolumny i wspólną siatkę 30 s):
     - przebieg (`run`): pierwsze 60 kroków (rozgrzewka) pełne i bez błędów, restartów i odrzuceń; co najmniej 95% pełnych wierszy na usługę w całym pliku; najdłuższa luka ≤ 60 s;
     - ustalony ruch (`plateau`): cały plik pełny i bez błędów, restartów i odrzuceń, luki 0 s, zakres pamięci orders ≤ 0,01 limitu.
   - Kontrola przebiegu inna niż `OK`: przebieg do powtórzenia („Assumptions & contingencies”).
   - `reports/t23/plateau.reason` zamiast `plateau.ok` uruchamia wariant awaryjny ustalonego ruchu z „Assumptions & contingencies”.
   - Sprawdzone szkicem: dane z 2026-12-04 (epizod S3) jako przebieg i okno 02:01–09:01 → `OK`; `baseline.parquet` jako ustalony ruch → `orders: zakres pamięci 0.0323 > 0,01`; brak pliku → przyczyna w `plateau.reason`.

3. Pomiary. Każdy raport to osobny JSON z jawnym `TRAIN_WINDOW`; nieudane wywołanie nie zostawia pliku. Ustalony ruch jest liczony tylko przy `reports/t23/plateau.ok`:

```bash
score() {
  local out=$1; shift
  if mise exec -- uv run --locked python -m aiops.score "$@" > "$out.tmp"; then mv "$out.tmp" "$out"
  else rm -f "$out.tmp"; echo "aiops.score failed: $out" >&2; return 1; fi
}
rm -f reports/t23/*.json
DATASETS=baseline; [ -e reports/t23/plateau.ok ] && DATASETS="baseline t23-plateau"
for d in $DATASETS; do
  for tw in 30m 10m; do
    TRAIN_WINDOW=$tw score reports/t23/$d-if-p99.5-$tw.json --data aiops/data/$d.parquet --labels /dev/null
    TRAIN_WINDOW=$tw score reports/t23/$d-if-p95-$tw.json --data aiops/data/$d.parquet --labels /dev/null --percentile 95
    TRAIN_WINDOW=$tw score reports/t23/$d-zscore-$tw.json --data aiops/data/$d.parquet --labels /dev/null --detector zscore
  done
done
L=reports/runs/$RUN_ID/labels.jsonl
TRAIN_WINDOW=30m score reports/t23/run-if-p99.5.json --data "aiops/data/$RUN_ID.parquet" --labels "$L"
TRAIN_WINDOW=30m score reports/t23/run-if-p95.json --data "aiops/data/$RUN_ID.parquet" --labels "$L" --percentile 95
TRAIN_WINDOW=30m score reports/t23/run-zscore.json --data "aiops/data/$RUN_ID.parquet" --labels "$L" --detector zscore
mise exec -- uv run --locked python - <<'EOF'
import json
from pathlib import Path

reports = {
    p.stem: json.loads(p.read_text())
    for p in sorted(Path("reports/t23").glob("*.json"))
}
for name, r in reports.items():
    scored = {s: f"{v:.2%}" for s, v in r["scored_share"].items()}
    flagged = {s: f"{v:.2%}" for s, v in r["flagged_share"].items()}
    thresholds = {s: round(t, 4) for s, t in r["thresholds"].items()}
    print(
        name,
        f"tw={r['train_window_seconds']}",
        f"wykryte={r['detected']}/{r['scenarios']}",
        f"FA={r['false_alarms']}",
        f"FA/h={r['false_alarms_per_hour']:.2f}",
        f"h={r['scored']['hours']:.2f}",
        f"progi={thresholds}",
        f"z_wynikiem={scored}",
        f"z_flagą={flagged}",
    )
runs = ["run-if-p99.5", "run-if-p95", "run-zscore"]
for i, d in enumerate(reports["run-if-p99.5"]["detections"]):
    cells = []
    for k in runs:
        delay = reports[k]["detections"][i]["delay_seconds"]
        cells.append("—" if delay is None else f"{delay / 60:.1f}".replace(".", ","))
    print(f"| {d['scenario']} {d['name']} | " + " | ".join(cells) + " |")
for k in runs:
    for d in reports[k]["detections"]:
        if d["scored_share"] < 1:
            print(
                k, d["scenario"], f"kroki z wynikiem w oknie: {d['scored_share']:.2%}"
            )
    for a in reports[k]["alerts"]:
        start = a["start"][:16].replace("T", " ")
        print(k, a["service"], start, a["scenario"], a["top_features"])
EOF
```

   - Każde `aiops.score failed` zatrzymuje Task 4 do wyjaśnienia; na poprawnych danych nie występuje.
   - Skrypt wypisuje linię na raport: `train_window_seconds`, wykryte, FA, FA/h, godziny, progi oraz odsetki kroków z wynikiem i z flagą. Raporty `-30m` i `run-*` muszą mieć `tw=1800`.
   - Dalej wypisuje 7 wierszy tabeli opóźnień, okna przebiegu z krokami bez wyniku (`scored_share` okna < 1) i wszystkie alerty raportów przebiegu (`usługa`, początek, okno, `top_features`).
   - Wartości oczekiwane to tabela pomiarów z „Ustalone fakty” (ten sam kod i dane); inny pomiar trafia do dokumentacji bez zmian.
   - Pliki `baseline-*-10m` sprawdzają tylko CLI i do dokumentacji nie trafiają.
   - Kryterium T23 dla raportu przebiegu: „tak”, gdy `detected` ≥ 5 i `false_alarms_per_hour` ≤ 2; w przeciwnym razie „nie”.
   - Okna z `scored_share` < 1 trafiają do znacznika `‹POKRYCIE›`, a `scored_share` usług do opisu danych przebiegu.
   - Bez `reports/t23/plateau.ok` (wariant awaryjny bez okna):
     - w każdej komórce tabel i w każdym znaczniku `t23-plateau-*` wpisz `nie zmierzono`;
     - z pozostałych zdań usuń części porównujące ustalony ruch;
     - punkt „ustalony ruch” w liście danych brzmi `**ustalony ruch:** nie zmierzono (<treść reports/t23/plateau.reason>);`.

4. `docs/detekcja.md`:
   - **Linia 3** zastąp linią:

```markdown
Decyzja z prototypu na danych syntetycznych (T09, [`aiops/notebooks/01-prototyp.ipynb`](../aiops/notebooks/01-prototyp.ipynb)), zmieniona danymi z klastra w T23 (próg, sekcja [„Wyniki na klastrze (T23)”](#wyniki-na-klastrze-t23)). Alerty z klastra oceni T30.
```

   - **Linia 18** („Definicje jak w T30: …”): definicje zostają, a na końcu linii, po spacji, dopisz zdanie:

```markdown
Kod notebooka i `aiops.evaluation` (T23) liczą oba przedziały jako prawostronnie otwarte, więc alert dokładnie w end + 5 min jest fałszywym alarmem; konwencję granic rozstrzygnie T30 (#30).
```

   - **„## Decyzja”, linie 7–9**, zastąp trzema punktami:

```markdown
- **Metoda: IsolationForest**, zgodnie z kartą projektu: `aiops.model.IsolationForestDetector` (T23), `StandardScaler` + `IsolationForest(n_estimators=200, random_state=42)`, osobny model dla każdej usługi, uczony na rozgrzewce `TRAIN_WINDOW` (domyślnie 30 min). Wynik = −`score_samples` (większy = bardziej anomalny).
- **Reguła progu: 99,5. percentyl wyników z okna rozgrzewki** (T23, `aiops.model.THRESHOLD_PERCENTILE`). Prototyp wybrał p95, ale na ruchu z klastra bez scenariuszy p95 daje ‹t23-plateau-if-p95-30m FA/h› fałszywego alarmu na godzinę w ustalonym ruchu i ‹baseline-if-p95-30m FA/h› przy rosnącej pamięci orders, a p99,5 ‹t23-plateau-if-p99.5-30m FA/h› i ‹baseline-if-p99.5-30m FA/h› (sekcja „Próg: p95 w prototypie, p99,5 na klastrze”). Pojedyncze przekroczenia odfiltrowuje `for: 1m` alertu `AnomalyDetected`.
- **Wynik T23:** na przebiegu `t23-s1-s7` IsolationForest z progiem p99,5 wykrywa ‹run-if-p99.5 detected› z 7 scenariuszy przy ‹run-if-p99.5 FA/h› fałszywego alarmu na godzinę, więc kryterium T23 (co najmniej 5 z 7 przy najwyżej 2 fałszywych alarmach na godzinę) ‹jest spełnione | nie jest spełnione›. Próba poprawy, kroczący z-score (`--detector zscore`), wykrywa ‹run-zscore detected› z 7 przy ‹run-zscore FA/h›. Ta ocena liczy tylko detektory ML; reguły `PodRestarts` i `PolicyDeniedConnections`, przeznaczone dla S5 i S7, oraz detektory hybrydowe (T25) oceni T30 na alertach z klastra.
```

   - **„## Dlaczego próg p95”, linie 63–67**, zastąp sekcją:

```markdown
## Próg: p95 w prototypie, p99,5 na klastrze

Prototyp (T09) wybrał p95:

- p99,5 z rozgrzewki to praktycznie maksimum, a przez nasycenie wynik anomalii jest tylko trochę wyższy. Na p95 IsolationForest wykrywa ponad dwa razy więcej scenariuszy (3,6 zamiast 1,6 z 7) przy 0,33 fałszywego alarmu na godzinę.
- p90 wykrywa jeszcze więcej (4,55 z 7), ale już przy 1,06 fałszywego alarmu na godzinę bez dryfu. Przy powolnym dryfie fałszywe alarmy rosną: na p95 z 0,82 do 2,22 na godzinę (p90 z dryfem nie mierzyliśmy).

T23 wraca do p99,5 (`aiops.model.THRESHOLD_PERCENTILE`, decyzja z 2026-12-05) na podstawie pomiarów z klastra (sekcja „Wyniki na klastrze (T23)”):

- Na ruchu bez scenariuszy p95 daje ‹baseline-if-p95-30m FA/h› fałszywego alarmu na godzinę przy rosnącej pamięci orders i ‹t23-plateau-if-p95-30m FA/h› w ustalonym ruchu, a p99,5 ‹baseline-if-p99.5-30m FA/h› i ‹t23-plateau-if-p99.5-30m FA/h›. Na przebiegu `t23-s1-s7` p95 wykrywa ‹run-if-p95 detected› z 7 przy ‹run-if-p95 FA/h›, p99,5 ‹run-if-p99.5 detected› z 7 przy ‹run-if-p99.5 FA/h›.
- Kryterium testu z issue T23 („najwyżej 1% punktów normalnych powyżej progu”) dotyczy nowych punktów, nie rozgrzewki. W ustalonym ruchu po 30 min rozgrzewki próg przekracza przy p95 ‹t23-plateau-if-p95-30m flagged frontend› punktów frontend i ‹… orders› orders, a przy p99,5 ‹t23-plateau-if-p99.5-30m flagged frontend› i ‹… orders›. p99,5 więc zbliża ten odsetek do 1%, ale go nie gwarantuje. Testy jednostkowe sprawdzają „≤ 1%” dla IsolationForest na 4 h danych syntetycznych (sekcja „Wyniki na klastrze (T23)”, punkt 2 przyczyn).
- Model uczony raz nie nadąża za dryfem, więc T24 powinien okresowo uczyć go od nowa na ostatnich 30 min bez aktywnych alertów. W T23 tego nie sprawdzaliśmy.
```

   - **„## Alternatywa: kroczący z-score”**: punkty z linii 75 („Jeśli T23 na danych z klastra nie osiągnie kryterium…”) i 76 („To samo |z| na cechę…”) zastąp punktami:

```markdown
- W T23 to próba poprawy: `aiops.model.RollingZScoreDetector` (`--detector zscore`) z historią 30 min niezależnie od `TRAIN_WINDOW`, `STD_FLOOR` z notebooka i progiem p99,5 wyników z rozgrzewki. Wyniki: sekcja „Wyniki na klastrze (T23)”.
- To samo |z| na cechę jest potrzebne w T24 do logu z 3 najważniejszymi cechami (`zscores(frame)` każdego detektora, `top_features` w raporcie `aiops.score`), więc kod się przyda w obu przypadkach.
```

   - **Przed „## Ryzyka dla innych zadań”** (linia 78) wstaw sekcję, a po niej pustą linię:

````markdown
## Wyniki na klastrze (T23)

Model i próba poprawy z `aiops.model` ocenione przez `aiops.score` według definicji T30 z sekcji „Jak to sprawdziliśmy”: rozgrzewka `TRAIN_WINDOW` = 30 min, flaga = wynik > próg, alert `for: 1m`, fałszywe alarmy obu usług łącznie.

- **IsolationForest** (`--detector isolation-forest`): potok z sekcji „Decyzja”, próg p99,5 (model T23) albo p95 (T09, `--percentile 95`).
- **Kroczący z-score** (`--detector zscore`, próba poprawy): definicja z sekcji „Alternatywa: kroczący z-score”, historia 30 min niezależnie od `TRAIN_WINDOW`, `STD_FLOOR` z notebooka, próg p99,5 wyników z rozgrzewki.

Dane (eksport `aiops.export`, katalog `aiops/data/` poza git):

- **dryf pamięci:** `baseline.parquet` (T20), 2026-11-23 13:16–15:16 UTC, ocena 1,51 h po rozgrzewce. Pamięć orders rośnie w tym czasie z 0,152 do 0,181 limitu, bo orders trzyma w pamięci do `MAX_ORDERS` = 10 000 zamówień i magazyn jeszcze się zapełnia;
- **ustalony ruch:** `t23-plateau.parquet`, ‹okno, domyślnie 2026-12-05 02:01–09:01› UTC, ocena ‹scored.hours› h, pamięć orders ‹min–max z pliku› limitu, bez restartów, odrzuceń i błędów;
- **przebieg `t23-s1-s7`:** `chaos/run.py --run-id t23-s1-s7` (S1–S7 po kolei, `--gap 10m`), ‹start z run.json›–‹end z run.json› UTC; orders bez restartu co najmniej 6 h przed rozgrzewką; eksport od 30 min przed startem przebiegu, ocena ‹scored.hours z run-if-p99.5› h, kroki z wynikiem frontend / orders ‹scored_share z run-if-p99.5›.

Ruch bez scenariuszy: fałszywe alarmy na godzinę (w nawiasie liczba alertów) i odsetek kroków z flagą (wynik > próg) frontend / orders:

| Detektor | Próg | Dryf pamięci: FA/h | Dryf pamięci: punkty z flagą | Ustalony ruch: FA/h | Ustalony ruch: punkty z flagą | Ustalony ruch, `TRAIN_WINDOW=10m`: FA/h |
|---|---|---|---|---|---|---|
| IsolationForest | p99,5 | ‹…› | ‹… / …› | ‹…› | ‹… / …› | ‹…› |
| IsolationForest | p95 | ‹…› | ‹… / …› | ‹…› | ‹… / …› | ‹…› |
| kroczący z-score | p99,5 | ‹…› | ‹… / …› | ‹…› | ‹… / …› | ‹…› |

Przebieg `t23-s1-s7` (kryterium T23: co najmniej 5 z 7 przy najwyżej 2 fałszywych alarmach na godzinę):

| Detektor | Próg | Wykryte z 7 | Fałszywe alarmy | Fałszywe alarmy / h | Kryterium |
|---|---|---|---|---|---|
| IsolationForest | p99,5 | ‹…› | ‹…› | ‹…› | ‹tak / nie› |
| IsolationForest | p95 | ‹…› | ‹…› | ‹…› | ‹tak / nie› |
| kroczący z-score | p99,5 | ‹…› | ‹…› | ‹…› | ‹tak / nie› |

Opóźnienie wykrycia w minutach od początku okna („—” = brak wykrycia):

| Scenariusz | IsolationForest p99,5 | IsolationForest p95 | z-score p99,5 |
|---|---|---|---|
‹7 wierszy z kroku 3, S1 cpu … S7 scan›

Kroki bez wyniku w oknach wykrycia (`scored_share` okna < 100%): ‹POKRYCIE›.

### Przyczyny

1. **Cechy stałe w rozgrzewce.** Na klastrze `http_errors_ratio_rate1m`, `restarts_increase5m` i `policy_drops_rate1m` mają w ruchu bazowym odchylenie 0 w obu usługach (`aiops/notebooks/02-eda.ipynb`, „Wnioski”), więc IsolationForest nie ma po nich podziałów (sekcja „Dlaczego IsolationForest wypada słabo”, punkt 1). S3 (błędy), S7 (odrzucenia) i restarty w S5 może zobaczyć tylko przez inne cechy. ‹ZDANIE-1›
2. **Nasycenie i próg z 60 wyników.** p99,5 z 60 wyników 30-min rozgrzewki to praktycznie najwyższy wynik rozgrzewki (progi na przebiegu: frontend ‹thresholds.frontend z run-if-p99.5, 3 miejsca›, orders ‹thresholds.orders, 3 miejsca›). Punkt poza zakresem treningu dostaje wynik skrajnego punktu treningowego niezależnie od odległości, więc jeden odstający punkt rozgrzewki podnosi próg ponad wynik anomalii. Z tego powodu testy jednostkowe sprawdzają własności z issue dla IsolationForest na 4 h danych syntetycznych. Przy 60 krokach odsetek normalnych punktów powyżej p99,5 zależy od rozgrzewki: średnio 1,33% na 20 rozgrzewkach syntetycznych (0,66% przy 4 h) i ‹t23-plateau-if-p99.5-30m flagged frontend› / ‹… orders› w ustalonym ruchu z klastra. ‹ZDANIE-2›
3. **Dryf.** Model uczony raz nie nadąża za wolną zmianą. Przy rosnącej pamięci orders IsolationForest p99,5 daje ‹baseline-if-p99.5-30m FA/h› fałszywego alarmu na godzinę i flaguje ‹baseline-if-p99.5-30m flagged frontend› / ‹… orders› punktów, a w ustalonym ruchu ‹t23-plateau-if-p99.5-30m FA/h›. Po `make up` pamięć orders rośnie kilka godzin, aż magazyn zamówień się zapełni, a restart w S5 zaczyna to od nowa. ‹ZDANIE-3›
4. **Krótka rozgrzewka.** `TRAIN_WINDOW=10m` (e2e w CI, T28) nie obejmuje okresu ruchu Locusta (30 min): IsolationForest p99,5 ma w ustalonym ruchu ‹t23-plateau-if-p99.5-10m FA/h› fałszywego alarmu na godzinę. Kroczący z-score ma historię 30 min niezależnie od rozgrzewki i zostaje przy ‹t23-plateau-zscore-10m FA/h›. Historię 30 min wybrano pomiarem z planowania T23 (szkic kodu, ustalony ruch 2026-12-05 02:01–09:01): z historią 10 min z-score dawał tam 3,95 fałszywego alarmu na godzinę. `aiops.score` nie ma opcji historii, więc tego pomiaru nie powtarza.

### Próba poprawy: kroczący z-score

Kroczący z-score wykrywa ‹run-zscore detected› z 7 scenariuszy przy ‹run-zscore FA/h› fałszywego alarmu na godzinę, więc kryterium T23 ‹spełnia | nie spełnia›. Widzi cechy stałe w rozgrzewce, bo odchylenie ma dolną granicę `STD_FLOOR`, a jego 30-minutowa historia przesuwa się razem z dryfem. ‹ZDANIE-4›

### Wniosek

‹WNIOSEK›
````

   Reguły znaczników (dane z `reports/t23/*.json`):
   - Tabele: liczby z kroku 3. Komórka FA/h ma postać `FA/h (FA)`, np. `3,31 (5)`; komórka punktów z flagą to `frontend / orders` w procentach z 2 miejscami, np. `2,30% / 0,38%`.
   - Szablony zdań niżej: `<…>` zastąp wartością z raportu.
   - `‹POKRYCIE›`: „brak”, gdy każde okno w trzech raportach `run-*` ma `scored_share` 1; inaczej lista „<scenariusz> (<detektor> <odsetek>)” z linii skryptu z kroku 3, np. „S5 (IsolationForest p99,5 93,75%, z-score 93,75%)”.
   - `‹ZDANIE-1›`: wykrycie każdego z S3, S5 i S7 przez IsolationForest p99,5, czyli pole `detections[].alert` różne od `null`:

```markdown
Na przebiegu IsolationForest p99,5 <wykrywa | nie wykrywa> S3, <wykrywa | nie wykrywa> S5 i <wykrywa | nie wykrywa> S7.
```

     Dla każdego okna S3, S5 i S7 z alertem IsolationForest p99,5 (pole `alerts[].scenario`) dopisz zdanie:

```markdown
Alert <usługa> o <GG:MM> ma najwyższe |z| dla <top_features rozdzielone przecinkami, w backtickach>.
```

   - `‹ZDANIE-2›`:

```markdown
Niewykryte przez IsolationForest p99,5 spośród S1, S2, S4 i S6: <lista albo „żadne”>.
```

   - `‹ZDANIE-3›`: alerty IsolationForest p99,5 z `"scenario": null`; „po S5” oznacza początek alertu ≥ `end` okna S5:

```markdown
Fałszywe alarmy IsolationForest p99,5 na przebiegu: <„brak” albo lista „<usługa> <GG:MM> (<top_features>)”>; <N> z nich zaczyna się po S5 i ma `memory_working_set_ratio_of_limit` wśród `top_features`.
```

   - `‹ZDANIE-4›` (raport `run-zscore.json`):

```markdown
Niewykryte: <lista albo „brak”>. Fałszywe alarmy: <„brak” albo lista „<usługa> <GG:MM> (<top_features>)”>.
```

   - `‹WNIOSEK›`: dwa zdania. Pierwsze, gdy IsolationForest p99,5 spełnia kryterium:

```markdown
IsolationForest z progiem p99,5 spełnia kryterium T23 na przebiegu `t23-s1-s7`.
```

     W przeciwnym razie, z „spełnia” albo „też nie spełnia” według wiersza z-score w tabeli przebiegu:

```markdown
IsolationForest z progiem p99,5 nie spełnia kryterium T23 na przebiegu `t23-s1-s7`; przyczyny są wyżej, a próba poprawy (kroczący z-score) ‹spełnia | też nie spełnia› kryterium.
```

     Drugie zdanie zawsze:

```markdown
Wybór detektora w klastrze (IsolationForest zgodnie z kartą projektu, kroczący z-score albo IsolationForest z okresowym douczaniem) należy do T24; `aiops.model` dostarcza oba detektory (`make_detector`), a z-score potrzebuje w T24 cech z ostatnich 30 min zamiast 5.
```

   - **„## Ryzyka dla innych zadań”:** nagłówek zostaje, bo `docs/architektura.md` linkuje `#ryzyka-dla-innych-zadań`. W punkcie „Dane są syntetyczne” (linia 81) ostatnie zdanie („Liczby detekcji z klastra da T30.”) zastąp zdaniem:

```markdown
Liczby z klastra dla modelu są w sekcji „Wyniki na klastrze (T23)”; alerty z Prometheusa oceni T30.
```

     Po tym punkcie, na końcu pliku, dopisz punkt:

```markdown
- **Rozgrzewka i dryf w klastrze (T24, T28).** Z `TRAIN_WINDOW=10m` (e2e w CI) IsolationForest p99,5 daje w ustalonym ruchu ‹t23-plateau-if-p99.5-10m FA/h› fałszywego alarmu na godzinę. Przy pamięci orders rosnącej po `make up` albo po S5 IsolationForest uczony raz daje ‹baseline-if-p99.5-30m FA/h›. Kroczący z-score potrzebuje w T24 cech z ostatnich 30 min na każdą ocenę.
```

5. `docs/architektura.md`: między linią 278 („Test: `aiops/tests` (bez klastra, `make unit`) …”) z pustą linią po niej a linią 280 („- **Detektor (T24).**”) wstaw blok, zakończony pustą linią. Linie 280–290 (tabela detektora i zdanie T22 o kontenerze `anomaly-detector`) zostają bez zmian:

```markdown
- **Model (T23).** `aiops.model` uczy osobny detektor dla `frontend` i `orders` na rozgrzewce i ocenia ramkę cech z punktu wyżej (wynik ≥ 0, większy = bardziej anomalny):
  - rozgrzewka: pierwsze `TRAIN_WINDOW` danych usługi; zmienna środowiska `<N>s` albo `<N>m` (N ≥ 1), domyślnie `30m` (e2e w CI: `10m`, T28); czyta ją `train_window()`, a `train_services(frame, detector, window)` zwraca wytrenowany detektor każdej usługi;
  - `isolation-forest` (model T23): `StandardScaler` + `IsolationForest(n_estimators=200, random_state=42)`, wynik = −`score_samples`; `zscore` (próba poprawy): max |z| po cechach względem poprzednich 30 min danych, niezależnie od `TRAIN_WINDOW`, z odchyleniem nie mniejszym niż `STD_FLOOR`;
  - próg = 99,5. percentyl wyników z rozgrzewki (`THRESHOLD_PERCENTILE`), flaga anomalii = wynik > próg; skala wyniku i progu zależy od detektora, więc `aiops_anomaly_score` i `aiops_anomaly_threshold` (T24), rysowane razem na dashboardzie AIOps ([„Dashboardy”](#dashboardy)), pochodzą z tego samego detektora;
  - wiersz z NaN nie jest uczony ani oceniany (wynik NaN), `zscore` nie ocenia też kroków z mniej niż 10 wcześniejszymi wartościami; rozgrzewka z mniej niż 10 wynikami to błąd;
  - `zscores(frame)` daje z każdej cechy (IsolationForest: względem rozgrzewki, z tym samym `STD_FLOOR`); trzy największe |z| są w raporcie `aiops.score` i posłużą logowi T24.

  Ocena offline: `uv run python -m aiops.train --data <plik>.parquet [--detector zscore] [--percentile <p>]` wypisuje JSON z oknem rozgrzewki (`from`, `to`), liczbą wyników (`rows`) i progiem każdej usługi; modelu nie zapisuje. `uv run python -m aiops.score --data <plik>.parquet --labels reports/runs/<id>/labels.jsonl [te same opcje]` uczy tak samo, liczy alerty `for: 1m` na krokach siatki po rozgrzewce i wypisuje raport JSON: progi, `scored_share` i `flagged_share` (odsetki ocenianych kroków z wynikiem i z flagą), oceniany zakres (`scored`), `detected` z `scenarios`, `false_alarms`, `false_alarms_per_hour`, `detections` (alert, opóźnienie i `scored_share` okna wykrycia każdej etykiety) i `alerts` (usługa, początek, okno, `top_features`). Mianownikiem odsetków i godzin są wszystkie kroki ocenianego zakresu, także bez wyniku. Definicje są w `aiops.evaluation`, z granicami jak w kodzie notebooka 01 (konwencję granic rozstrzygnie T30): wykrycie = pierwszy początek alertu usługi docelowej w [start, end + 5 min), fałszywy alarm = początek alertu poza wszystkimi oknami [start − 1 min, end + 5 min), liczą się alerty od końca rozgrzewki. Kod 1: brak pliku, ramka inna niż z `aiops.export` (inne usługi lub kolumny, czas spoza jednej siatki UTC z krokiem 30 s), za mało danych w rozgrzewce, brak kroków po rozgrzewce, błędna linia `labels.jsonl` albo etykieta, której okno wykrycia wychodzi poza oceniany zakres; kod 2: błędne opcje albo `TRAIN_WINDOW`.

Test: `aiops/tests/test_model.py`, `test_evaluation.py`, `test_train.py` i `test_score.py` (bez klastra, `make unit`) na syntetycznym ruchu w skali z klastra (fixtura `synthetic` w `aiops/tests/conftest.py`): potok i próg z issue T23, wykryty skok, najwyżej 1% normalnych punktów powyżej progu (IsolationForest uczony na 4 h danych, z-score na 30 min rozgrzewki), cecha stała w rozgrzewce, definicje wykrycia i fałszywego alarmu, oceniany zakres, pokrycie wynikami, błędy CLI.
```

6. `README.md`, podsekcja „### Dane i cechy (aiops)” (nagłówek w linii 158). Blok `bash` z przykładem eksportu T20 (linie 162–166) zostaje bez zmian, a T23 dostaje osobny blok, który z niego nie korzysta.
   - W linii 168 ostatnie zdanie („Testy pakietu (`aiops/tests`, nagrane odpowiedzi Prometheusa) uruchamia `make unit`.”) zastąp zdaniem:

```markdown
Testy pakietu (`aiops/tests`: nagrane odpowiedzi Prometheusa, model i ewaluacja na danych syntetycznych) uruchamia `make unit`.
```

   - Po linii 168, przed „## Jak pracujemy”, dodaj pustą linię i fragment:

````markdown
Model (T23) uczy się na pierwszych `TRAIN_WINDOW` danych każdej usługi (zmienna środowiska `<N>s` albo `<N>m`, domyślnie `30m`) i nie zapisuje modelu. `--detector zscore` wybiera kroczący z-score zamiast IsolationForest, a `--percentile` zmienia próg (domyślnie 99,5. percentyl wyników z rozgrzewki). Ocena przebiegu `chaos/run.py` potrzebuje eksportu od 30 min przed `start` z `reports/runs/<run-id>/run.json` do jego `end`; `aiops.score` wypisuje JSON z liczbą wykrytych scenariuszy (`detected`), fałszywymi alarmami na godzinę (`false_alarms_per_hour`), odsetkiem kroków z flagą, opóźnieniem każdego wykrycia i trzema cechami o największym |z| każdego alertu. Wyniki na klastrze: [docs/detekcja.md](docs/detekcja.md#wyniki-na-klastrze-t23).

```bash
make prometheus   # drugi terminal: Prometheus na localhost:9090
uv run python -m aiops.export --from <start z run.json − 30 min> --to <end z run.json> --out aiops/data/<run-id>.parquet
uv run python -m aiops.train --data aiops/data/<run-id>.parquet   # okno rozgrzewki i próg każdej usługi
uv run python -m aiops.score --data aiops/data/<run-id>.parquet --labels reports/runs/<run-id>/labels.jsonl   # wykrycia, fałszywe alarmy na godzinę, cechy o największym |z|
```
````

7. Sprawdzenie:
   - `make lint` → kod 0;
   - `grep -n '‹' docs/detekcja.md docs/architektura.md README.md` → pusto;
   - `grep -c '^## Wyniki na klastrze (T23)$' docs/detekcja.md` → `1`;
   - `grep -c '^## Ryzyka dla innych zadań$' docs/detekcja.md` → `1`;
   - `grep -c '^## Dashboardy$' docs/architektura.md` → `1` (łącze z „Model (T23)”).

## Critical files & anchors

- `aiops/notebooks/01-prototyp.ipynb`, komórki 6 i 8: definicje T30 (`firing`, `evaluate`) i `STD_FLOOR`, które powtarzają `aiops.evaluation` i `aiops.model`.
- `chaos/run.py:36,248-262,321-358` i `docs/architektura.md:393-399`: `KUBE_CONTEXT`, przerwa `--gap` także po S7 (`end` w `run.json`), ostrzeżenia sprzątania (`warning: … failed`), format `labels.jsonl` i `run.json`, czytane przez `load_labels` i w Tasku 4.
- `docs/architektura.md:269-292`: „Cechy ML (T20)”, „Detektor (T24)” i zdanie T22 o kontenerze; „Model (T23)” trafia między 278 a 280.
- `README.md:158-170`: „Dane i cechy (aiops)” za podsekcją „Dashboardy (Grafana)” z T22.
- `docs/detekcja.md:3-9,63-81`: miejsca zmian Tasku 4; nagłówek „Ryzyka dla innych zadań” jest celem łącza.

## Verification

Wszystko w korzeniu repozytorium po Tasku 4, z `export KUBE_CONTEXT=kind-secure-k8s-aiops` i `RUN_ID` przebiegu. Kroki 2–6 korzystają z plików tej maszyny poza git (`aiops/data/`, `reports/`). Kroki 1, 7 i 8 da się powtórzyć na czystym klonie; krok 8 wymaga klastra z ruchem.

1. **Statyczne:** `make lint` → kod 0; `make unit` → 0 failed; `mise exec -- uv run --locked pytest aiops -q` → `91 passed`.
2. **Trening na danych z klastra (lokalnie):** `TRAIN_WINDOW=30m mise exec -- uv run --locked python -m aiops.train --data aiops/data/baseline.parquet` →
   - `"train_window_seconds": 1800`, `"rows": 60` dla obu usług;
   - progi `0.5786657118207204` (frontend) i `0.5906665956877514` (orders);
   - `"from": "2026-11-23T13:16:30+00:00"`, `"to": "2026-11-23T13:46:00+00:00"`.
3. **Błędne `TRAIN_WINDOW`:** `TRAIN_WINDOW=1h mise exec -- uv run --locked python -m aiops.train --data aiops/data/baseline.parquet; echo $?` → na stderr `TRAIN_WINDOW: expected <N>s or <N>m with N >= 1, got '1h'`, kod `2`.
4. **Etykiety spoza danych:** `TRAIN_WINDOW=30m mise exec -- uv run --locked python -m aiops.score --data aiops/data/baseline.parquet --labels reports/runs/$RUN_ID/labels.jsonl; echo $?` → `label S1: detection window ends at …, after the last data point 2026-11-23T15:16:30+00:00`, kod `1`.
5. **Kryterium akceptacji:**
   - `reports/t23/run-if-p99.5.json` ma `"scenarios": 7` i `"train_window_seconds": 1800`;
   - jego `detected` i `false_alarms_per_hour` zgadzają się z tabelą przebiegu w `docs/detekcja.md`;
   - każde okno z `detections[].scored_share` < 1 w raportach `run-*` jest w zdaniu „Kroki bez wyniku w oknach wykrycia”, a `scored_share` usług w opisie danych przebiegu;
   - przy niespełnionym kryterium sekcja „Wyniki na klastrze (T23)” ma wypełnione „Przyczyny” i „Próbę poprawy”.
6. **Ograniczenie przy 30 min rozgrzewki na klastrze (przy `reports/t23/plateau.ok`):** `flagged_share` z `reports/t23/t23-plateau-if-p99.5-30m.json` (oczekiwane 2,30% / 0,38%) stoi w tabeli „Ruch bez scenariuszy” i w punkcie 2 przyczyn. Bez `plateau.ok` te miejsca mają „nie zmierzono” z przyczyną.
7. **Charakterystyka domyślnej rozgrzewki na danych syntetycznych (czysty klon):**

```bash
mise exec -- uv run --locked python - <<'EOF'
import importlib.util

import numpy as np
from aiops.evaluation import alert_state
from aiops.model import IsolationForestDetector

spec = importlib.util.spec_from_file_location("conftest", "aiops/tests/conftest.py")
conftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(conftest)
synthetic = conftest.Synthetic()
for train in (60, 480):
    rates, spikes = [], 0
    for seed in range(20):
        frame = synthetic.traffic(train + 960, seed=seed)
        detector = IsolationForestDetector().fit(frame.iloc[:train])
        rates.append(
            float((detector.score(frame.iloc[train:]) > detector.threshold).mean())
        )
        spiked = synthetic.spike(frame, first=train + 120)
        state = alert_state(detector.score(spiked) > detector.threshold)
        spikes += bool(state.iloc[train + 120 : train + 136].any())
    print(
        f"rozgrzewka {train} kroków: średnio {np.mean(rates):.2%} punktów z flagą, "
        f"> 1% przy {sum(rate > 0.01 for rate in rates)}/20 ziaren, skok wykryty {spikes}/20"
    )
EOF
# rozgrzewka 60 kroków: średnio 1.33% punktów z flagą, > 1% przy 12/20 ziaren, skok wykryty 19/20
# rozgrzewka 480 kroków: średnio 0.66% punktów z flagą, > 1% przy 3/20 ziaren, skok wykryty 20/20
```

   Te liczby trafiają do punktu 2 przyczyn w `docs/detekcja.md` i do opisu PR jako ograniczenie testów (test „≤ 1%” dotyczy tylko 4 h).
8. **Świeże dane (czysty klon z klastrem, co najmniej 40 min ruchu Locusta):**
   - zapisz skrypt z punktu 3 warunku wstępnego jako `reports/t23-export.sh` i wyeksportuj ostatnie 40 min: `bash reports/t23-export.sh "$(date -u -d '-40 min' +%FT%TZ)" "$(date -u +%FT%TZ)" aiops/data/smoke.parquet`;
   - `TRAIN_WINDOW=30m mise exec -- uv run --locked python -m aiops.train --data aiops/data/smoke.parquet` → `"rows": 60` dla obu usług;
   - `TRAIN_WINDOW=30m mise exec -- uv run --locked python -m aiops.score --data aiops/data/smoke.parquet --labels /dev/null; echo $?` → kod `0`, `scored.hours` ≈ 0,17;
   - na koniec `rm aiops/data/smoke.parquet`.
9. **Gałąź z `main`:**
   - `git merge-base --is-ancestor c146c50 HEAD; echo $?` → `0` (gałąź zawiera `main` z T22);
   - `git merge-base --is-ancestor 2a81dd3 HEAD; echo $?` → `1` (bez commitów gałęzi `t22-dashboardy-grafana`);
   - `git log --oneline origin/main..HEAD` pokazuje tylko commity T23 i plan delivery.

## Po dostarczeniu (GitHub)

- Przed pierwszą publikacją wykonaj `git fetch origin`. Jeśli `origin/main` poszedł dalej niż baza gałęzi, wykonaj `git rebase origin/main`, a potem `make lint && make unit`. Gałąź nie jest jeszcze opublikowana, więc nie potrzeba force-push.
- Publikacja: `git push -u origin t23-model-isolationforest`. Późniejsze aktualizacje względem `main` rób merge'em `origin/main` albo przyciskiem „Update branch”, bez przepisywania opublikowanej historii.
- PR „T23 · Model IsolationForest i trening na rozgrzewce” (`gh pr create --base main`), `Closes #23`. Opis:
  - tabele z „Wyników na klastrze (T23)” i stan kryterium;
  - odstępstwa: próg p99,5 zamiast p95 z T09 (decyzja użytkownika, dane z klastra), z-score jako drugi detektor, brak zapisu modelu;
  - ograniczenie: testy „≤ 1%” i „skok wykryty” dla IsolationForest dotyczą 4 h danych treningowych. Przy domyślnych 30 min przekroczenie wynosi średnio 1,33% na 20 rozgrzewkach syntetycznych (Verification 7), a w ustalonym ruchu z klastra wartość `flagged_share`;
  - granice przedziałów z kodu notebooka (prawostronnie otwarte) jako konwencja T23 do decyzji w T30;
  - wyniki kroków weryfikacji z podziałem na lokalne (dane poza git) i odtwarzalne na czystym klonie (1, 7, 8).
- Komentarz w #23 (dowód według definicji ukończenia):
  - kryterium (`detected`/7 i `false_alarms_per_hour` z `reports/t23/run-if-p99.5.json`) i łącze do „Wyników na klastrze (T23)”;
  - w blokach `<details>` treść `reports/runs/$RUN_ID/labels.jsonl`, `run.json` i trzech raportów `reports/t23/run-*.json`;
  - `sha256sum` istniejących plików wejściowych: `aiops/data/$RUN_ID.parquet`, `aiops/data/baseline.parquet` i, przy `plateau.ok`, `aiops/data/t23-plateau.parquet`; do tego SHA commita z CLI i polecenia z kroku 3 Tasku 4;
  - zdanie, że liczby z klastra to dowód z danych poza git (do powtórzenia z tymi plikami), a metodę na czystym klonie sprawdzają kroki 1, 7 i 8 weryfikacji;
  - przy niespełnionym kryterium także przyczyny i wynik z-score.
- Komentarz w #24:
  - API: `train_window()`, `train_services(frame, detector, window)`, `.score(frame)`, `.threshold`, `.zscores(frame)` (3 największe |z| do logu);
  - `aiops_anomaly_score` i `aiops_anomaly_threshold` z tego samego detektora, bo dashboard AIOps z T22 rysuje je na jednej osi od 0;
  - z-score potrzebuje cech z ostatnich 30 min, a nie 5;
  - rekomendacja z sekcji „Wniosek”.
- Komentarz w #28: liczby dla `TRAIN_WINDOW=10m` (IsolationForest p99,5 i z-score w ustalonym ruchu albo „nie zmierzono”).
- Komentarz w #30:
  - `aiops.evaluation` (`Label`, `load_labels`, `alert_state`, `alert_starts`, `matching_label`, `evaluate`) liczy definicje z kodu notebooka 01 i nadaje się do `aiops.evaluate` z alertami z `ALERTS`;
  - prośba o decyzję w sprawie granic: kod notebooka i T23 liczą przedziały prawostronnie otwarte ([start, end + 5 min), [start − 1 min, end + 5 min)), a issue zapisuje domknięte; różni je tylko alert dokładnie w end + 5 min. Zmiana konwencji to porównania w `matching_label` i `evaluate` oraz przypadek „koniec + 5 min” w `test_evaluation.py`.

## Assumptions & contingencies

- **Bez zapisu modelu (do zmiany przez użytkownika):** `aiops.train` niczego nie zapisuje, a `aiops.score` uczy sam. Zapis wymagałby `--out` w `aiops.train`, `--model` w `aiops.score` i deserializacji (joblib), której T23 unika.
- **Testy IsolationForest na 4 h danych (do zmiany przez użytkownika):**
  - Na 30 min rozgrzewki własności z issue zależą od ziarna (fakty wyżej).
  - Alternatywa, test na 60 krokach z ziarnem, przy którym przechodzi, wprowadzałaby w błąd.
  - Domyślną rozgrzewkę charakteryzują Verification 7 i `flagged_share`, opisane w dokumentacji i PR.
- **Warunki przebiegu (do zmiany przez użytkownika):** ustalony ruch (orders ≥ 6 h bez restartu), S1–S7 w domyślnej kolejności, `--gap 10m`. Przebieg tuż po `make up` mierzyłby dodatkowo dryf pamięci, który osobno pokazuje `baseline.parquet`.
- **Dane wejściowe poza git (konwencja T20, `.gitignore`; do zmiany przez użytkownika):**
  - Pliki Parquet i `reports/` nie trafiają do repozytorium. Dowodem są komentarz w #23 (etykiety, `run.json`, raporty JSON, SHA-256 plików, commit, polecenia) i pliki u autora.
  - Recenzent na czystym klonie sprawdza metodę krokami 1, 7 i 8 weryfikacji, a dokładne liczby z klastra traktuje jako dowód.
  - Udostępnienie plików (np. jako artefakt wydania) wymaga decyzji użytkownika.
- **Nieudany przebieg:** dotyczy `exit=1`/`exit=130`, braku `exit=` po 150 min i `labels.jsonl` krótszego niż 7 linii.
  - Przeczytaj `reports/$RUN_ID.log` (`… failed (exit N): …`) i sprawdź `$K -n loadgen get pods` oraz `$K -n shop get pods`.
  - Przy żywym procesie zatrzymaj go jak w punkcie 4 warunku wstępnego (tożsamość, SIGINT, `exit=130`, sprzątanie bez ostrzeżeń).
  - Po kontroli z punktu 2 warunku wstępnego uruchom punkt 4 z nowym `RUN_ID` (`t23-s1-s7-2`, …), a po `exit=0` punkt 6. Task 4 i dokumentacja używają identyfikatora przebiegu z `exit=0`.
- **Kontrola przebiegu inna niż `OK` (krok 2 Tasku 4)** (NaN albo wartość ≠ 0 w rozgrzewce, mniej niż 95% pełnych wierszy, luka > 60 s, siatka niezgodna): powtórz przebieg jak wyżej.
- **Okno ustalonego ruchu 2026-12-05 02:01–09:01 niedostępne albo nie przechodzi kontroli** (`reports/t23/plateau.reason`, np. przy eksporcie po 2026-12-08 02:00 UTC):
  - Z `reports/t23-precheck.txt` weź start kontenera orders. Okno to [max(`FROM` − 7 h, start orders + 6 h), `FROM`), gdzie `FROM` = `start` z `run.json` − 30 min (punkt 6 warunku wstępnego).
  - Okno musi mieć co najmniej 3 h; po 2026-12-08 punkt 2 warunku wstępnego wymaga 9 h 30 min uptime.
  - Wyeksportuj je skryptem `reports/t23-export.sh` do `aiops/data/t23-plateau.parquet`, a potem powtórz kroki 2 i 3 Tasku 4.
  - W dokumentacji podaj faktyczne okno, zakres pamięci orders z wyniku kontroli i godziny z raportu.
  - Jeśli żadne okno nie przechodzi kontroli, obowiązuje reguła „bez `plateau.ok`” z kroku 3. Kryterium T23 opiera się na przebiegu, więc go to nie blokuje.
- **Pomiar różny od oczekiwanego:** do dokumentacji trafia pomiar. T23 nie stroi `STD_FLOOR`, progu ani historii pod przebieg oceny, bo byłoby to dopasowanie do danych testowych.

## Odpowiedź na przegląd planu (runda 3)

Ustalenia z rundy 3 (sekcja „Open review findings” niżej) uwzględnia ta wersja planu:

| Ustalenie | Zmiana w planie |
|---|---|
| [blocker] port-forward w kroku 2 Tasku 4 | Skrypt `reports/t23-export.sh` (warunek wstępny, punkt 3): port wybiera kubectl na `127.0.0.1`, skrypt bierze go z logu swojego wywołania; sprawdzony na klastrze. |
| [blocker] launcher przy zajętym `RUN_ID` | Punkt 4: zajęty katalog, log albo plik PID i nieudany `uv sync` blokują start; `start: no` to nieudany start do wyjaśnienia przed kolejną próbą. |
| `exit=130` a sprzątanie | Punkt 4: sprzątanie czyste tylko bez `warning: … failed` dla fault-runner i intruder; przy ostrzeżeniu powtórzenie polecenia, a przed kolejną próbą kontrola z punktu 2. |
| baza gałęzi | Punkt 1: `git fetch origin main:main` (tylko do przodu), `main` = `origin/main`, gałąź z `main`; istniejąca gałąź zatrzymuje krok, a kontrola wykluczenia wymaga kodu 1. |
| kolejność eksportu | Ustalony ruch eksportowany w punkcie 3, przed przebiegiem; przebieg zaraz po `exit=0` (punkt 6). Task 4 tylko sprawdza dane i liczy raporty. |
| `load_features` | Dokładnie `frontend` i `orders`, `DatetimeIndex` UTC; testy `test_extra_service_is_rejected` i `test_non_datetime_timestamps_are_rejected`. |
| pokrycie danych | `scored_share` usług i okien wykrycia w raporcie, jawne mianowniki; kontrola przebiegu wymaga co najmniej 95% pełnych wierszy; okna z lukami opisuje dokumentacja (`‹POKRYCIE›`). |
| ucięty koniec eksportu | `aiops.score` wymaga danych do końca okna wykrycia (end + 5 min); przypadek `detection window ends at …` w `test_label_outside_scored_range_is_rejected`. |
| granice T30 | Konwencja notebooka jako konwencja T23: linia 18 `docs/detekcja.md` dostaje zdanie zamiast nowych definicji, decyzja należy do T30 (#30). |
| reguły S5/S7 i 3,95 | Bez twierdzenia o wykryciu S5 i S7 przez reguły; 3,95 opisane jako pomiar z planowania. |

## Open review findings

Plan Review (openai-codex/gpt-6.2-sol, round 3 of 3) still found blockers in its last round. These findings remain open: decide on them when you approve the plan. The plan-review plugin wrote this section; any later review of the plan replaces it.

- [blocker] Task 4, step 2 — Prometheus port-forward: The readiness probe can succeed against an existing listener on 127.0.0.1:19090 while the new kubectl process is still alive but has not bound the port. The export can then silently read the wrong Prometheus instead of taking the documented occupied-port fallback. Fix: Bind explicitly to IPv4 loopback, let kubectl allocate the local port, and take that port from this invocation's forwarding log before probing or exporting.
- [blocker] Warunek wstępny, step 3 — background launcher: The RUN_ID collision check only prints a warning. The launcher still truncates the previous log and replaces its PID file before chaos/run.py rejects the existing run directory. That destroys the previous run's exit evidence and can lose the PID needed to stop a live run. Fix: Require a fresh run directory, log and PID file before launching. Stop on a collision or failed uv sync, and treat a startup timeout as a failed launch that must be resolved before retrying.
- [concern] Warunek wstępny, step 3; Assumptions & contingencies — failed runs: The plan treats exit=130 as proof that cleanup succeeded. chaos/run.py:_cleanup only emits a warning when a cleanup command fails, so the orchestrator can exit 130 with residual effects that invalidate the next recording. Fix: Require a clean cleanup log and restored baseline health before retrying. If cleanup warns or times out, stop and resolve the residual state rather than treating the exit code as clearance.
- [concern] Warunek wstępny, step 1 — branch base: git pull --ff-only succeeds when local main is already ahead of origin/main. The two ancestry checks can therefore print OK even though the T23 branch inherits unrelated local commits. The negated ancestry check also treats a Git error as proof of non-ancestry. Fix: Fetch origin and branch directly from the verified origin/main tip. Require exit status 1 specifically for the exclusion check, and only remove a branch known to have been created by this invocation.
- [concern] Task 4, steps 1–2 — export order: The plan waits for Tasks 1–3 before capturing either dataset, although aiops.export already exists and Prometheus retains data for only three days. A delivery delay can expire the historical plateau or the leading warmup of the completed run before it is saved. Fix: Capture the historical plateau during preflight and export the labelled run as soon as it finishes. Preserve both snapshots; defer only the validation that needs load_features and the scoring that needs the new CLI.
- [concern] Task 2 — load_features; Task 3 — score.main: load_features checks for missing expected services but accepts extra services. score.main then builds its grid from every service, including unvalidated extra rows, which can move the warmup cutoff or inflate the evaluation duration. A timestamp index with the right name but a non-datetime dtype also reaches first.tz and raises AttributeError. Fix: Require exactly SERVICES and a UTC DatetimeIndex before validating the shared grid. Derive scoring bounds from that validated grid and test extra-service and non-datetime Parquet inputs.
- [concern] Task 4, steps 2–3 — data quality and acceptance metrics: The run check caps only the longest consecutive NaN gap. Repeated one- or two-step gaps can pass while repeatedly resetting the three-step firing condition. score.main also includes those unscorable steps in both flagged_share and the exposure hours used for false alarms per hour. Fix: Report score coverage per service, including inside the labelled windows, and set a minimum coverage gate for acceptance. State explicitly which denominator each metric uses.
- [concern] Task 3 — score._outside: A file ending at label.end passes validation even though the advertised detection window extends another five minutes. The CLI can report a missed scenario without having observed its full detection window. Fix: Require the export to cover every in-window grid step through the right-open grace boundary, or report the window as incomplete and exclude it from acceptance. Test the truncated-tail case.
- [concern] Approach — Ewaluacja; Po dostarczeniu — issue #30: The notebook uses right-open windows, but issue #30 explicitly specifies closed windows. The plan changes the shared documentation and declares the new API T30-compatible before that contract is resolved. The two definitions disagree on both detection and false-alarm classification at end + 5 min. Fix: Resolve the boundary with the T30 owner before declaring a shared contract. Until then, document the notebook convention as T23-specific and retain the boundary test.
- [concern] Task 4, step 4 — docs/detekcja.md results: The proposed text states that S5 and S7 were detected by rule alerts, but Task 4 scores only ML features and never reads firing alerts. It also hardcodes the 3.95 FA/h counterfactual for a 10-minute z-score history, which the planned CLI cannot reproduce and which does not apply to a replacement plateau. Fix: Distinguish observed results from prototype expectations. Attribute rule detections only to measured alert evidence, and either reproduce the history comparison on the documented dataset or label it as a historical draft result.
