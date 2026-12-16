# Detekcja anomalii

Decyzja z prototypu na danych syntetycznych (T09, [`aiops/notebooks/01-prototyp.ipynb`](../aiops/notebooks/01-prototyp.ipynb)), zmieniona danymi z klastra w T23 (próg, sekcja [„Wyniki na klastrze (T23)”](#wyniki-na-klastrze-t23)). Alerty z klastra ocenia T30 (sekcja [„Ewaluacja na klastrze (T30)”](#ewaluacja-na-klastrze-t30)).

## Decyzja

- **Metoda: IsolationForest**, zgodnie z kartą projektu: `aiops.model.IsolationForestDetector` (T23), `StandardScaler` + `IsolationForest(n_estimators=200, random_state=42)`, osobny model dla każdej usługi, uczony na rozgrzewce `TRAIN_WINDOW` (domyślnie 30 min). Wynik = −`score_samples` (większy = bardziej anomalny).
- **Reguła progu: 99,5. percentyl wyników z okna rozgrzewki** (T23, `aiops.model.THRESHOLD_PERCENTILE`). Prototyp wybrał p95, ale na ruchu z klastra bez scenariuszy p95 daje 1,54 fałszywego alarmu na godzinę w ustalonym ruchu i 11,93 przy rosnącej pamięci orders, a p99,5 odpowiednio 0,15 i 3,31 (sekcja „Próg: p95 w prototypie, p99,5 na klastrze”). Pojedyncze przekroczenia odfiltrowuje `for: 1m` alertu `AnomalyDetected`.
- **Wynik T23:** na przebiegu `t23-s1-s7` IsolationForest z progiem p99,5 wykrywa 2 z 7 scenariuszy przy 0,00 fałszywego alarmu na godzinę, więc kryterium T23 (co najmniej 5 z 7 przy najwyżej 2 fałszywych alarmach na godzinę) nie jest spełnione. Próba poprawy, kroczący z-score (`--detector zscore`), wykrywa 7 z 7 przy 0,00 fałszywego alarmu na godzinę. Ta ocena liczy tylko detektory ML; reguły `PodRestarts` i `PolicyDeniedConnections`, przeznaczone dla S5 i S7, oraz detektory hybrydowe (T25) ocenia T30 na alertach z klastra (sekcja „Ewaluacja na klastrze (T30)”).
- **Detektor w klastrze (T24): kroczący z-score.** Deployment ustawia `DETECTOR=zscore`, ponieważ w ocenie T23 wykrył S1 (IsolationForest p99,5 nie wykrył S1), a kryterium T24 wymaga e-maila `AnomalyDetected` dla `orders` w ciągu 3 min od startu S1. `DETECTOR=isolation-forest` pozostaje do demonstracji metody z karty projektu (model uczy się raz po rozgrzewce); T30 porównał go offline z kroczącym z-score na przebiegach z klastra (sekcja „Ewaluacja na klastrze (T30)”).

## Jak to sprawdziliśmy

- 20 przebiegów, w każdym 30 min rozgrzewki i S1–S7 w losowej kolejności, z przerwą 10 min przed każdym scenariuszem i po ostatnim (`--gap` z T21). Razem ok. 33 h ruchu po rozgrzewce.
- 9 cech z tabeli reguł nagrywających dla `frontend` i `orders`, krok 30 s:
  - ruch jak w T18: 10 ± 8 użytkowników, sinusoida o okresie 30 min;
  - poziomy bazowe z pomiarów T05/T08;
  - skutki scenariuszy na podstawie smoke testów T08.
- Definicje T30 (#30): wykrycie = początek alertu usługi docelowej w [start, end + 5 min]; fałszywy alarm = początek alertu poza wszystkimi oknami [start − 1 min, end + 5 min]; alert = flaga utrzymana przez `for` reguły; recall = wykryte scenariusze / wszystkie, precision = alerty w oknach / wszystkie alerty. Oba przedziały są domknięte (`aiops.evaluation` od T30; wyniki T23 niżej przeliczono tak samo). Kod notebooka (T09) liczy je jako prawostronnie otwarte: tam alert dokładnie w end + 5 min nie jest wykryciem i jest fałszywym alarmem, jeśli nie mieści się w oknie innego scenariusza. Liczby z sekcji „Wyniki prototypu (T09)” pochodzą z notebooka bez zmian.
- Dwa warianty ruchu bazowego:
  - **bazowy**;
  - **trudniejszy**: dwa razy większy szum i jednorazowe piki w 2% kroków (+0,1 CPU, +150 ms p95, 3% błędów).
- Notebook jest deterministyczny: `uv run jupyter nbconvert --to notebook --execute aiops/notebooks/01-prototyp.ipynb`.

## Wyniki prototypu (T09)

| Detektor | Próg | Wykryte z 7 (bazowy) | Fałszywe alarmy / h (bazowy) | Wykryte z 7 (trudniejszy) | Fałszywe alarmy / h (trudniejszy) | F1 (bazowy) |
|---|---|---|---|---|---|---|
| IsolationForest | p99,5 (model T23) | 1,60 | 0,03 | 0,40 | 0,00 | 0,37 |
| IsolationForest | p95 (wybrany w T09) | 3,60 | 0,33 | 2,35 | 0,09 | 0,66 |
| IsolationForest | p90 | 4,55 | 1,06 | 4,40 | 0,76 | 0,74 |
| kroczący z-score | p95 | 7,00 | 0,00 | 6,90 | 0,00 | 1,00 |
| stałe progi (alerty regułowe) | — | 5,00 | 0,00 | 5,00 | 0,00 | 0,83 |

Mediana opóźnienia wykrycia dla detektorów ML to 1 min (`for: 1m`), a dla reguł 2 min.

Wykrycia według scenariusza, ruch bazowy (odsetek z 20 przebiegów):

| Scenariusz | IsolationForest p99,5 | IsolationForest p95 | z-score p95 | Stałe progi |
|---|---|---|---|---|
| S1 cpu | 0,20 | 0,65 | 1,00 | 0,00 |
| S2 memory | 0,05 | 0,15 | 1,00 | 1,00 |
| S3 errors | 0,30 | 0,90 | 1,00 | 1,00 |
| S4 latency | 0,10 | 0,25 | 1,00 | 1,00 |
| S5 crash | 0,10 | 0,60 | 1,00 | 1,00 |
| S6 spike | 0,85 | 1,00 | 1,00 | 0,00 |
| S7 scan | 0,00 | 0,05 | 1,00 | 1,00 |

Fałszywe alarmy na godzinę na 4 h czystego ruchu bez dryfu i z pamięcią `orders` rosnącą o 0,02 limitu na godzinę:

| Detektor | Bez dryfu | Z dryfem |
|---|---|---|
| IsolationForest p95 | 0,82 | 2,22 |
| IsolationForest p99,5 | 0,07 | 0,43 |
| z-score p95 | 0,01 | 0,01 |

## Dlaczego IsolationForest wypada słabo

IsolationForest dzieli przestrzeń tylko w zakresie wartości z treningu. Z tego wynikają dwa ograniczenia (komórka „Dlaczego IsolationForest gubi część scenariuszy” w notebooku):

1. **Cecha stała w rozgrzewce jest niewidoczna.** `restarts_increase5m` i `policy_drops_rate1m` są w ruchu normalnym równe 0, więc model nie robi na nich podziałów. Punkt z `policy_drops=6` i `restarts=3` ma ten sam wynik co punkt normalny (0,526 i 0,526). Stąd prawie zerowe wykrycia S7 i słabe S5.
2. **Nasycenie poza zakresem.** Wartość daleko poza zakresem treningu ma ten sam wynik co wartość tuż nad maksimum: pamięć 0,90 i pamięć 0,18 dostają 0,571. Próg p99,5 z ok. 60 punktów rozgrzewki to praktycznie wynik najbardziej skrajnego punktu (0,559). Anomalia w 1 z 9 cech (S1, S2, S4) ledwo go przekracza i często nie utrzymuje się przez `for: 1m`.

## Próg: p95 w prototypie, p99,5 na klastrze

Prototyp (T09) wybrał p95:

- p99,5 z rozgrzewki to praktycznie maksimum, a przez nasycenie wynik anomalii jest tylko trochę wyższy. Na p95 IsolationForest wykrywa ponad dwa razy więcej scenariuszy (3,60 zamiast 1,60 z 7) przy 0,33 fałszywego alarmu na godzinę.
- p90 wykrywa jeszcze więcej (4,55 z 7), ale już przy 1,06 fałszywego alarmu na godzinę bez dryfu. Przy powolnym dryfie fałszywe alarmy rosną: na p95 z 0,82 do 2,22 na godzinę (p90 z dryfem nie mierzyliśmy).

T23 wraca do p99,5 (`aiops.model.THRESHOLD_PERCENTILE`, decyzja z 2026-12-05) na podstawie pomiarów z klastra (sekcja „Wyniki na klastrze (T23)”):

- Na ruchu bez scenariuszy p95 daje 11,93 fałszywego alarmu na godzinę przy rosnącej pamięci orders i 1,54 w ustalonym ruchu, a p99,5 odpowiednio 3,31 i 0,15. Na przebiegu `t23-s1-s7` p95 wykrywa 2 z 7 przy 1,18 fałszywego alarmu na godzinę, a p99,5 wykrywa 2 z 7 przy 0,00.
- Kryterium testu z issue T23 („najwyżej 1% punktów normalnych powyżej progu”) dotyczy nowych punktów, nie rozgrzewki. W ustalonym ruchu po 30 min rozgrzewki próg przekracza przy p95 7,43% punktów frontend i 12,68% punktów orders, a przy p99,5 odpowiednio 2,30% i 0,38%. p99,5 zmniejsza te odsetki, ale nie gwarantuje, że będą najwyżej 1%. Testy jednostkowe sprawdzają „≤ 1%” dla IsolationForest uczonego na 4 h danych syntetycznych (sekcja „Wyniki na klastrze (T23)”, punkt 2 przyczyn).
- IsolationForest uczony raz nie nadąża za dryfem. T24 go nie doucza; domyślnie w klastrze działa kroczący z-score, którego 30-minutowa historia przesuwa się co krok.

## Alternatywa: kroczący z-score

Dla każdej cechy z = (x − średnia) / odchylenie z poprzednich 30 min, a wynik = max |z| po cechach. Odchylenie ma dolną granicę na cechę (`STD_FLOOR` w notebooku), bo `restarts` i `policy_drops` są stale zerowe.

- Wynik: 7 z 7 scenariuszy, praktycznie bez fałszywych alarmów, także na trudniejszym ruchu i przy dryfie (próg p95).
- W prototypie nie wybraliśmy go, bo karta projektu przewiduje IsolationForest.
- W T23 to próba poprawy: `aiops.model.RollingZScoreDetector` (`--detector zscore`) z historią 30 min niezależnie od `TRAIN_WINDOW`, `STD_FLOOR` z notebooka i progiem p99,5 wyników z rozgrzewki. Wyniki: sekcja „Wyniki na klastrze (T23)”.
- `zscores(frame)` obu detektorów służy do wyboru 3 najważniejszych cech zarówno w raporcie `aiops.score`, jak i w logu detektora (T24).

## Wyniki na klastrze (T23)

Model i próbę poprawy z `aiops.model` oceniono przez `aiops.score` według definicji z sekcji „Jak to sprawdziliśmy” (okna domknięte; T23 liczył je jako prawostronnie otwarte, a liczby w tej sekcji przeliczono w T30). O ile nie podano inaczej: `TRAIN_WINDOW` = 30 min, flaga = wynik > próg, alert `for: 1m` = flaga w 3 kolejnych krokach. Fałszywe alarmy liczymy łącznie dla obu usług.

- **IsolationForest** (`--detector isolation-forest`): potok z sekcji „Decyzja”, próg p99,5 (model T23) albo p95 (T09, `--percentile 95`).
- **Kroczący z-score** (`--detector zscore`, próba poprawy): definicja z sekcji „Alternatywa: kroczący z-score”, historia 30 min niezależnie od `TRAIN_WINDOW`, `STD_FLOOR` z notebooka, próg p99,5 wyników z rozgrzewki.

Dane (eksport `aiops.export`, katalog `aiops/data/` poza git):

- **dryf pamięci:** `baseline.parquet` (T20), 2026-11-23 13:16–15:16 UTC, ocena 1,51 h po rozgrzewce. Pamięć orders rośnie w tym czasie z 15,20% do 18,10% limitu, bo orders trzyma w pamięci do `MAX_ORDERS` = 10 000 zamówień i magazyn jeszcze się zapełnia;
- **ustalony ruch:** `t23-plateau.parquet`, 2026-12-05 02:01–09:01 UTC, ocena 6,51 h, pamięć orders 17,35–18,00% limitu, bez restartów, odrzuceń i błędów;
- **przebieg `t23-s1-s7`:** `chaos/run.py --run-id t23-s1-s7` (S1–S7 po kolei, `--gap 10m`), 2026-12-05 11:33–13:14 UTC; orders bez restartu co najmniej 6 h przed rozgrzewką; eksport od 30 min przed startem przebiegu, ocena 1,69 h, kroki z wynikiem frontend / orders: 100,00% / 99,01% we wszystkich trzech raportach.

Kontrola przebiegu wymagała pełnych i czystych 60 kroków rozgrzewki (bez błędów, restartów i odrzuceń), co najmniej 95% pełnych wierszy w całym eksporcie każdej usługi oraz luk nie dłuższych niż 60 s. Przebieg przeszedł kontrolę: 100,00% / 99,24% pełnych wierszy i najdłuższe luki 0 s / 30 s (frontend / orders). Po rozgrzewce mianownikiem `scored_share` i `flagged_share` są wszystkie kroki ocenianej siatki, także bez wyniku. Te same kroki × 30 s dają godziny oceny użyte w `false_alarms_per_hour`. Dla `scored_share` okna wykrycia mianownikiem są wszystkie kroki tego okna w usłudze docelowej.

Ruch bez scenariuszy: fałszywe alarmy na godzinę (w nawiasie liczba alertów) i odsetek kroków z flagą (wynik > próg) frontend / orders:

| Detektor | Próg | Dryf pamięci: FA/h | Dryf pamięci: punkty z flagą | Ustalony ruch: FA/h | Ustalony ruch: punkty z flagą | Ustalony ruch, `TRAIN_WINDOW=10m`: FA/h |
|---|---|---|---|---|---|---|
| IsolationForest | p99,5 | 3,31 (5) | 18,23% / 19,89% | 0,15 (1) | 2,30% / 0,38% | 2,05 (14) |
| IsolationForest | p95 | 11,93 (18) | 34,25% / 43,09% | 1,54 (10) | 7,43% / 12,68% | 8,77 (60) |
| kroczący z-score | p99,5 | 0,00 (0) | 0,00% / 0,00% | 0,00 (0) | 0,00% / 0,13% | 0,00 (0) |

Przebieg `t23-s1-s7` (kryterium T23: co najmniej 5 z 7 przy najwyżej 2 fałszywych alarmach na godzinę):

| Detektor | Próg | Wykryte z 7 | Fałszywe alarmy | Fałszywe alarmy / h | Kryterium |
|---|---|---|---|---|---|
| IsolationForest | p99,5 | 2 | 0 | 0,00 | nie |
| IsolationForest | p95 | 2 | 2 | 1,18 | nie |
| kroczący z-score | p99,5 | 7 | 0 | 0,00 | tak |

Przy domkniętych oknach alert frontend z 11:52:15 UTC (dokładnie koniec S1 + 5 min) należy do okna S1, więc IsolationForest p95 ma 2 zamiast 3 fałszywych alarmów (1,18 zamiast 1,77 na godzinę). Poza tym zmienia się tylko pokrycie okien, które mają jeden krok więcej.

Opóźnienie wykrycia w minutach od początku okna („—” = brak wykrycia):

| Scenariusz | IsolationForest p99,5 | IsolationForest p95 | z-score p99,5 |
|---|---|---|---|
| S1 cpu | — | — | 1,5 |
| S2 memory | 1,5 | 1,5 | 1,5 |
| S3 errors | — | — | 1,5 |
| S4 latency | — | — | 1,5 |
| S5 crash | — | — | 4,0 |
| S6 spike | 2,0 | 2,0 | 2,0 |
| S7 scan | — | — | 2,0 |

Kroki bez wyniku w oknach wykrycia (`scored_share` okna < 100%): S5 (IsolationForest p99,5 88,24%, IsolationForest p95 88,24%, z-score p99,5 88,24%). Brak wyniku przerywa ciąg flag, więc niepełne pokrycie ogranicza interpretację niewykrycia S5.

### Przyczyny

1. **Cechy stałe w rozgrzewce.** Na klastrze `http_errors_ratio_rate1m`, `restarts_increase5m` i `policy_drops_rate1m` mają w ruchu bazowym odchylenie 0 w obu usługach (`aiops/notebooks/02-eda.ipynb`, „Wnioski”), więc IsolationForest nie ma po nich podziałów (sekcja „Dlaczego IsolationForest wypada słabo”, punkt 1). S3 (błędy), S7 (odrzucenia) i restarty w S5 może zobaczyć tylko przez inne cechy. Na przebiegu IsolationForest p99,5 nie wykrywa S3, S5 ani S7. Alert frontend z okna S3 o 12:14 UTC nie jest wykryciem, bo celem było orders. Najwyższe |z| mają w nim `http_requests_rate1m`, `network_tx_bytes_rate1m`, `network_rx_bytes_rate1m`.
2. **Nasycenie i próg z 60 wyników.** p99,5 z 60 wyników 30-min rozgrzewki to praktycznie najwyższy wynik rozgrzewki (progi na przebiegu: frontend 0,611, orders 0,599). IsolationForest nie rozróżnia, jak daleko cecha wykroczyła poza zakres treningu, więc jeden odstający punkt rozgrzewki może podnieść próg ponad wynik anomalii. Testy jednostkowe sprawdzają zatem wykrycie skoku i „≤ 1%” dla IsolationForest uczonego na 4 h danych syntetycznych. W pomiarze syntetycznym na 20 ziarnach przy 60 krokach średnio 1,33% normalnych punktów przekracza p99,5, w 12 z 20 prób odsetek przekracza 1%, a skok jest wykryty w 19 z 20 prób. Przy 4 h to odpowiednio 0,66%, 3 z 20 i 20 z 20. W ustalonym ruchu z klastra po 30 min rozgrzewki próg przekracza 2,30% / 0,38% punktów (frontend / orders). Niewykryte przez IsolationForest p99,5 spośród S1, S2, S4 i S6: S1 i S4.
3. **Dryf.** Model uczony raz nie nadąża za wolną zmianą. Przy rosnącej pamięci orders IsolationForest p99,5 daje 3,31 fałszywego alarmu na godzinę i flaguje 18,23% / 19,89% punktów, a w ustalonym ruchu daje 0,15 fałszywego alarmu na godzinę. Po `make up` pamięć orders rośnie kilka godzin, aż magazyn zamówień się zapełni, a restart w S5 zaczyna to od nowa. Fałszywe alarmy IsolationForest p99,5 na przebiegu: brak, w tym 0 alertów po S5 z `memory_working_set_ratio_of_limit` wśród `top_features`.
4. **Krótka rozgrzewka.** `TRAIN_WINDOW=10m` (e2e w CI, T28) nie obejmuje okresu ruchu Locusta (30 min): IsolationForest p99,5 ma w ustalonym ruchu 2,05 fałszywego alarmu na godzinę. Kroczący z-score ma historię 30 min niezależnie od rozgrzewki i zostaje przy 0,00. Historię 30 min wybrano na podstawie pomiaru z planowania T23 (szkic kodu, ustalony ruch 2026-12-05 02:01–09:01 UTC): przy historii skróconej do 10 min z-score dawał 3,95 fałszywego alarmu na godzinę. `aiops.score` nie ma opcji zmiany historii, więc bieżący pomiar nie powtarza tego porównania.

### Próba poprawy: kroczący z-score

Kroczący z-score wykrywa 7 z 7 scenariuszy przy 0,00 fałszywego alarmu na godzinę, więc spełnia kryterium T23 na tym przebiegu. Widzi zmiany w cechach stałych w rozgrzewce, bo odchylenie ma dolną granicę `STD_FLOOR`, a jego 30-minutowa historia przesuwa się razem z dryfem. Niewykryte: brak. Fałszywe alarmy: brak.

### Wniosek

IsolationForest z progiem p99,5 nie spełnia kryterium T23 na przebiegu `t23-s1-s7`; kroczący z-score je spełnia. T24 wybrał kroczący z-score (sekcja „Decyzja”); `aiops.model` nadal dostarcza oba detektory (`make_detector`).

## Wynik w klastrze (T24)

Po wdrożeniu w lokalnym kind obie serie `aiops_model_ready` (`frontend` i `orders`) miały wartość 0 w rozgrzewce i 1 po jej zakończeniu. Pomiar S1 zaczął się z gotowymi modelami, flagą `orders` równą 0 i bez aktywności `AnomalyDetected` dla `orders` w poprzednich 30 min.

Rozbicie opóźnień (`breakdown_seconds`), w sekundach od startu S1:

| Przebieg | Pierwsza analiza | Pierwsza próbka flagi 1 | `pending` | Pierwsza próbka `firing` | E-mail |
|---|---:|---:|---:|---:|---:|
| `t24-s1-20261206T030111Z` | 62,507 | 79 | 104 | 169 | 194,153 (powyżej 180 s) |
| `t24-s1-20261206T034133Z` | 40,516 | 57 | 82 | 147 | **172,141** |

- W obu próbach krok detektora wypadł 1,3 s po poprzednim scrape'ie, a od scrape'u z flagą `1` do ewaluacji alertu minęło 28 s. Od pierwszej podwyższonej próbki reguły CPU `orders` do e-maila w obu wypadkach minęło 155,5 s. Zmieniła się faza startu S1 względem ewaluacji reguły CPU: podwyższona próbka pojawiła się po 38,7 s w pierwszej próbie (kod dowodu 1, ponad limit), a po 16,7 s w drugiej.
- W drugiej próbie (kod dowodu 0) e-mail `[FIRING:1] AnomalyDetected orders (ml monitoring/kube-prometheus-stack-prometheus warning)` spełnił kryterium 180 s. Pierwsza analiza `orders` (`03:43:13.516 UTC`) miała `score=13.851149786232966` i `threshold=2.085904017314003`. Największe |z| miały `cpu_usage_ratio_of_limit`, `http_latency_p95_seconds_1m` i `http_requests_rate1m`. Pełna linia jest w [kontrakcie metryk i logów](architektura.md#kontrakt-metryk-i-logów), a raporty pomiarów w `reports/<run-id>-dowod.json` (poza git).
- W obu próbach detektor oznaczył też anomalię `frontend`: największe |z| miała cecha `http_latency_p95_seconds_1m` (z odpowiednio 6,71 i 6,40 przy progu 2,4497). `AnomalyDetected` przeszedł w `firing` dla obu usług w tej samej ewaluacji, a Mailpit odebrał e-maile dla `frontend` odpowiednio 1 ms i 3 ms po wiadomościach dla `orders`. Według [definicji oceny użytej w T23](#jak-to-sprawdziliśmy) alert `frontend` nie jest fałszywym alarmem (zaczął się w oknie S1), ale nie liczy się jako wykrycie usługi docelowej `orders`. W każdej z tych dwóch prób przyszły dwa e-maile `AnomalyDetected`; w T27 i T30 należy rozróżniać je po etykiecie `service`.
- W analizie drugiej próby `events` to `[]`. Osobne zapytanie do Lokiego nie znalazło żadnego zdarzenia Warning dla `orders` w ciągu 10 min przed tą linią, więc wzbogacenie logu o niepuste zdarzenie **nie zostało zweryfikowane na klastrze w tym przebiegu**. Samo zapytanie na klastrze sprawdza `test_events_query_is_accepted_by_loki`, a dołączenie zdarzeń do analizy pokrywają testy jednostkowe z `FakeLoki`.
- Cechy w logu analizy opisują krok przejścia flagi 0 → 1. W przebiegu QA (S1 uruchomiony przez `/qa:run`) jedyna analiza `orders` powstała 29,3 s po żądaniu uruchomienia awarii, przy `score` ok. 3,1 tuż nad progiem 2,09, a reguła CPU przekroczyła 0,2 dopiero po 35,3 s. Trzy cechy w logu to `http_latency_p95_seconds_1m`, `network_rx_bytes_rate1m` i `http_requests_rate1m`, bez `cpu_usage_ratio_of_limit`. Alert zadziałał, a e-mail przyszedł po 160,8 s. Detektor loguje jedną analizę na przejście flagi i nie dopisuje kolejnej, gdy w trwającej anomalii dominują inne cechy; to świadoma decyzja (QA-001), więc przy S1 CPU nie musi być w logu. Przebieg wyniku w całym incydencie pokazują `aiops_anomaly_score` i dashboard AIOps.

Między końcem jednego S1 a początkiem kolejnego należy odczekać co najmniej 30 min, aby poprzednia anomalia wypadła z historii z-score, i sprawdzić, czy dla `orders` nie ma aktywnego alertu.

## Hybrydowość detekcji

Reguły progowe (T19) i detektor ML (T24) działają równolegle na tych samych cechach. Każdy z nich osobno daje ostrzeżenie (`severity=warning`). Gdy dla tej samej usługi oba widzą problem naraz, Prometheus wysyła alert krytyczny `IncidentConfirmed` (`detector=hybrid`, `severity=critical`, PrometheusRule `hybrid-incident`, T25):

- **strona ML:** flaga `aiops_anomaly == 1` z oceny sprzed mniej niż 60 s, ta sama klauzula świeżości co w `AnomalyDetected`, ale bez `for: 1m`;
- **strona reguł:** co najmniej jeden alert `detector="rules"` w stanie `firing` (seria `ALERTS`) z tym samym `service`. Alert pending się nie liczy, bo `for` reguły jest jej filtrem szumu. Alerty stanu detektora (`component=anomaly-detector`) nie mają etykiety `detector`, więc nie potwierdzają incydentu;
- **bez `for`:** obie strony mają już własne opóźnienie (`for` alertu regułowego, krok detektora), a nakładanie się flagi ML i alertu regułowego bywa krótkie (patrz S3 niżej). Alert trwa, dopóki obie strony są aktywne;
- **e-mail:** trasa Alertmanagera dla `severity="critical"` z `group_wait: 0s` i tematem z prefiksem `[KRYTYCZNY]`. Ostrzeżenia nie są wyciszane, więc przy S3 przychodzą trzy osobne e-maile: `HighErrorRate`, `AnomalyDetected` i `[KRYTYCZNY] … IncidentConfirmed`.

Dlaczego tak: reguła wyłapuje znane objawy z jasnym progiem, a model to, czego progi nie opisują (S6, wzorce wielu cech). Wymóg zgody obu dla tej samej usługi ma ograniczać fałszywe eskalacje. Koszt: incydent bez alertu regułowego tej usługi nie zostanie potwierdzony (np. S6 w T30 albo S1 w `t21-pelny`).

Warunek sprawdzają testy jednostkowe `tests/rules/incident-confirmed.test.yaml` (`promtool test rules` w `make manifests`): pending bez incydentu, firing z incydentem, koniec flagi kończy incydent, alert innej usługi i zatrzymany detektor nie dają incydentu, kilka alertów regułowych daje jeden incydent na usługę.

### Oczekiwane alerty S1–S7

Oczekiwanie z mechanizmu scenariusza (tabela w [docs/architektura.md](architektura.md#scenariusze-awarii)) i pomiarów T19, T21, T23 i T24. Kolumna „W klastrze” podaje źródła, które rozpoczęły alert detektora usługi docelowej i dały wykrycie w dwóch przebiegach T30 (w nawiasie: w ilu przebiegach; sekcja [„Ewaluacja na klastrze (T30)”](#ewaluacja-na-klastrze-t30)).

| Scenariusz | rules | ml | hybrid | Uzasadnienie | W klastrze |
|---|---|---|---|---|---|
| S1 cpu | HighCPU (niepewny) | AnomalyDetected | tylko gdy HighCPU wystrzeli | W `t21-pelny` HighCPU nie wyszedł z pending (spadki CPU poniżej 0,8 po 120 i 150 s); ML zmierzony w T24 (172 i 194 s). | rules: HighCPU (2/2); ml: AnomalyDetected (2/2); hybrid: IncidentConfirmed (2/2) |
| S2 memory | HighMemory | AnomalyDetected | IncidentConfirmed | Pamięć trzyma się na 90% limitu przez 3 min, więc HighMemory (`for: 2m`) wystrzeli w trakcie awarii, gdy flaga ML powinna jeszcze trwać. | rules: HighMemory (2/2); ml: AnomalyDetected (2/2); hybrid: IncidentConfirmed (2/2) |
| S3 errors | HighErrorRate | AnomalyDetected | IncidentConfirmed | Kryterium T25. HighErrorRate: e-mail 196 s od startu (T19), flaga ML od ok. 1,5 min (T23). Wspólne okno to końcówka awarii i ok. 1 min po niej (okno `rate` 1 min). | rules: HighErrorRate (2/2); ml: AnomalyDetected (2/2); hybrid: IncidentConfirmed (2/2) |
| S4 latency | HighLatency | AnomalyDetected | IncidentConfirmed | Jak S3: p95 z okna 1 min. | rules: HighLatency (2/2); ml: AnomalyDetected (2/2); hybrid: IncidentConfirmed (2/2) |
| S5 crash | PodRestarts | AnomalyDetected | IncidentConfirmed | PodRestarts (`for: 0m`) trwa do 5 min po ostatnim crashu, flaga ML od ok. 4 min (T23, `scored_share` 88,2%). | rules: PodRestarts (2/2); ml: AnomalyDetected (2/2); hybrid: IncidentConfirmed (2/2) |
| S6 spike | — | AnomalyDetected | — | Reguły nie mają progu na skok ruchu, więc sam skok nie wystarcza do potwierdzenia incydentu. | rules: —; ml: AnomalyDetected (2/2); hybrid: — |
| S7 scan | PolicyDeniedConnections | AnomalyDetected | IncidentConfirmed | PolicyDeniedConnections po 110–130 s (T19), flaga ML od ok. 2 min (T23); skan trwa 2 min. | rules: PolicyDeniedConnections (2/2); ml: AnomalyDetected (2/2); hybrid: IncidentConfirmed (2/2) |

Ryzyko dla S3–S5: z-score ma 30-minutową historię, do której wchodzą też punkty awarii, więc flaga może zgasnąć wcześniej, niż alert regułowy przejdzie w `firing`. Wtedy `IncidentConfirmed` nie powstanie mimo dwóch ostrzeżeń. W obu przebiegach T30 wspólne okno istniało w S3, S4 i S5 (sekcja „Ewaluacja na klastrze (T30)”).

## Ewaluacja na klastrze (T30)

Dwa pełne przebiegi `chaos/run.py` wykonano 16 grudnia 2026 r. (S1–S7 po kolei, `--gap 10m`): **R1** — `t30-s1-s7-20261216T131717Z` (13:17–14:58 UTC) i **R2** — `t30-s1-s7-20261216T152820Z` (15:28–17:09 UTC). Pierwszy ruszył po rozgrzewce detektora, drugi 30 min po końcu pierwszego. Przed każdym startem modele były gotowe, a przez 30 min nie było alertów z etykietą `detector` ani flagi anomalii. W żadnym przebiegu nie zarejestrowano alertu `firing` o stanie detektora (`component=anomaly-detector`).

`make up` utworzył nowy klaster kind (węzły utworzone o 12:41 UTC) i załadował zbudowane lokalnie obrazy `:dev` z commitu `cd5b283` (względem `3a55760` zmienił się tylko plan). Pod `anomaly-detector` powstał przed R1, nie miał restartów, a jego `imageID` `sha256:789cab53063449ab42984d23f16278877b41ebabfdbf5ac6280c6a7e2ed600c7` zgadzał się z haszem konfiguracji obrazu w logu budowy. Działał z `DETECTOR=zscore` i `TRAIN_WINDOW=30m`. Specyfikacje czterech projektowych `PrometheusRule` zgadzały się z `deploy/observability/` po pominięciu różnic w pustych liniach wyrażeń. Oba `run.json` zapisały `ffc1656` — commit drzewa roboczego przy starcie przebiegów, nie commit wdrożenia.

Watchdog potwierdza tylko dostępność danych Prometheusa. Pokrycie grup `rules-baseline`, `ml-anomaly`, `hybrid-incident` i `service` sprawdzono oddzielnie: w każdym przebiegu znaczniki `prometheus_rule_group_last_evaluation_timestamp_seconds` pokazały 202 ewaluacje każdej grupy, z odstępem najwyżej 30,001 s, a liczniki pominiętych iteracji i błędów ewaluacji nie wzrosły. Po R2 `/api/v1/rules` pokazywało stan `ok` wszystkich tych reguł. Odstępy między próbkami `aiops_anomaly_score` nie przekraczały 15 s, ale część próbek `orders` miała `NaN`. Najdłuższy odstęp między surowymi próbkami reguł nagrywających wyniósł 60 s w każdym przebiegu.

| Przebieg | Ewaluacje na grupę / pominięte / błędy | Najdłuższa ewaluacja grupy | Próbki `aiops_anomaly_score` bez `NaN` (frontend / orders) |
|---|---|---|---|
| R1 | 202 / 0 / 0 | 9,6 ms | 404/404 / 400/404 |
| R2 | 202 / 0 / 0 | 9,2 ms | 404/404 / 398/404 |

Ocenę liczy `python -m aiops.evaluate` (kontrakt: [docs/architektura.md](architektura.md#alerty)) według definicji z sekcji „Jak to sprawdziliśmy”: rules to alerty `detector="rules"`, ml to `AnomalyDetected` (kroczący z-score w klastrze), hybrid-or to rules lub ml, hybrid-and to `IncidentConfirmed`. Alerty `firing` tej samej usługi, które się nakładają albo stykają, liczą się jako jeden alert detektora. Na przykład w S2 `AnomalyDetected` rozpoczyna alert hybrid-or dla `orders`, a `HighMemory` dołącza do trwającego alertu. Raporty `detection-report.md` i `detection-report.json` są w `reports/runs/<id>/` (poza git); kopie obu raportów Markdown są przeznaczone do komentarza w #30.

Te same przebiegi oceniono offline: `aiops.export` od 30 min przed startem do końca przebiegu i `aiops.score` z IsolationForest p99,5 oraz kroczącym z-score p99,5. W R1 rozgrzewka miała po 59 z 60 pełnych wierszy w obu usługach, a najdłuższe luki eksportu wyniosły po 30 s. W R2 rozgrzewka miała po 60 pełnych wierszy, a luki eksportu wyniosły maksymalnie 0 s dla `frontend` i 60 s dla `orders`. W oknie S5 pokrycie wynikami obu modeli spadło do 88,24% w R1 i 82,35% w R2; pozostałe okna miały pełne pokrycie. Ocena offline liczy alerty bezpośrednio na siatce cech co 30 s, bez dodatkowego oczekiwania na publikację i scrape wyniku detektora ani na ewaluację reguły alertowej, więc opóźnienie offline nie jest pomiarem czasu reakcji klastra.

### Miary

| Detektor | Przebieg | Wykryte | Recall | Precision | F1 | Średnie opóźnienie (s) | Fałszywe alarmy / h |
|---|---|---|---|---|---|---|---|
| rules | `t30-s1-s7-20261216T131717Z` | 6 z 7 | 0,86 | 1,00 | 0,92 | 144 | 0,00 |
| rules | `t30-s1-s7-20261216T152820Z` | 6 z 7 | 0,86 | 1,00 | 0,92 | 147 | 0,00 |
| rules | razem | 12 z 14 | 0,86 | 1,00 | 0,92 | 145 | 0,00 |
| ml | `t30-s1-s7-20261216T131717Z` | 7 z 7 | 1,00 | 1,00 | 1,00 | 159 | 0,00 |
| ml | `t30-s1-s7-20261216T152820Z` | 7 z 7 | 1,00 | 1,00 | 1,00 | 165 | 0,00 |
| ml | razem | 14 z 14 | 1,00 | 1,00 | 1,00 | 162 | 0,00 |
| hybrid-or | `t30-s1-s7-20261216T131717Z` | 7 z 7 | 1,00 | 1,00 | 1,00 | 121 | 0,00 |
| hybrid-or | `t30-s1-s7-20261216T152820Z` | 7 z 7 | 1,00 | 1,00 | 1,00 | 118 | 0,00 |
| hybrid-or | razem | 14 z 14 | 1,00 | 1,00 | 1,00 | 119 | 0,00 |
| hybrid-and | `t30-s1-s7-20261216T131717Z` | 6 z 7 | 0,86 | 1,00 | 0,92 | 159 | 0,00 |
| hybrid-and | `t30-s1-s7-20261216T152820Z` | 6 z 7 | 0,86 | 1,00 | 0,92 | 162 | 0,00 |
| hybrid-and | razem | 12 z 14 | 0,86 | 1,00 | 0,92 | 161 | 0,00 |
| IsolationForest p99,5 (offline) | `t30-s1-s7-20261216T131717Z` | 1 z 7 | 0,14 | 1,00 | 0,25 | 90 | 0,00 |
| IsolationForest p99,5 (offline) | `t30-s1-s7-20261216T152820Z` | 2 z 7 | 0,29 | 1,00 | 0,44 | 120 | 0,00 |
| IsolationForest p99,5 (offline) | razem | 3 z 14 | 0,21 | 1,00 | 0,35 | 110 | 0,00 |
| z-score p99,5 (offline) | `t30-s1-s7-20261216T131717Z` | 7 z 7 | 1,00 | 1,00 | 1,00 | 120 | 0,00 |
| z-score p99,5 (offline) | `t30-s1-s7-20261216T152820Z` | 7 z 7 | 1,00 | 1,00 | 1,00 | 128 | 0,00 |
| z-score p99,5 (offline) | razem | 14 z 14 | 1,00 | 1,00 | 1,00 | 124 | 0,00 |

Wiersz „razem”: recall = wykryte w obu przebiegach / 14, precision = alerty w oknach / wszystkie alerty obu przebiegów, F1 z tych dwóch wartości, średnie opóźnienie ze wszystkich wykryć, fałszywe alarmy / suma godzin oceny.

### Wykrycia według scenariusza

W ilu przebiegach scenariusz został wykryty; w nawiasie opóźnienia od początku okna w kolejnych przebiegach z wykryciem.

| Scenariusz | rules | ml | hybrid-or | hybrid-and | IsolationForest p99,5 (offline) | z-score p99,5 (offline) |
|---|---|---|---|---|---|---|
| S1 cpu | 2/2 (190 s; 217 s) | 2/2 (130 s; 126 s) | 2/2 (130 s; 126 s) | 2/2 (200 s; 227 s) | 1/2 (150 s) | 2/2 (90 s; 90 s) |
| S2 memory | 2/2 (160 s; 157 s) | 2/2 (130 s; 126 s) | 2/2 (130 s; 126 s) | 2/2 (170 s; 167 s) | 0/2 | 2/2 (90 s; 90 s) |
| S3 errors | 2/2 (190 s; 187 s) | 2/2 (160 s; 156 s) | 2/2 (160 s; 156 s) | 2/2 (200 s; 197 s) | 0/2 | 2/2 (120 s; 120 s) |
| S4 latency | 2/2 (160 s; 187 s) | 2/2 (130 s; 156 s) | 2/2 (130 s; 156 s) | 2/2 (170 s; 197 s) | 0/2 | 2/2 (90 s; 120 s) |
| S5 crash | 2/2 (40 s; 37 s) | 2/2 (280 s; 306 s) | 2/2 (40 s; 37 s) | 2/2 (80 s; 77 s) | 0/2 | 2/2 (240 s; 270 s) |
| S6 spike | 0/2 | 2/2 (130 s; 126 s) | 2/2 (130 s; 126 s) | 0/2 | 2/2 (90 s; 90 s) | 2/2 (90 s; 90 s) |
| S7 scan | 2/2 (128 s; 96 s) | 2/2 (158 s; 156 s) | 2/2 (128 s; 96 s) | 2/2 (138 s; 106 s) | 0/2 | 2/2 (118 s; 119 s) |

### Które scenariusze gubi każdy detektor i dlaczego

W klastrze podstawą diagnozy są historyczne próbki `ALERTS` i pola `active_at_start` oraz `pending_only` raportu. Warunki alertów odtworzone na podstawie bieżącego `lastEvaluation` są przybliżeniem, nie zapisem faktycznych ewaluacji. Przyczyny niewykryć S6 nie zależą od odtworzonej fazy. Offline podstawą diagnozy są wyniki modeli w oknach wykrycia. Stałość cechy badano tylko dla IsolationForest i tylko na pełnych wierszach użytych do treningu.

- **rules:**
  - S6 spike (niewykryty w 2 z 2 przebiegów): reguły nie mają progu na skok ruchu; w obu oknach historyczne `ALERTS` dla `frontend` nie zawierały alertu regułowego ani `pending`, ani `firing`.
- **ml:** nie gubi żadnego scenariusza.
- **hybrid-or:** nie gubi żadnego scenariusza.
- **hybrid-and:**
  - S6 spike (niewykryty w 2 z 2 przebiegów): brak alertu regułowego `firing` dla `frontend` w obu oknach, choć `AnomalyDetected` przeszedł z `pending` w `firing`.
- **IsolationForest p99,5 (offline):**
  - S1 cpu (niewykryty w 1 z 2 przebiegów): w R1 wynik nie przekroczył progu (maks. wynik/próg 0,84).
  - S2 memory (niewykryty w 2 z 2 przebiegów): wynik nie przekroczył progu (maks. 0,80 w R1 i 0,99 w R2).
  - S3 errors (niewykryty w 2 z 2 przebiegów): `http_errors_ratio_rate1m` była stała w zbiorze treningowym, więc las nie ma podziałów według tej cechy; wynik nie przekroczył progu (maks. 0,72 i 0,89).
  - S4 latency (niewykryty w 2 z 2 przebiegów): w R1 wynik nie przekroczył progu (maks. 0,77); w R2 przekroczył go tylko przez 1 krok (maks. 1,007), a alert wymaga 3 kolejnych kroków z flagą.
  - S5 crash (niewykryty w 2 z 2 przebiegów): `restarts_increase5m` była stała w zbiorze treningowym, więc las nie ma podziałów według tej cechy; wynik nie przekroczył progu (maks. 0,77 i 0,90). Pokrycie okna: 88,24% i 82,35%.
  - S7 scan (niewykryty w 2 z 2 przebiegów): `policy_drops_rate1m` była stała w zbiorze treningowym, więc las nie ma podziałów według tej cechy; wynik nie przekroczył progu (maks. 0,74 i 0,87).
- **z-score p99,5 (offline):** nie gubi żadnego scenariusza.

### Wartość ML względem reguł

W porównaniu par (przebieg, scenariusz) ML wykrył dwa przypadki pominięte przez reguły — S6 w R1 i R2 — a reguły nie wykryły żadnego przypadku pominiętego przez ML. Średnie ze wszystkich wykryć (162 s dla ML i 145 s dla reguł) dotyczą różnych zbiorów; na 12 wspólnych wykryciach było to odpowiednio 168 s i 145 s. Oba detektory miały 0,00 fałszywego alarmu na godzinę, więc te dwa przebiegi nie wykazały różnicy pod tym względem. Dodanie ML do reguł w hybrid-or podniosło recall z 0,86 do 1,00 (z 12 do 14 wykryć) przy średnim opóźnieniu 119 s. `IncidentConfirmed` potwierdził S1–S5 i S7 w obu przebiegach (12 z 14 przypadków); w obu oknach S6 nie mógł powstać bez alertu regułowego `firing`. Offline IsolationForest p99,5 uzyskał recall 0,21 i F1 0,35, a kroczący z-score odpowiednio 1,00 i 1,00, co wspiera wybór `DETECTOR=zscore` dla tych scenariuszy.

Zmianę cechy ruchu wychodzącego w S6 opisuje [wiersz Z2 macierzy bezpieczeństwa](bezpieczenstwo.md#macierz-zagrożenie--kontrola--zadanie--test). S1–S7 nie sprawdzają wykrywania eksfiltracji.

## Ryzyka dla innych zadań

- **S1 i HighCPU (T19, T21).** W prototypie S1 trwał 2 min i reguły nie wykryły go ani razu: `HighCPU` ma `for: 2m`, więc warunek musi być spełniony w 5 kolejnych ewaluacjach co 30 s (120–150 s zależnie od fazy ewaluacji). T21 wydłużył S1 do 4 min na podstawie modelu, w którym przy pełnym obciążeniu `service:cpu_usage_ratio_of_limit` (rate z 1 min) przekracza 0,8 od ok. 48 s po starcie awarii do ok. 12 s po jej końcu, czyli przez czas awarii minus 36 s (204 s przy 4 min). Pomiar w przebiegu `t21-pelny` (2026-11-24) temu przeczy: `service:cpu_usage_ratio_of_limit{service="orders"}` co 30 s od startu S1 wynosił 0,04; 0,01; 0,40; 1,00; 0,71; 0,75; 1,00; 1,00; 1,00; 1,00; 0,45; 0,01; 0,02. Spadek do 0,71 i 0,75 po 120 i 150 s wyzerował licznik `for`, więc `HighCPU` był tylko w stanie pending (najwyżej ok. 105 s), nie wystrzelił i nie wysłał e-maila: 4 min nie zawsze wystarczają. Dłuższy S1, krótszy `for` w `HighCPU` albo przyjęcie, że reguły nie wykrywają S1, to osobna decyzja; T21 nie zmienia reguły `HighCPU`.
- **Dane są syntetyczne.** Skutki scenariuszy i szum wynikają z założeń prototypu. Rozkłady, korelacje i sezonowość ruchu bazowego z klastra pokazuje [`aiops/notebooks/02-eda.ipynb`](../aiops/notebooks/02-eda.ipynb) (T20); różnice co najmniej 2× względem założeń prototypu (prototyp → klaster): CPU/limit, wyraz wolny (frontend): 0,04 → 0,0028; CPU/limit na 1 żądanie/s (frontend): 0,009 → 0,0028; B wysłane na żądanie, mediana (frontend): 1600 → 759; p95 (s), wyraz wolny (frontend): 0,03 → 0,0048; p95 (s) na 1 żądanie/s (frontend): 0,0008 → −1,1e-06; udział 5xx, średnia (frontend): 0,001 → 0; CPU/limit, wyraz wolny (orders): 0,03 → 0,0026; CPU/limit na 1 żądanie/s (orders): 0,01 → 0,0026; p95 (s), wyraz wolny (orders): 0,012 → 0,0048; p95 (s) na 1 żądanie/s (orders): 0,0004 → 3,0e-07; udział 5xx, średnia (orders): 0,001 → 0. Liczby z klastra dla modelu są w sekcji „Wyniki na klastrze (T23)”; alerty z Prometheusa ocenia sekcja „Ewaluacja na klastrze (T30)”.
- **Rozgrzewka i dryf w klastrze (T24, T28).** Z `TRAIN_WINDOW=10m` (e2e w CI) IsolationForest p99,5 daje w ustalonym ruchu 2,05 fałszywego alarmu na godzinę. W pomiarze przy rosnącej pamięci orders (`baseline.parquet`) IsolationForest uczony raz na 30 min rozgrzewki daje 3,31 fałszywego alarmu na godzinę. Taki dryf może wrócić po `make up` albo po S5. Detektor (T24) w trybie z-score pobiera co 30 s cechy z ostatnich 30 min.
