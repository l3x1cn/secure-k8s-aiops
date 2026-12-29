# T31 · Raport testów i mapa kryteriów odbioru (issue #31)

## Context

Issue #31 (T31, R2 Bezpieczeństwo, Sprint 4, MVP, kryterium odbioru). Zależności T15, T26, T27, T28 i T30 są zamknięte i scalone. Zakres z issue:
- `make report` → `reports/raport-testow.md`. Raport zawiera wyniki pytest (pass/fail na pakiet), podsumowanie Trivy (CVE według ważności na obraz), raport detekcji i link do zielonego przebiegu e2e;
- tabela 5 kryteriów odbioru i 4 wymogów bezpieczeństwa → dowód (ID testu, link do CI, zrzut ekranu);
- wersja końcowa skopiowana do `docs/raport-testow.md` i oznaczona tagiem `v1.0`.

Kryteria akceptacji: każde kryterium ma działający link do dowodu; raport przejrzały 4 osoby. Komentarz właściciela w #31 (T27): opóźnienia e-maili e2e są we właściwościach JUnit `email_delay_seconds:<alert>`.

### Decyzje właściciela (2026-12-29, odpowiedzi w planowaniu)

1. **Dwa PR-y.** PR1 (ten delivery, Taski 1–3): `make report`, JUnit z `make unit` i artefakt `unit-reports` w CI, dokumentacja. Po scaleniu PR1: zielony E2E na jego commicie, `make report` i PR2 z `docs/raport-testow.md`, przegląd i tag `v1.0` (sekcja „Po scaleniu PR1”). Wszystkie dowody raportu pochodzą z przebiegów jednego commitu `main`.
2. **Zrzuty ekranu:** tylko istniejące w `docs/img/` (Hubble i trzy dashboardy). Kryterium „Alert” dowodzą testy e2e e-maili, link do joba E2E i zmierzone opóźnienia; nowych zrzutów nie robimy.
3. **„Raport przejrzały 4 osoby”:** tabela „Przegląd” z czterema rolami R1–R4. Każda z dwóch osób zespołu podpisuje swoje dwie role w PR2 datą i linkiem do recenzji albo komentarza. Zmianę odnotowujemy w #31.

### Decyzje planu

- **Źródło dowodów: artefakty GitHub Actions, nie lokalne `reports/`.** Raport ma zawierać link do zielonego E2E, a E2E działa w CI. `make report` wybiera przebieg E2E i bierze przebiegi CI oraz Images z pushu tego samego commitu (`headSha`). Artefakty pobiera przez `gh`. Lokalnego trybu bez CI nie ma.
- **Generator to skrypt hosta `scripts/report.py`, tylko biblioteka standardowa.** Wzorem jest `chaos/run.py:455-515`: `main(argv, *, wstrzykiwane zależności) -> int`, docstring i pomoc po polsku, błędy krytyczne na stderr po angielsku. Testy są w `scripts/tests/test_report.py` i ładują skrypt z pliku jak `chaos/tests/test_run.py:16-22`. Katalog `scripts` dochodzi do `testpaths`. Nowy pakiet workspace'u wymagałby linii `COPY` we wszystkich Dockerfile'ach, a `aiops` to pakiet obrazu detektora.
- **`gh` spoza `mise.toml`.** Potrzebuje go tylko `make report`, więc `make doctor` nie wymaga go od zespołu. Skrypt woła każde polecenie `gh` z `-R l3x1cn/secure-k8s-aiops`.
- **Obrazy z nazw jobów, nie z nowej listy.** Lista obrazów występuje już w siedmiu miejscach z zasadą „zmieniaj razem”. Raport bierze więc obrazy z jobów `push (<nazwa>)` przebiegu Images i nie dokłada ósmej kopii listy.
- **Raport ewaluacji wklejony z artefaktu.** Generator wstawia `e2e-reports/runs/e2e/detection-report.md` (format T30, `aiops/src/aiops/evaluate.py:147-224`) z nagłówkami obniżonymi o dwa poziomy. Nie importuje `aiops`, które ciągnie pandas.
- **Linki względne `../…`.** `reports/` i `docs/` leżą na tej samej głębokości, więc `../tests/…`, `../docs/img/…` i `../scripts/report.py` działają w `reports/raport-testow.md` i w kopii `docs/raport-testow.md`. Linki do commitu, przebiegów, jobów, issues i PR są bezwzględne (`https://github.com/l3x1cn/secure-k8s-aiops/…`).
- **Selektory testów nie są przypisane do plików JUnit.** Identyfikator węzła pytest (ścieżka pliku + funkcja) jest w repozytorium jednoznaczny, a wszystkie pliki JUnit pochodzą z przebiegów wybranych dla jednego commitu. Dowód z jobem wiąże kolumna „Job” tabeli pakietów oraz wymóg `success` jobów kryterium. Przypisanie do pliku usztywniłoby raport względem podziału testów w `e2e.yml` (S1 osobno), a nie dodałoby żadnego dowodu.
- **Ścisły kod wyjścia.** Kod 0 tylko wtedy, gdy raport nie ma żadnego problemu. Przy problemach plik i tak powstaje, a sekcja „Problemy” i kod 1 to pokazują. Stary `reports/raport-testow.md` znika na starcie, więc wynik nieudanego wywołania nie udaje nowego (zasada z `scripts/trivy.sh:85-87`). Nieudane pobranie artefaktu też jest problemem, a jego częściowo rozpakowany katalog zostaje usunięty.
- **`reports/ci/` należy do skryptu.** Skrypt usuwa ten katalog przed pobraniem tylko wtedy, gdy ma on znacznik `.report-artifacts` z poprzedniego przebiegu. Katalog bez znacznika daje kod 1 i zostaje nietknięty.
- **`E2E_RUN` jako zmienna środowiska, nie tekst polecenia.** GNU make eksportuje zmienne z wiersza poleceń do środowiska receptury. Cel `report` woła więc skrypt bez interpolacji `$(E2E_RUN)`, a skrypt czyta `E2E_RUN` jako domyślną wartość `--e2e-run` i waliduje ją argparse'em.

### Ustalone fakty (sprawdzone 2026-12-29)

- **Repozytorium:**
  - `origin/main` = `24eca42` (merge PR #100, T28); lokalny `main` jest 8 commitów za nim, bieżąca gałąź to `t28-e2e-ci`, drzewo czyste.
  - Konwencje: gałąź `txx-krotki-opis`, PR z `Closes #N`, squash, ruleset tylko na gałęzi `main` (bez reguł tagów).
  - Współpracownicy: `l3x1cn` (admin) i `DreadGoblin` (write; commity PR #57 podpisane „Szymon Przybyła”, czyli Szymon P., R3/R4).
  - Retencja logów i artefaktów: 90 dni; `e2e-reports` ma `retention-days: 30`.
- **E2E na `main` jest czerwony:** przebieg 50754733161 (`24eca42`, push) padł w kroku 8 „Testy e2e: S1”: `Failed: AnomalyDetected orders aktywny o 08:08:14 UTC: S1 wymaga 30 min bez anomalii orders (historia z-score detektora). Ponów po 08:38:44 UTC.`
  - Jego artefakt `e2e-reports` (do 2027-01-20) ma `junit-test-s1.xml`, `test-s1.html` i `diagnostics/`. Nie ma `junit-test.xml` ani `runs/e2e/`.
  - Zielony był tylko próbny przebieg 50715027734 z gałęzi `t28-e2e-proba` (`f918852`).
  - Plan T28 uznał ten komunikat za zachowanie produktu albo testu, którego T28 nie zmienia (`docs/plans/2026-12-21-t28-e2e-ci.md`, „Assumptions & contingencies”).
- **CI i Images dla `24eca42`:**
  - CI 50754733043: `success`, artefakt `trivy-config`, joby `unit`, `manifests`, `lint`, `secrets`, `sarif`;
  - Images 50754733042: `success`, artefakty `trivy-image-{frontend,orders,fault-runner,anomaly-detector}` oraz `*.dockerbuild`. Na pushu joby nazywają się `push (<nazwa>)`, a `build (${{ matrix.image }})` jest `skipped`;
  - artefakty są dostępne do 2027-03-21.
- **`gh` 2.108.0** (`/usr/bin/gh`) jest zalogowany jako `l3x1cn`.
  - `gh run list` ma `--commit`, `--event`, `--branch`, `--status success`, `--workflow` i `--json` z polami `databaseId,headSha,attempt,…`.
  - `gh run view --json` ma pole `jobs` z `name`, `conclusion` i `url`.
  - Według `gh run download --help` jeden artefakt wskazany `-n` trafia wprost do katalogu `-D`.
- **JUnit (pytest, xunit2):**
  - postać: `<testsuites><testsuite …><properties>…</properties><testcase classname="tests.e2e.test_alert_flow" name="test_s1_sends_anomaly_detected_email" time="183.659"/>`;
  - parametry trafiają do `name` (`test_x[shop]`); w testach nie ma klas; błąd zbierania ma `classname=""` i `name` z kropkową ścieżką modułu;
  - właściwości `email_delay_seconds:AnomalyDetected|PolicyDeniedConnections|IncidentConfirmed` test zapisuje na poziomie `testsuite`, tylko po odebraniu e-maila (`tests/e2e/test_alert_flow.py:497-547`);
  - cały XML to jedna linia, więc liczy się `grep -o … | wc -l`, nie `grep -c`;
  - `make unit` (`Makefile:38-41`) nie zapisuje dziś JUnit, a job `unit` (`.github/workflows/ci.yml:40-54`) nie ma artefaktu.
- **Trivy JSON (Trivy 0.76.0):**
  - pola: `SchemaVersion` 2, `ArtifactType` (`container_image` dla obrazu, `filesystem` dla `deploy/`), `Trivy.Version`, `ArtifactName`, `CreatedAt`, `Metadata.OS.{Family,Name}`, `Results[].{Target,Class,Vulnerabilities[].Severity,Secrets[].Severity,Misconfigurations[].{Severity,Status}}`;
  - puste listy znalezisk Trivy pomija w JSON;
  - obraz skanuje się z `--ignore-unfixed`, więc JSON obrazu ma tylko podatności z poprawką;
  - bramka to `trivy convert --scanners vuln,secret` (`misconfig` dla `deploy/`) `--severity HIGH,CRITICAL --exit-code 1` (`scripts/trivy.sh:89-106`);
  - wpisy z `.trivyignore` są już odjęte (plik nie ma dziś wpisów).
- **Raport detekcji:** `detection-report.md` zaczyna się od `# Ewaluacja detekcji: przebieg <run>`, a dalej ma sekcje `## Miary`, `## Wykrycia według scenariusza` i `## Alerty detektorów` (`aiops/src/aiops/evaluate.py:147-224`). Escapowanie komórek to `_CELL_ESCAPES` (`evaluate.py:53-63`).
- **Dowody poza CI:**
  - zrzuty `docs/img/hubble-intruder-orders-dropped.png`, `grafana-platforma.png`, `grafana-bezpieczenstwo.png` i `grafana-aiops.png`;
  - `make down && make up` od zera na dwóch maszynach: R1 w `https://github.com/l3x1cn/secure-k8s-aiops/issues/4#issuecomment-6664569509` (T04, dwa przebiegi) i druga osoba zespołu w `https://github.com/l3x1cn/secure-k8s-aiops/pull/57#issuecomment-6795148936` (T18: „świeży klaster (`make down && make up`)”);
  - Loki: `…/issues/17#issuecomment-7098293796` (T17);
  - blokada commitu przez pre-commit: `…/issues/14#issuecomment-6787461751` (T14, sekcja „2. Commit z fałszywym kluczem blokuje pre-commit”);
  - test mutacyjny `shop/default-deny`: `…/issues/26#issuecomment-7067155132` (T26);
  - testowe PR #45 (gitleaks) i #62 (`FROM python:3.8-slim`, Trivy), oba zamknięte.
- **Kryteria:** KO1–KO5 to tabela „Kryteria odbioru → dowód” w `docs/karta-projektu.md:42-50`, a W1–W4 to „Wymogi bezpieczeństwa MVP” w `docs/bezpieczenstwo.md:65-74`, z nazwanymi testami. Wszystkie nazwy testów z tabeli kryteriów niżej sprawdzone `grep -n "^def test_"`.

### Stan docelowy

- Po PR1: `make report [E2E_RUN=<id>]` pobiera artefakty do `reports/ci/` i zapisuje `reports/raport-testow.md`. Raport ma mapę KO1–KO5 i W1–W4 ze stanem, wyniki pytest według pakietów, tabele Trivy i raport ewaluacji. `make unit` zapisuje `reports/junit-unit.xml`, a job `unit` wysyła go jako artefakt `unit-reports`. Kontrakt opisują README i `docs/architektura.md`.
- Po PR2: `docs/raport-testow.md` to kopia raportu z kodem 0 dla zielonego E2E na commicie PR1, z wypełnioną tabelą „Przegląd” R1–R4 i sprawdzonymi linkami. Tag `v1.0` wskazuje commit scalenia PR2; #31 zamyka się ręcznie po sprawdzeniu tagu.

## Warunek wstępny (główny agent, przed Taskiem 1)

Polecenia z korzenia repozytorium:

1. `git status --short` → pusto; `git fetch origin`.
2. `test -e reports/ci && echo istnieje` → brak wyjścia. Gdy katalog istnieje, zatrzymaj się i zapytaj właściciela: skrypt odmówi pracy z katalogiem bez znacznika.
3. `git switch -c t31-raport-testow origin/main` (`origin/main` = `24eca42` albo nowszy).
4. `gh auth status` → `Logged in to github.com`. Bez tego nie da się wykonać kroków 5–8 Verification.

## Approach

Taski idą po kolei: Task 2 woła skrypt z Tasku 1, a Task 3 opisuje oba. Task 1 to Python, Taski 2 i 3 to konfiguracja, CI i dokumentacja. Numery linii to wskazówki; przed edycją przeczytaj plik.

### Task 1: Generator raportu `scripts/report.py` z testami
**Commit:** feat(scripts): raport testów z mapą kryteriów odbioru z artefaktów CI (T31)

**Files:**
- Create: `scripts/report.py`
- Test: `scripts/tests/test_report.py`
- Modify: `pyproject.toml`

1. W `pyproject.toml`, w `[tool.pytest.ini_options]`, zamień komentarz i `testpaths` na:

```toml
# Testy jednostkowe bez klastra (`make unit`, job unit w CI), także scripts/tests (generator raportu
# testów, T31). Testy wymagające klastra trafiają do tests/ (T11–T14, T26, T27), który nie należy do testpaths.
testpaths = ["aiops", "chaos", "libs", "scripts", "services"]
```

2. Najpierw testy: utwórz `scripts/tests/test_report.py`. Ładuj skrypt jak `chaos/tests/test_run.py:16-22`, z nazwą modułu `scripts_report` i ścieżką `Path(__file__).resolve().parents[1] / "report.py"` (rejestracja w `sys.modules` jest potrzebna dataclassom). Pomocniki w module testów:
   - `junit(cases, delays={})` buduje XML przez `xml.etree.ElementTree`, więc nowa linia w atrybucie zostaje zapisana jako `&#10;`. Zwraca tekst. `cases` to krotki `(classname, name, outcome, message)` z `outcome` ∈ `passed|failed|error|skipped`; `delays` dają właściwości `email_delay_seconds:<alert>` w `testsuite`.
   - `bundle(root)` zapisuje w `root` komplet zielonych artefaktów w układzie jak w CI i zwraca `root`:
     - `unit-reports/junit-unit.xml`: zaliczone `aiops.tests.test_a::test_x` i `scripts.tests.test_report::test_y`;
     - `e2e-reports/junit-test-s1.xml`: zaliczony `tests.e2e.test_alert_flow::test_s1_sends_anomaly_detected_email` i opóźnienie `AnomalyDetected` = 177.1;
     - `e2e-reports/junit-test.xml`: po jednym zaliczonym przypadku każdego selektora z tabeli kryteriów spod `tests/`, oprócz S1, w tym `test_intruder_to_unlisted_pod_is_denied[shop]`, `test_namespace_has_default_deny[shop]` i `test_permission_matrix[dev-get-secrets-shop-False]`. Do tego pominięty `tests.observability.test_traffic::test_frontend_rate_oscillates_with_30_minute_period` z `message="Locust działa krócej niż 65 min"` oraz opóźnienia `PolicyDeniedConnections` = 143.0 i `IncidentConfirmed` = 123.1;
     - `e2e-reports/runs/e2e/detection-report.md` = `"# Ewaluacja detekcji: przebieg e2e\n\n## Miary\n\n| Detektor | Wykryte |\n|---|---|\n| ml | 3 z 3 |\n"`;
     - `trivy-config/config.json`: `SchemaVersion` 2, `ArtifactType` `filesystem`, `ArtifactName` `deploy`, `Trivy.Version` `0.76.0`, jeden wynik `Class: config` z jedną `Misconfigurations` `{Severity: MEDIUM, Status: FAIL}`;
     - `trivy-image-frontend/image-frontend.json`: `SchemaVersion` 2, `ArtifactType` `container_image`, `ArtifactName` `ghcr.io/l3x1cn/secure-k8s-aiops/frontend:sha-abc1234`, `Metadata.OS` `debian 13.8`, `Trivy.Version` `0.76.0` i jedna podatność `MEDIUM`;
     - `trivy-image-orders/image-orders.json`: to samo dla `orders`, ale bez kluczy `Vulnerabilities` i `Secrets` (czysty skan).
   - `green_runs()` zwraca `Runs` z commitem `abc1234def0123456789abcdef0123456789abcd`, adresami `https://github.com/l3x1cn/secure-k8s-aiops/actions/runs/<id>` i `…/job/<n>`, `created` 2026-12-30 08:00 UTC i `attempt` 1:
     - E2E: id 101, `workflow="E2E"`, `branch="main"`, `event="push"`, `status="completed"`, `conclusion="success"`, job `e2e`;
     - CI: id 102, joby `unit`, `secrets` i `manifests`;
     - Images: id 103, joby `push (frontend)` i `push (orders)` z `success` oraz `build (${{ matrix.image }})` z `skipped`.
   - `NOW = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)`.
   - `slugs(markdown)` zwraca zbiór kotwic GitHuba z nagłówków `#…######`: małe litery, usunięte znaki spoza `[\w\- ]`, spacje zamienione na `-`.
   - `FakeGh` to obiekt wywoływalny `(args) -> str`, który zapisuje każde wywołanie w `calls`:
     - na `run list` zwraca JSON zależny od `--workflow`;
     - na `run view` zwraca JSON z polami `RUN_FIELDS`;
     - na `run download` kopiuje `bundle/<-n>/` do katalogu `-D`;
     - dla nazwy z `fail_after_copy` najpierw kopiuje, a potem rzuca `GhError("no artifact matches")`.

   Przypadki testowe (asercje na wartościach, nie na kolejności całego tekstu):
   1. `test_package_of_test_file`: `package_of` zwraca:
      - `aiops` dla `aiops/tests/test_a.py`;
      - `libs/observability` dla `libs/observability/tests/test_observability.py`;
      - `services/orders` dla `services/orders/tests/test_app.py`;
      - `scripts` dla `scripts/tests/test_report.py`;
      - `tests/security` dla `tests/security/test_rbac.py`;
      - `docs` dla `docs/test_x.py` (ścieżka bez katalogu `tests` daje katalog pliku).
   2. `test_read_junit_cases_and_delays`: `read_junit` zwraca węzeł `tests/security/test_network_policies.py::test_intruder_to_unlisted_pod_is_denied[shop]` z `passed`. `failure` z `message="boom | x\ny"` daje `failed` z komunikatem `boom | x` (pierwsza linia). `skipped` zachowuje komunikat. Błąd zbierania (`classname=""`, `name="tests.security.test_rbac"`) daje węzeł `tests/security/test_rbac.py`, pakiet `tests/security` i `error`. Opóźnienia mają postać `{"AnomalyDetected": 177.1}`.
   3. `test_selector_matching`:
      - selektor funkcji obejmuje `…::test_intruder_to_unlisted_pod_is_denied[shop]`, ale nie `…::test_intruder_to_orders_is_denied_extra`;
      - selektor pliku `tests/security/test_pod_security.py` obejmuje każdy test tego pliku;
      - selektor katalogu `tests/e2e/` nie obejmuje `tests/e2e2/test_x.py::test_y`.
   4. `test_complete_bundle_meets_every_criterion`: `render(green_runs(), bundle(tmp_path), NOW)` zwraca `problems == []`. W tekście są:
      - linia `- Wynik: wszystkie kryteria spełnione, bez problemów.`;
      - dla każdego klucza KO1–KO5 i W1–W4 linia zaczynająca się od `| <klucz> ` i zawierająca `| spełnione |`;
      - wiersz `` | `aiops` | `` w tabeli pakietów;
      - wiersze `| frontend |` i `| orders |` z `| zielona |`, przy czym wiersz `orders` ma same zera;
      - `### Ewaluacja detekcji: przebieg e2e` i `#### Miary`;
      - `AnomalyDetected 177,1 s` w wierszu KO4;
      - `Wygenerowano: 2026-12-30 12:00 UTC.`;
      - brak `## Problemy`.
   5. `test_missing_file_and_failed_test_are_problems`: usuń `e2e-reports/junit-test.xml` i nadpisz `unit-reports/junit-unit.xml` tak, by `test_x` miał `failure` z `message="boom | x\ny"`. Problemy zawierają:
      - ``brak pliku `e2e-reports/junit-test.xml` ``;
      - ``test niezaliczony: `aiops/tests/test_a.py::test_x` ``;
      - `KO1 Powtarzalny manifest: niespełnione`, `KO2 Odmowa połączenia: niespełnione` i `KO5 Raport testów: niespełnione` (brak pliku).

      Tekst zawiera `boom &#124; x` i `## Problemy`, a nie zawiera `boom &#124; x y`.
   6. `test_trivy_gate_counts_high_critical_and_secrets`: obraz `frontend` ma podatności `CRITICAL`, `HIGH` i `LOW` oraz sekret `HIGH`; `config.json` ma `FAIL` `HIGH`. Wiersz `frontend` zawiera `| 1 | 1 | 0 | 1 | 0 | 1 | czerwona |` (CRITICAL, HIGH, MEDIUM, LOW, UNKNOWN, Sekrety, Bramka). Problemy zawierają `bramka Trivy: obraz frontend: znaleziska HIGH/CRITICAL: 3`, ``bramka Trivy: `deploy/`: znaleziska HIGH/CRITICAL: 1`` i `W3 Skan obrazów: niespełnione`.
   7. `test_trivy_scan_validation`: zapisz `{}` jako `image-orders.json` i ustaw w `config.json` `ArtifactType` na `container_image`. Problemy zawierają ``błąd odczytu `trivy-image-orders/image-orders.json`: not a Trivy container_image report`` i ``błąd odczytu `trivy-config/config.json`: not a Trivy filesystem report``. Wiersz `orders` kończy się `| brak wyników |`, a W3 jest `niespełnione`.
   8. `test_runs_problems`: E2E z `conclusion="failure"` i `branch="t28-e2e-proba"`, `ci=None`. Problemy zawierają `przebieg E2E 101: failure`, ``przebieg E2E 101 z gałęzi `t28-e2e-proba`, nie z main`` i `brak przebiegu CI (push) dla commitu abc1234`. Wiersz KO5 zawiera `CI · unit: brak przebiegu` i `| niespełnione |`.
   9. `test_ko4_requires_three_email_delays`: bundle bez właściwości `IncidentConfirmed` w `junit-test.xml`. Wiersz KO4 zawiera `IncidentConfirmed —` i `| niespełnione |`, a problemy zawierają `KO4 Alert: niespełnione`.
   10. `test_demote_headings`: `demote("# A\n\n## B\ntekst #x\n") == "### A\n\n#### B\ntekst #x\n"`.
   11. `test_criteria_links_point_to_existing_files`: dla każdego linku z `CRITERIA` zaczynającego się od `../` ścieżka `(REPO_ROOT / "docs" / link).resolve()` istnieje. To zabezpiecza kryterium akceptacji „działający link”.
   12. `test_report_anchors_resolve`: w tekście z przypadku 4 każdy link `](#<kotwica>)` ma kotwicę w `slugs(tekst)`. Każdy link `](../docs/<plik>.md#<kotwica>)` ma kotwicę w `slugs` pliku `REPO_ROOT / "docs" / <plik>.md`, co obejmuje `karta-projektu.md`, `bezpieczenstwo.md` i `detekcja.md`.
   13. `test_main_downloads_artifacts_of_e2e_commit`: `reports = tmp_path / "reports"`, a artefakty FakeGh to `bundle(tmp_path / "bundle")`. Przed wywołaniem istnieją `reports/ci/.report-artifacts`, `reports/ci/stale.txt` i `reports/raport-testow.md` z treścią `stary`. `main(["--reports", str(reports)], gh=FakeGh(...), now=NOW)` zwraca 0. Po wywołaniu:
       - `stale.txt` znika, a `reports/ci/.report-artifacts` istnieje;
       - raport zawiera `E2E: [przebieg 101]`, a stdout to jego ścieżka;
       - `calls` to dokładnie ta sekwencja argv z kroku 3:
         1. lista `e2e.yml`, widok 101;
         2. lista `ci.yml` z `--commit <sha> --event push`, widok 102;
         3. lista `images.yml` z `--commit <sha> --event push`, widok 103;
         4. pobrania z `-D <reports>/ci/<artefakt>`: `e2e-reports`, `unit-reports`, `trivy-config`, `trivy-image-frontend`, `trivy-image-orders`.
   14. `test_main_refuses_foreign_ci_directory`: istnieje `reports/ci/obcy.txt` bez znacznika. `main` zwraca 1, stderr zawiera `refusing to replace`, a `obcy.txt` istnieje. `calls` jest puste.
   15. `test_main_fatal_errors_write_no_report`, sparametryzowany (id `no-green-run`, `other-workflow`, `in-progress`). W każdym przypadku `main` zwraca 1, stderr zawiera podany komunikat, a stary `reports/raport-testow.md` znika:
       - lista E2E zwraca `[]`: `no successful E2E run on main`;
       - `--e2e-run 5` i `workflowName` `CI`: `run 5 is CI, not E2E`;
       - `--e2e-run 5` i `status` `in_progress`: `run 5 is in_progress, wait until it completes`.
   16. `test_main_incomplete_report`: lista `ci.yml` zwraca `[]`, a `trivy-image-orders` jest w `fail_after_copy`. `main` zwraca 1, a raport istnieje i zawiera:
       - `brak przebiegu CI (push) dla commitu abc1234`;
       - ``pobranie artefaktu `trivy-image-orders` z przebiegu Images 103: no artifact matches``;
       - ``brak pliku `trivy-image-orders/image-orders.json` `` (częściowy katalog usunięty).

       Stderr zawiera `report incomplete: `.
   17. `test_e2e_run_from_environment`: przy `monkeypatch.setenv("E2E_RUN", "101")` `main([...])` bez `--e2e-run` woła widok 101 bez listy `e2e.yml`. Przy `E2E_RUN="12;echo x"` `main` rzuca `SystemExit` z kodem 2, a stderr zawiera `expected a run ID (digits), got '12;echo x'`.

   Sparametryzowany jest tylko przypadek 15, więc moduł ma 19 testów. `uv run --locked pytest scripts/tests -q` ma teraz paść, bo nie ma `scripts/report.py`.

3. Utwórz `scripts/report.py`. Docstring modułu po polsku podaje użycie `uv run --locked python scripts/report.py [--e2e-run ID] [--reports DIR]` (`E2E_RUN` w środowisku zastępuje `--e2e-run`), źródła, wynik i kody wyjścia z punktu 5. Dodaje, że linki względne wymagają raportu w katalogu o jeden poziom pod korzeniem repozytorium (`reports/`, `docs/`). Interfejs (Task 2 woła tylko CLI; testy z kroku 2 używają nazw poniżej):

```python
REPO = "l3x1cn/secure-k8s-aiops"
REPO_URL = f"https://github.com/{REPO}"
REPO_ROOT = Path(__file__).resolve().parents[1]
REPORT_NAME = "raport-testow.md"
MARKER = (
    ".report-artifacts"  # znacznik katalogu <reports>/ci utworzonego przez ten skrypt
)
GH_TIMEOUT = 300
RUN_FIELDS = "databaseId,workflowName,headSha,headBranch,event,status,conclusion,url,createdAt,attempt,jobs"
# plik w <reports>/ci/ → (przebieg, job) z linkiem w kolumnie „Job” tabeli pakietów
JUNIT_FILES = {
    "unit-reports/junit-unit.xml": ("ci", "unit"),
    "e2e-reports/junit-test-s1.xml": ("e2e", "e2e"),
    "e2e-reports/junit-test.xml": ("e2e", "e2e"),
}
DETECTION_REPORT = "e2e-reports/runs/e2e/detection-report.md"
CONFIG_SCAN = (
    "trivy-config/config.json"  # obraz: f"trivy-image-{nazwa}/image-{nazwa}.json"
)
SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN")
GATE = frozenset({"CRITICAL", "HIGH"})
ALERTS = ("AnomalyDetected", "PolicyDeniedConnections", "IncidentConfirmed")

type Gh = Callable[[Sequence[str]], str]


class GhError(Exception): ...  # błąd albo brak gh; komunikat gotowy do stderr


class ReportError(
    Exception
): ...  # brak przebiegu E2E, inny workflow, przebieg trwa, obcy katalog ci/


@dataclass(frozen=True)
class Job:
    url: str
    conclusion: str


@dataclass(frozen=True)
class WorkflowRun:
    label: str  # "E2E", "CI", "Images"
    id: int
    workflow: str  # workflowName z gh
    url: str
    branch: str
    event: str
    status: str
    conclusion: str
    created: datetime
    attempt: int
    jobs: dict[str, Job]


@dataclass(frozen=True)
class Runs:
    commit: str
    e2e: WorkflowRun
    ci: WorkflowRun | None
    images: WorkflowRun | None


@dataclass(frozen=True)
class Case:
    node: str  # <ścieżka pliku>[::<name>]
    package: str
    outcome: str  # passed | failed | error | skipped
    seconds: float
    message: str  # pierwsza linia komunikatu failure/error/skipped, najwyżej 300 znaków


@dataclass(frozen=True)
class Criterion:
    key: str
    title: str
    claim: str
    tests: tuple[str, ...]
    jobs: tuple[
        tuple[str, str], ...
    ]  # (przebieg: e2e|ci|images, wzorzec fnmatch nazwy joba)
    links: tuple[tuple[str, str], ...]  # (opis, adres)
    trivy_gate: bool = False
    email_delays: bool = False
    complete_report: bool = False


def run_gh(args: Sequence[str]) -> str: ...
def resolve_runs(gh: Gh, e2e_run: int | None) -> Runs: ...
def download(
    gh: Gh, runs: Runs, directory: Path
) -> list[str]: ...  # problemy nieudanych pobrań
def package_of(path: str) -> str: ...
def read_junit(path: Path) -> tuple[list[Case], dict[str, float]]: ...
def matches(selector: str, node: str) -> bool: ...
def cell(text: str) -> str: ...
def demote(markdown: str) -> str: ...
def render(
    runs: Runs, artifacts: Path, now: datetime, download_problems: Sequence[str] = ()
) -> tuple[str, list[str]]: ...
def build_parser() -> argparse.ArgumentParser: ...
def main(
    argv: Sequence[str] | None = None, *, gh: Gh = run_gh, now: datetime | None = None
) -> int: ...
```

   Zachowanie funkcji:
   - `run_gh(args)` wywołuje `subprocess.run(["gh", *args], capture_output=True, text=True, timeout=GH_TIMEOUT)`. Gdy brak pliku wykonywalnego, rzuca `GhError("gh (GitHub CLI) not found in PATH: install it and run `gh auth login`")`. Przy `TimeoutExpired` komunikat to `gh <args>: timed out after 300 s`, a przy kodzie ≠ 0 `gh <args>: <stderr bez końcowych białych znaków>`. Zwraca stdout.
   - `resolve_runs`:
     - bez `e2e_run` woła `["run", "list", "-R", REPO, "--workflow", "e2e.yml", "--branch", "main", "--status", "success", "--limit", "1", "--json", "databaseId"]`; pusta lista daje `ReportError("no successful E2E run on main")`;
     - potem `["run", "view", str(id), "-R", REPO, "--json", RUN_FIELDS]`. Gdy `workflowName` ≠ `E2E`, rzuca `ReportError(f"run {id} is {workflowName}, not E2E")`, a gdy `status` ≠ `completed`, rzuca `ReportError(f"run {id} is {status}, wait until it completes")`;
     - dla `headSha` E2E i par (`ci.yml`, `CI`) oraz (`images.yml`, `Images`) woła `["run", "list", "-R", REPO, "--workflow", <plik>, "--commit", sha, "--event", "push", "--limit", "1", "--json", "databaseId"]`. Pusta lista daje `None`, a inaczej `run view` jak wyżej;
     - `createdAt` parsuje `datetime.fromisoformat`, a `jobs` mapuje na `{name: Job(url, conclusion)}`.
   - `download` pobiera `["run", "download", str(run.id), "-R", REPO, "-n", artefakt, "-D", str(directory / artefakt)]` w kolejności:
     - `e2e-reports` z E2E;
     - `unit-reports` i `trivy-config` z CI, gdy przebieg CI istnieje;
     - `trivy-image-<nazwa>` z Images, gdy przebieg Images istnieje, dla nazw z jobów `push (<nazwa>)` posortowanych alfabetycznie.

     Po `GhError` usuwa `directory / artefakt`, jeśli istnieje. Dopisuje problem ``pobranie artefaktu `<artefakt>` z przebiegu <label> <id>: <komunikat>`` i przechodzi do następnego artefaktu.
   - `package_of(path)`: dla ścieżki zaczynającej się od `tests/` wynik to `tests/<drugi segment>`. W pozostałych przypadkach wynik to segmenty przed pierwszym segmentem `tests`, połączone `/`, a gdy takiego segmentu nie ma — katalog pliku.
   - `read_junit(path)` czyta plik przez `xml.etree.ElementTree` i dla każdego `testcase` ustala:
     - `dotted = classname or name`, ścieżkę `dotted.replace(".", "/") + ".py"` i węzeł `ścieżka::name`; przy pustym `classname` węzłem jest sama ścieżka;
     - wynik według pierwszego dziecka z listy: `error` daje `error`, `failure` daje `failed`, `skipped` daje `skipped`, brak dziecka daje `passed`; komunikat to pierwsza linia atrybutu `message` tego dziecka, obcięta do 300 znaków;
     - `seconds = float(time or 0)`.

     Zwraca też opóźnienia: właściwości `email_delay_seconds:<alert>` z całego pliku jako `{alert: float}`.
   - `matches(selector, node)`: selektor kończący się na `/` pasuje, gdy ścieżka węzła zaczyna się od selektora. Selektor kończący się na `.py` pasuje, gdy ścieżka węzła jest równa selektorowi. Selektor z `::` pasuje, gdy węzeł bez sufiksu `[…]` jest równy selektorowi.
   - **Odczyt skanów Trivy:** raport jest poprawny przy `SchemaVersion == 2`, niepustym tekstowym `ArtifactName` i `ArtifactType` równym `container_image` (obraz) albo `filesystem` (`deploy/`). Inaczej skan rzuca `ValueError(f"not a Trivy {typ} report")`. Brak `Results`, `Vulnerabilities`, `Secrets` albo `Misconfigurations` oznacza pustą listę.
   - `cell(text)` używa tablicy `_CELL_ESCAPES` skopiowanej z `aiops/src/aiops/evaluate.py:53-63`, z komentarzem o źródle. Przechodzi przez nią każdy tekst z artefaktów spoza backticków: komunikaty testów i system z Trivy. Węzły testów, ścieżki i nazwy obrazów idą w backtickach bez zmian.
   - `demote(markdown)` dodaje `##` przed każdą linią zaczynającą się od `#` i spacji.
   - `render` czyta pliki w `artifacts`. Brak pliku daje problem ``brak pliku `<ścieżka względna>` ``. `OSError`, `ET.ParseError`, `ValueError`, `KeyError` i `TypeError` przy czytaniu dają ``błąd odczytu `<ścieżka względna>`: <wyjątek>``. Obrazy wyznacza tak samo jak `download`. Zwraca tekst według szablonu z kroku 4 i problemy w kolejności:
     1. przebiegi:
        - `przebieg E2E <id>: <conclusion>` przy `conclusion` ≠ `success`;
        - ``przebieg E2E <id> z gałęzi `<branch>`, nie z main``;
        - `brak przebiegu CI (push) dla commitu <sha[:7]>`, to samo dla `Images`;
        - `przebieg CI <id>: <conclusion>`, to samo dla `Images`;
     2. `download_problems` bez zmian;
     3. pliki w kolejności `JUNIT_FILES`, skany obrazów, `CONFIG_SCAN` i `DETECTION_REPORT`;
     4. ``test niezaliczony: `<węzeł>` `` albo ``błąd testu: `<węzeł>` `` w kolejności pakietu i węzła;
     5. `bramka Trivy: obraz <nazwa>: znaleziska HIGH/CRITICAL: <n>`, a dla manifestów ``bramka Trivy: `deploy/`: znaleziska HIGH/CRITICAL: <n>``;
     6. `<klucz> <tytuł>: niespełnione` w kolejności `CRITERIA`.
   - Bramka obrazu: `n` = podatności z `Severity` w `GATE` + sekrety z `Severity` w `GATE`. Bramka manifestów: `n` = `Misconfigurations` ze `Status == "FAIL"` i `Severity` w `GATE`. Zielona przy `n == 0`.
   - Kryterium jest spełnione, gdy zachodzą wszystkie poniższe warunki:
     - każdy selektor ma co najmniej jeden przypadek `passed` i żadnego `failed` ani `error`;
     - każdy wzorzec joba pasuje do co najmniej jednego joba istniejącego przebiegu, a każdy pasujący job ma `success`;
     - przy `trivy_gate` istnieje przebieg Images z co najmniej jednym jobem `push (…)`, każdy skan obrazu i manifestów jest przeczytany, a bramki są zielone;
     - przy `email_delays` pliki JUnit z `e2e-reports` dają opóźnienie dla każdego z `ALERTS`;
     - przy `complete_report` istnieją przebiegi CI i Images, a listy problemów 2 i 3 są puste.
   - `main` działa w tej kolejności:
     1. parsuje argumenty;
     2. gdy `<reports>/ci` istnieje bez `<reports>/ci/.report-artifacts`, wypisuje na stderr `refusing to replace <ścieżka>: not created by scripts/report.py (no .report-artifacts)` i zwraca 1 przed każdym wywołaniem `gh`;
     3. usuwa `<reports>/raport-testow.md` (`missing_ok=True`);
     4. woła `resolve_runs`; przy `GhError` albo `ReportError` wypisuje komunikat na stderr i zwraca 1;
     5. usuwa `<reports>/ci` (`shutil.rmtree`, gdy istnieje), tworzy go od nowa (`parents=True`) z plikiem `.report-artifacts` o treści `scripts/report.py\n` i woła `download`;
     6. woła `render` z problemami pobrań i `now or datetime.now(UTC)`, zapisuje plik w UTF-8 i wypisuje jego ścieżkę na stdout;
     7. przy problemach wypisuje na stderr `report incomplete: <n> problem(s), see section Problemy in <ścieżka>` i zwraca 1, a bez nich zwraca 0.
   - `build_parser()`:
     - `prog="scripts/report.py"`, opis `Raport testów z mapą kryteriów odbioru z artefaktów GitHub Actions (T31).`;
     - `--e2e-run`: `type=_run_id`, `default=os.environ.get("E2E_RUN") or None` (argparse konwertuje domyślny tekst tym samym typem), `metavar="ID"`, pomoc `przebieg workflow E2E (także zmienna E2E_RUN); domyślnie najnowszy zielony na main`;
     - `_run_id` akceptuje tylko `[1-9][0-9]*`, a w przeciwnym razie rzuca `argparse.ArgumentTypeError(f"expected a run ID (digits), got {value!r}")`;
     - `--reports`: `type=Path`, domyślnie `REPO_ROOT / "reports"`, `metavar="DIR"`, pomoc `artefakty w DIR/ci/, raport w DIR/raport-testow.md`.

     Złe opcje dają kod 2 (argparse).
   - Na końcu `if __name__ == "__main__": sys.exit(main())`.

   `CRITERIA` to dokładnie te wiersze; tekst kryterium idzie do tabeli bez zmian:

| key | title | claim | tests | jobs | links (opis → adres) | flagi |
|---|---|---|---|---|---|---|
| KO1 | Powtarzalny manifest | `` `make down && make up` od zera na dwóch maszynach + zielony e2e w CI (T04, T28) `` | `tests/e2e/`, `tests/observability/`, `tests/security/` | (e2e, `e2e`) | `` dwa przebiegi `make down && make up` od zera na maszynie R1 (T04) `` → `https://github.com/l3x1cn/secure-k8s-aiops/issues/4#issuecomment-6664569509`; `` świeży klaster `make down && make up` na drugiej maszynie (T18) `` → `https://github.com/l3x1cn/secure-k8s-aiops/pull/57#issuecomment-6795148936` | — |
| KO2 | Odmowa połączenia | `` test `intruder → orders` i przepływ `DROPPED (POLICY_DENIED)` w Hubble (T12, T26) `` | `tests/security/test_network_policies.py::test_intruder_to_orders_is_denied`, `tests/security/test_network_policies.py::test_hubble_shows_policy_denied_intruder_to_orders` | (e2e, `e2e`) | `` zrzut Hubble UI: intruder → orders `dropped` (T12) `` → `../docs/img/hubble-intruder-orders-dropped.png` | — |
| KO3 | Obserwowalność | `dashboardy Platforma, Bezpieczeństwo i AIOps; logi i zdarzenia w Loki (T16, T17, T22)` | `tests/observability/test_dashboards.py`, `tests/observability/test_logs.py`, `tests/observability/test_metrics.py` | (e2e, `e2e`) | `zrzut dashboardu Platforma` → `../docs/img/grafana-platforma.png`; `zrzut dashboardu Bezpieczeństwo` → `../docs/img/grafana-bezpieczenstwo.png`; `zrzut dashboardu AIOps` → `../docs/img/grafana-aiops.png`; `` logi i zdarzenia w Loki po `make down && make up` (T17) `` → `https://github.com/l3x1cn/secure-k8s-aiops/issues/17#issuecomment-7098293796` | — |
| KO4 | Alert | `` e-maile `PolicyDeniedConnections`, `AnomalyDetected` i `IncidentConfirmed` w Mailpit (T19, T24, T25, T27) `` | `tests/e2e/test_alert_flow.py::test_s1_sends_anomaly_detected_email`, `tests/e2e/test_alert_flow.py::test_intruder_scan_sends_policy_denied_email`, `tests/e2e/test_alert_flow.py::test_intruder_scan_sends_incident_confirmed_email` | (e2e, `e2e`) | — | `email_delays` |
| KO5 | Raport testów | `` `docs/raport-testow.md`: wyniki testów, skany Trivy, ewaluacja detekcji (T31) `` | `scripts/tests/test_report.py` | (ci, `unit`) | `Wyniki testów` → `#wyniki-testów`; `Skany Trivy` → `#skany-trivy`; `Ewaluacja detekcji` → `#ewaluacja-detekcji`; `` generator `scripts/report.py` `` → `../scripts/report.py` | `complete_report` |
| W1 | Ograniczenie uprawnień | `` konta usług bez tokenu API i bez bindingów; role zespołu tylko do odczytu, bez secrets i exec; PSA `restricted` i securityContext (T11, T13) `` | `tests/security/test_rbac.py::test_own_pods_have_no_service_account_token`, `tests/security/test_rbac.py::test_service_accounts_have_no_rbac_bindings`, `tests/security/test_rbac.py::test_permission_matrix`, `tests/security/test_rbac.py::test_team_roles_are_read_only`, `tests/security/test_pod_security.py` | (e2e, `e2e`) | `zrzut dashboardu Bezpieczeństwo: odmowy RBAC i Pod Security (403)` → `../docs/img/grafana-bezpieczenstwo.png` | — |
| W2 | Brak publicznych sekretów | `sekrety tworzone przy wdrożeniu; gitleaks na całej historii w CI i w pre-commit (T04, T06, T14)` | `tests/security/test_secrets.py` | (ci, `secrets`), (e2e, `e2e`) | `` testowy PR #45 z fałszywym kluczem AWS zablokowany przez job `secrets` `` → `https://github.com/l3x1cn/secure-k8s-aiops/pull/45`; `commit z fałszywym kluczem zablokowany przez pre-commit (T14)` → `https://github.com/l3x1cn/secure-k8s-aiops/issues/14#issuecomment-6787461751` | — |
| W3 | Skan obrazów | `` `trivy image --ignore-unfixed --severity CRITICAL,HIGH` przed publikacją; `trivy config deploy/` (T15) `` | — | (images, `push (*)`), (ci, `manifests`) | `` testowy PR #62 z `FROM python:3.8-slim` zablokowany przez bramkę Trivy `` → `https://github.com/l3x1cn/secure-k8s-aiops/pull/62` | `trivy_gate` |
| W4 | Test niedozwolonego połączenia | `` default-deny w shop, loadgen i aiops; odrzucenie widoczne w Hubble; alert `PolicyDeniedConnections` (T12, T19, T26, T27) `` | `tests/security/test_network_policies.py::test_namespace_has_default_deny`, `tests/security/test_network_policies.py::test_intruder_to_orders_is_denied`, `tests/security/test_network_policies.py::test_intruder_to_unlisted_pod_is_denied`, `tests/security/test_network_policies.py::test_hubble_shows_policy_denied_intruder_to_orders`, `tests/e2e/test_alert_flow.py::test_intruder_scan_sends_policy_denied_email` | (e2e, `e2e`) | `` test mutacyjny `tests/security/mutation_check.sh` dla `shop/default-deny` (T26) `` → `https://github.com/l3x1cn/secure-k8s-aiops/issues/26#issuecomment-7067155132`; `zrzut Hubble UI` → `../docs/img/hubble-intruder-orders-dropped.png` | — |

   `ROLES = ("R1 Platforma i lider techniczny", "R2 Bezpieczeństwo", "R3 Obserwowalność (SRE)", "R4 AI/ML")` (z `docs/karta-projektu.md:9-12`).

4. Szablon raportu. `<…>` to wartości; reguły zmiennych części są pod blokiem.

````markdown
# Raport testów

Raport z `make report` (`scripts/report.py`, T31): wyniki testów, skany Trivy i ewaluacja detekcji z artefaktów przebiegów GitHub Actions jednego commitu oraz mapa kryteriów odbioru na dowody. Tabelę „Przegląd” wypełniają recenzenci w kopii `docs/raport-testow.md`; resztę zmienia tylko generator.

- Commit: [`<sha[:7]>`](https://github.com/l3x1cn/secure-k8s-aiops/commit/<sha>).
- E2E: [przebieg <id>](<url>), <created> UTC, gałąź `<branch>`, zdarzenie `<event>`, próba <attempt>: `<conclusion>`.
- CI: [przebieg <id>](<url>), <created> UTC: `<conclusion>`.
- Images: [przebieg <id>](<url>), <created> UTC: `<conclusion>`.
- Wygenerowano: <now> UTC.
- Wynik: wszystkie kryteria spełnione, bez problemów.

## Kryteria odbioru

Pięć kryteriów odbioru z [karty projektu](../docs/karta-projektu.md#kryteria-odbioru--dowód) (KO1–KO5) i cztery wymogi bezpieczeństwa z [modelu zagrożeń](../docs/bezpieczenstwo.md#wymogi-bezpieczeństwa-mvp) (W1–W4). Kryterium jest spełnione, gdy każdy jego test ma co najmniej jeden wynik zaliczony i żadnego niezaliczonego, a każdy wskazany job ma `success`. W3 wymaga też zielonej bramki Trivy we wszystkich skanach, KO4 trzech zmierzonych opóźnień e-maili, a KO5 kompletu artefaktów raportu.

| Kryterium | Stan | Testy | Joby CI | Inne dowody |
|---|---|---|---|---|
| <key> <title>: <claim> | spełnione | [`<selektor>`](../<ścieżka>): zaliczone <p> z <t> | [<label> · <job>](<url joba>): `<conclusion>` | [<opis>](<adres>) |

## Wyniki testów

Testy jednostkowe (`make unit`) z artefaktu `unit-reports` joba `unit` w CI i testy na klastrze z artefaktu `e2e-reports` joba `e2e` (`junit-test-s1.xml` i `junit-test.xml`). Pakiet to katalog z testami jednostkowymi albo katalog w `tests/`.

| Pakiet | Job | Testy | Zaliczone | Niezaliczone | Błędy | Pominięte | Czas |
|---|---|---|---|---|---|---|---|
| `<pakiet>` | [<label> · <job>](<url joba>) | <t> | <p> | <f> | <e> | <s> | <czas> s |
| Razem | | <t> | <p> | <f> | <e> | <s> | <czas> s |

Niezaliczone i błędy:

- `<węzeł>` (<niezaliczony|błąd>): <cell(komunikat)>

Pominięte:

- `<węzeł>`: <cell(komunikat)>

## Skany Trivy

Bramka Trivy (`scripts/trivy.sh`, T15) w jobach `push (<obraz>)` przebiegu Images i w jobie `manifests` przebiegu CI blokuje znaleziska HIGH i CRITICAL. Obrazy skanuje się z `--ignore-unfixed`, więc liczby obejmują tylko podatności z dostępną poprawką; wyjątki z `.trivyignore` są już pominięte. Trivy <wersje>.

| Obraz | Skanowany obraz | System | CRITICAL | HIGH | MEDIUM | LOW | UNKNOWN | Sekrety | Bramka |
|---|---|---|---|---|---|---|---|---|---|
| <nazwa> | `<ArtifactName>` | <cell(Family Name)> | <n> | <n> | <n> | <n> | <n> | <n> | zielona |

| Manifesty | Pliki | CRITICAL | HIGH | MEDIUM | LOW | Bramka |
|---|---|---|---|---|---|---|
| `deploy/` | <pliki> | <n> | <n> | <n> | <n> | zielona |

Liczby manifestów to niezaliczone kontrole (status `FAIL`).

## Ewaluacja detekcji

Raport `aiops.evaluate` (T30) z kroku „Ewaluacja detekcji (T30)” przebiegu E2E: scenariusze S1, S3 i S7 z przerwą 4 min (`chaos/run.py --scenarios S1,S3,S7 --gap 4m`). Wynik nie jest bramką jakości: okno S7 kończy się po końcu przebiegu (`truncated_windows`), a alerty z testów mogą jeszcze trwać na starcie S1. Ewaluację S1–S7 w dwóch pełnych przebiegach opisuje [docs/detekcja.md](../docs/detekcja.md#ewaluacja-na-klastrze-t30).

<demote(detection-report.md)>

## Problemy

- <problem>

## Przegląd

Kryterium akceptacji T31: raport przeglądają wszystkie cztery role zespołu z [karty projektu](../docs/karta-projektu.md#zespół). Recenzent wpisuje osobę, datę i link do swojej recenzji albo komentarza w PR.

| Rola | Osoba | Data | Recenzja |
|---|---|---|---|
| R1 Platforma i lider techniczny | | | |
| R2 Bezpieczeństwo | | | |
| R3 Obserwowalność (SRE) | | | |
| R4 AI/ML | | | |
````

   Reguły zmiennych części:
   - **Format:** czas `%Y-%m-%d %H:%M` w UTC. Liczby z przecinkiem i jedną cyfrą po przecinku (`f"{x:.1f}".replace(".", ",")`): czas pakietu i opóźnienia e-maili.
   - **Nagłówek:** brak przebiegu CI albo Images daje `- CI: brak przebiegu `push` dla tego commitu.` (to samo dla Images). Przy problemach linia wyniku brzmi `- Wynik: niekompletny, problemy: <n> (sekcja [Problemy](#problemy)).`, a sekcja `## Problemy` istnieje tylko wtedy.
   - **Kolumna „Stan”:** `spełnione` albo `niespełnione`.
   - **Kolumna „Testy”** łączy selektory przez `; `. Link prowadzi do części selektora przed `::`. Stan selektora:
     - `zaliczone <p> z <t>` przy `p > 0` i `f = 0`, z dopiskiem `, pominięte <s>` przy `s > 0`;
     - `niezaliczone <f> z <t>` przy `f > 0`, gdzie `f` liczy błędy i niezaliczenia;
     - `pominięte <s> z <t>` przy samych pominięciach;
     - `brak wyniku` przy braku przypadków;
     - brak selektorów (W3) daje `—`.
   - **Kolumna „Joby CI”** łączy joby pasujące do wzorców przez `; ` jako `[<label> · <job>](<url>): `<conclusion>``. Brak przebiegu daje `<label> · <wzorzec>: brak przebiegu`, a brak pasującego joba `<label> · <wzorzec>: brak joba`.
   - **Kolumna „Inne dowody”:** najpierw nota wyliczona, potem linki `[<opis>](<adres>)`, wszystko złączone `; `. Puste pole to `—`. Noty:
     - KO4 (`email_delays`): `opóźnienia e-maili od pierwszego polecenia: AnomalyDetected <x> s; PolicyDeniedConnections <x> s; IncidentConfirmed <x> s`, z `—` w miejsce brakującej wartości (np. `IncidentConfirmed —`);
     - W3 (`trivy_gate`): `bramka Trivy zielona w <n> skanach ([Skany Trivy](#skany-trivy))`, gdzie `n` to liczba obrazów + 1. W przeciwnym razie `bramka Trivy czerwona albo bez wyników: <nazwy obrazów i deploy/> ([Skany Trivy](#skany-trivy))`.
   - **Tabela pakietów** jest posortowana po nazwie pakietu, a kolumna „Job” pochodzi z `JUNIT_FILES`. Pusta lista niezaliczonych albo pominiętych to `Brak.`.
   - **Skany Trivy:**
     - wiersze obrazów są posortowane alfabetycznie, a brak albo błąd pliku daje wiersz `| <nazwa> | — | — | … | brak wyników |`;
     - bez przebiegu Images zamiast tabeli obrazów jest zdanie `Brak przebiegu Images: brak skanów obrazów.`;
     - „Pliki” to liczba wyników z `Class == "config"`;
     - `<wersje>` to unikalne `Trivy.Version`, posortowane i złączone `, `.
   - **Ewaluacja detekcji:** brak pliku raportu daje zdanie `Brak raportu ewaluacji w artefakcie e2e-reports.` zamiast wklejki.

5. Kody wyjścia skryptu (docstring i README): 0 — raport bez problemów; 1 — błąd krytyczny bez raportu (obcy katalog `ci/`, brak przebiegu E2E, inny workflow, przebieg trwa, błąd `gh` przy wyborze przebiegów) albo raport z problemami; 2 — złe opcje albo zła wartość `E2E_RUN`.
6. `uv run --locked pytest scripts/tests -q` → `19 passed`; `make lint` → kod 0 (po `ruff format scripts`).

### Task 2: `make report` i JUnit testów jednostkowych w CI
**Commit:** ci: make report i artefakt unit-reports z JUnit testów jednostkowych (T31)

**Files:**
- Modify: `Makefile`
- Modify: `.github/workflows/ci.yml`
- Modify: `.github/workflows/images.yml`

1. `Makefile`: dopisz `report` na końcu listy `.PHONY`. Cel `unit` z komentarzem zastąp tym:

```make
# Testy jednostkowe bez klastra (job unit): testpaths w pyproject.toml. --locked: błąd, gdy uv.lock nie pasuje do pyproject.toml.
# Wynik JUnit w reports/junit-unit.xml (job unit wysyła go jako artefakt unit-reports do raportu testów, T31); stary znika przed przebiegiem.
unit:
	@mkdir -p reports && rm -f reports/junit-unit.xml
	uv run --locked pytest --junitxml=reports/junit-unit.xml
```

   Po celu `test` dodaj:

```make
# Raport testów (T31, scripts/report.py): przebieg E2E (domyślnie najnowszy zielony na main; E2E_RUN=<id> wybiera
# inny) i przebiegi CI oraz Images z pushu jego commitu. Artefakty trafiają do reports/ci/ (usuwany przed pobraniem,
# tylko gdy ma znacznik .report-artifacts), raport z mapą kryteriów odbioru do reports/raport-testow.md. Wymaga gh
# zalogowanego do GitHuba (gh auth login), nie wymaga klastra. E2E_RUN trafia do skryptu przez środowisko (make
# eksportuje zmienne z wiersza poleceń), nie przez tekst polecenia. Kod skryptu 1: brak przebiegu E2E, błąd gh albo
# raport z problemami (plik powstaje mimo to); 2: zła wartość E2E_RUN. Make zgłasza wtedy błąd receptury (kod 2).
report:
	uv run --locked python scripts/report.py
```

2. `.github/workflows/ci.yml`:
   - w nagłówku, po linii kończącej się na `…do GitHub code scanning; nie uruchamia kodu z repozytorium.`, dodaj linię `# Job unit wysyła wynik JUnit testów jednostkowych (reports/junit-unit.xml z make unit) jako artefakt unit-reports do raportu testów (T31, make report).`;
   - w jobie `unit`, po `- run: make unit`, dodaj krok (pin identyczny jak w jobie `manifests`):

```yaml
      # Także po czerwonych testach: JUnit trafia do raportu testów (T31, make report).
      # overwrite: ponowne uruchomienie nieudanego joba (Re-run failed jobs) nie może kończyć się 409 przez artefakt z poprzedniej próby.
      - if: ${{ !cancelled() }}
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        with:
          name: unit-reports
          path: reports/junit-unit.xml
          overwrite: true
```

3. `.github/workflows/images.yml`, w nagłówku pod linią `#   JSON i SARIF ze wszystkimi poziomami trafiają do artefaktu trivy-image-<nazwa> (reports/trivy/, raport testów T31).` dodaj linię `#   Raport testów (make report, scripts/report.py) bierze obrazy z nazw jobów push (<nazwa>) i czyta image-<nazwa>.json z tych artefaktów: zmiana nazwy joba albo artefaktu wymaga zmiany skryptu.`
4. Sprawdzenie zadania:
   - `make unit` → kod 0, a `grep -o 'classname="scripts.tests.test_report"' reports/junit-unit.xml | wc -l` → `19`;
   - `yq '.jobs.unit.steps[-1].with.name, .jobs.unit.steps[-1].with.path' .github/workflows/ci.yml` → `unit-reports`, `reports/junit-unit.xml`;
   - `make -n report E2E_RUN=123` → `uv run --locked python scripts/report.py` (bez wartości w poleceniu).

### Task 3: README i architektura: raport testów
**Commit:** docs: make report i raport testów w README i architekturze (T31)

**Files:**
- Modify: `README.md`
- Modify: `docs/architektura.md`

1. `README.md`: przed `## Wdrożenie w chmurze`, po ostatnim akapicie sekcji „E2E w CI”, wstaw:

````markdown
## Raport testów

`make report` (T31) składa raport testów z mapą kryteriów odbioru z artefaktów GitHub Actions jednego commitu i zapisuje go w `reports/raport-testow.md` (poza git). Klaster nie jest potrzebny. Potrzebny jest [GitHub CLI](https://cli.github.com/) zalogowany do GitHuba (`gh auth login`); `gh` nie należy do narzędzi z `mise.toml`.

```bash
make report                 # najnowszy zielony przebieg E2E na main
make report E2E_RUN=<id>    # wskazany przebieg E2E (liczba z adresu …/actions/runs/<id>)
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

Skrypt kończy się kodem 0, gdy wszystkie kryteria są spełnione. Kod 1 to obcy katalog `reports/ci/`, brak przebiegu E2E, przebieg, który jeszcze trwa, błąd `gh` albo raport z problemami. Kod 2 to zła wartość `E2E_RUN`. `make report` zgłasza wtedy błąd receptury. Raport z problemami też trafia do pliku, a sekcja „Problemy” podaje przyczyny: nieudane pobranie albo brak artefaktu, niezaliczony test, znalezisko HIGH albo CRITICAL lub przebieg bez `success`. GitHub trzyma artefakt `e2e-reports` 30 dni, a pozostałe 90 dni. Wersję końcową kopiuje się do `docs/raport-testow.md` i oznacza tagiem `v1.0`.
````

2. `docs/architektura.md`, sekcja „Obrazy”: po punkcie `- E2E (T28, …)` (linia 108) wstaw punkt:

```markdown
- Raport testów (T31, `make report`, `scripts/report.py`): przebieg workflow E2E (domyślnie najnowszy zielony na `main`, `make report E2E_RUN=<id>`) oraz najnowsze przebiegi CI i Images z pushu jego commitu (`gh run list --commit <sha> --event push`). Artefakty trafiają do `reports/ci/<artefakt>/`: `e2e-reports`, `unit-reports` (job `unit` w `ci.yml` wysyła `reports/junit-unit.xml` z `make unit`, także po czerwonych testach), `trivy-config` i `trivy-image-<nazwa>` dla każdego joba `push (<nazwa>)` w Images. Wynik: `reports/raport-testow.md`. Pakiet w tabeli pytest to część ścieżki pliku testów przed pierwszym katalogiem `tests`, a dla plików z `tests/<katalog>/` właśnie `tests/<katalog>`. Kryterium odbioru jest spełnione, gdy każdy jego test ma co najmniej jeden wynik zaliczony i żadnego niezaliczonego, a każdy wskazany job ma `success`. W3 wymaga też zielonej bramki Trivy (żadnego znaleziska HIGH ani CRITICAL w JSON z `scripts/trivy.sh`) w każdym skanie, KO4 trzech opóźnień `email_delay_seconds:<alert>`, a KO5 kompletu artefaktów. Każdy problem, także nieudane pobranie artefaktu, daje kod 1, ale raport i tak powstaje. Zmiana nazw jobów `push (<nazwa>)`, `unit`, `secrets`, `manifests` i `e2e`, artefaktów albo plików JUnit wymaga zmiany `scripts/report.py`.
```

3. `docs/architektura.md`, sekcja „Struktura repozytorium”:
   - w linii `Makefile` zamień `report (dalej)` na `report (T31)`;
   - w linii `scripts/` zamień `warmup.sh i diagnostics.sh (T28) i skrypty pomocnicze` na `warmup.sh i diagnostics.sh (T28), report.py z testami w tests/ (T31) i skrypty pomocnicze`;
   - w linii `docs/` zamień `karta, architektura, bezpieczeństwo, detekcja, runbook, demo` na `karta, architektura, bezpieczeństwo, detekcja, raport testów (T31), runbook, demo`.
4. `make lint` → kod 0.

## Critical files & anchors

- `.github/workflows/e2e.yml:99-107`: artefakt `e2e-reports` (cały `reports/` runnera). Generator czyta z niego `junit-test-s1.xml`, `junit-test.xml` i `runs/e2e/detection-report.md`.
- `.github/workflows/images.yml:113-197`: job `push (<nazwa>)` i artefakt `trivy-image-<nazwa>` z `image-<nazwa>.json`; z nazw jobów generator bierze listę obrazów.
- `scripts/trivy.sh:80-106`: reguła bramki (HIGH i CRITICAL, `--ignore-unfixed`, skaner sekretów), którą generator odtwarza na JSON.
- `aiops/src/aiops/evaluate.py:53-63`, `:147-224`: `_CELL_ESCAPES` do skopiowania i struktura nagłówków wklejanego raportu.
- `chaos/run.py:455-515`, `chaos/tests/test_run.py:16-22`: wzorzec `main(argv, *, zależności) -> int` i ładowania skryptu hosta w testach.

## Verification

Z korzenia repozytorium na gałęzi `t31-raport-testow` po Tasku 3, z zalogowanym `gh`.

1. `make lint` → kod 0.
2. `uv run --locked pytest scripts/tests -q` → `19 passed`. Testy pokrywają przypadki brzegowe:
   - pliki: brak pliku, niezaliczony test z `|` i nową linią w komunikacie, błąd zbierania;
   - selektory z parametrami i prefiksami; bramka z sekretem; czysty skan bez list; niepoprawny JSON Trivy;
   - przebiegi: przebieg z innej gałęzi, brak przebiegu CI, brak opóźnienia e-maila, nieudane pobranie po częściowym rozpakowaniu;
   - wywołanie: obcy katalog `ci/`, inny workflow, przebieg w toku, brak zielonego E2E, zła wartość `E2E_RUN`, usunięcie starego raportu, kotwice.
3. `make unit` → kod 0; `grep -o 'classname="scripts.tests.test_report"' reports/junit-unit.xml | wc -l` → `19`.
4. `yq '.jobs.unit.steps[-1].if, .jobs.unit.steps[-1].uses' .github/workflows/ci.yml` → `${{ !cancelled() }}` i `actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9`. `grep -c 'actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2' .github/workflows/ci.yml` → `2`.
5. Prawdziwe artefakty, czerwony przebieg na `main`, przez publiczny cel. Najpierw `gh run view 50754733161 -R l3x1cn/secure-k8s-aiops --json attempt,conclusion` (oczekiwane `attempt` 1 i `failure`), potem:

```bash
make report E2E_RUN=50754733161; echo "make: kod $?"
# stderr: report incomplete: … ; make: *** [Makefile:…: report] Error 1 ; make: kod 2
r=reports/raport-testow.md
grep -F 'E2E: [przebieg 50754733161]' "$r"                    # linia kończy się `failure`.
grep -c '| zielona |' "$r"                                    # 5 (cztery obrazy i deploy/)
grep -F '| W3 Skan obrazów' "$r" | grep -c '| spełnione |'    # 1
grep -F -e '- przebieg E2E 50754733161: failure' \
  -e '- pobranie artefaktu `unit-reports` z przebiegu CI 50754733043:' \
  -e '- brak pliku `unit-reports/junit-unit.xml`' \
  -e '- brak pliku `e2e-reports/junit-test.xml`' \
  -e '- brak pliku `e2e-reports/runs/e2e/detection-report.md`' \
  -e '- test niezaliczony: `tests/e2e/test_alert_flow.py::test_s1_sends_anomaly_detected_email`' "$r" | wc -l   # 6
ls -A reports/ci   # .report-artifacts e2e-reports trivy-config trivy-image-anomaly-detector trivy-image-fault-runner trivy-image-frontend trivy-image-orders
```

   Jeśli ktoś w międzyczasie powtórzył ten przebieg i ma on `success`, ostatni `grep -F … | wc -l` daje `2`: zostają tylko problemy `unit-reports`. Reszta bez zmian.
6. Linki raportu z kroku 5: każdy cel względny istnieje, każda kotwica ma nagłówek, a każdy link GitHuba wskazuje istniejący obiekt (komentarz, recenzję, job, przebieg, commit, issue/PR). To samo polecenie służy w krokach 4, 6 i 8 sekcji „Po scaleniu PR1” dla `docs/raport-testow.md`:

```bash
uv run --locked python - reports/raport-testow.md <<'PY'
import re
import subprocess
import sys
from pathlib import Path

REPO = "l3x1cn/secure-k8s-aiops"
BASE = f"https://github.com/{REPO}/"
doc = Path(sys.argv[1]).resolve()


def slugs(path: Path) -> set[str]:
    found = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        heading = re.match(r"#{1,6} (.+)", line)
        if heading:
            text = re.sub(r"[^\w\- ]", "", heading[1].strip().lower())
            found.add(text.replace(" ", "-"))
    return found


def api(path: str) -> bool:
    return subprocess.run(["gh", "api", path], capture_output=True).returncode == 0


bad = []
for target in sorted(set(re.findall(r"\]\(([^)\s]+)\)", doc.read_text(encoding="utf-8")))):
    url, _, anchor = target.partition("#")
    if url.startswith(BASE):
        rest = url.removeprefix(BASE)
        if anchor.startswith("issuecomment-"):
            ok = api(f"repos/{REPO}/issues/comments/{anchor.removeprefix('issuecomment-')}")
        elif anchor.startswith("pullrequestreview-"):
            number = rest.removeprefix("pull/")
            ok = api(f"repos/{REPO}/pulls/{number}/reviews/{anchor.removeprefix('pullrequestreview-')}")
        elif job := re.fullmatch(r"actions/runs/\d+/job/(\d+)", rest):
            ok = api(f"repos/{REPO}/actions/jobs/{job[1]}")
        elif run := re.fullmatch(r"actions/runs/(\d+)", rest):
            ok = api(f"repos/{REPO}/actions/runs/{run[1]}")
        elif commit := re.fullmatch(r"commit/([0-9a-f]{40})", rest):
            ok = api(f"repos/{REPO}/commits/{commit[1]}")
        elif number := re.fullmatch(r"(?:pull|issues)/(\d+)", rest):
            ok = api(f"repos/{REPO}/issues/{number[1]}")
        else:
            ok = False
    elif url.startswith("https://"):
        ok = subprocess.run(["curl", "-sfL", "-o", "/dev/null", url]).returncode == 0
    else:
        path = (doc.parent / url).resolve() if url else doc
        ok = path.exists() and (not anchor or anchor in slugs(path))
    if not ok:
        bad.append(target)
print("\n".join(bad) or "wszystkie linki działają")
sys.exit(1 if bad else 0)
PY
```

   Oczekiwane: `wszystkie linki działają`, kod 0.
7. Zła wartość przez make: `make report E2E_RUN='12;echo WSTRZYKNIECIE' 2>&1 | tee /dev/stderr | grep -cx WSTRZYKNIECIE` → `0`. Wyjście zawiera `expected a run ID (digits), got '12;echo WSTRZYKNIECIE'` i `Error 2`.
8. Wybór domyślny: `gh run list -R l3x1cn/secure-k8s-aiops --workflow e2e.yml --branch main --status success --limit 1 --json databaseId`.
   - `[]`: `make report; echo "make: kod $?"` → stderr `no successful E2E run on main` i `make: kod 2`, a `test -e reports/raport-testow.md || echo usunięty` → `usunięty`.
   - Niepusto: raport ma w linii `E2E:` ten przebieg.
9. Obcy katalog: `mkdir -p reports/ci-test/ci && touch reports/ci-test/ci/obcy.txt && uv run --locked python scripts/report.py --reports reports/ci-test; echo "kod $?"` → stderr `refusing to replace`, `kod 1`, plik `obcy.txt` istnieje; potem `rm -r reports/ci-test` (katalog utworzony w tym kroku).

## Po dostarczeniu (GitHub)

Wykonuje główny agent po Verification i po code review bez uwag CRITICAL/HIGH.

1. `git push -u origin t31-raport-testow`, potem PR do `main`: tytuł „T31 · Raport testów: make report i mapa kryteriów odbioru”, w treści `Część #31` (nie `Closes`). Opis podaje decyzje z sekcji Context i zapowiada PR2 z `docs/raport-testow.md`, przeglądem R1–R4 i tagiem `v1.0` po zielonym E2E na commicie tego PR. Dołącza wynik kroków 5–6 Verification.
2. Artefakt `unit-reports` przebiegu CI PR dla wypchniętego SHA:

```bash
sha=$(git rev-parse HEAD); id=
for _ in $(seq 40); do
  id=$(gh run list -R l3x1cn/secure-k8s-aiops --workflow ci.yml --commit "$sha" --event pull_request --limit 1 --json databaseId --jq '.[0].databaseId // empty')
  [ -n "$id" ] && break; sleep 15
done
echo "przebieg CI: ${id:-brak po 10 min}"   # brak → zatrzymaj się i sprawdź zakładkę Actions PR
gh run watch "$id" -R l3x1cn/secure-k8s-aiops --exit-status
d=$(mktemp -d)
gh run download "$id" -R l3x1cn/secure-k8s-aiops -n unit-reports -D "$d"
grep -o 'classname="scripts.tests.test_report"' "$d/junit-unit.xml" | wc -l   # 19
rm -rf "$d"
```

## Po scaleniu PR1: raport v1.0, przegląd i tag (właściciel z głównym agentem)

Poza delivery, bo wymaga przebiegów na `main` po scaleniu PR1 i recenzji ludzi. Zmienia tylko dokumentację. Zmienne: `y` to commit scalenia PR1, `run` to przebieg E2E raportu, `e` to jego `headSha` (commit dowodów), a `v` to commit scalenia PR2.

1. Commit i przebiegi z pushu, wyszukiwane po SHA z limitem czasu:

```bash
y=$(gh pr view <nr PR1> -R l3x1cn/secure-k8s-aiops --json mergeCommit --jq .mergeCommit.oid)
for wf in ci.yml images.yml e2e.yml; do
  id=
  for _ in $(seq 40); do
    id=$(gh run list -R l3x1cn/secure-k8s-aiops --workflow "$wf" --commit "$y" --event push --limit 1 --json databaseId --jq '.[0].databaseId // empty')
    [ -n "$id" ] && break; sleep 15
  done
  echo "$wf: ${id:-brak po 10 min}"   # brak → zatrzymaj się
  [ "$wf" = e2e.yml ] && run=$id
done
```

   Potem `gh run watch <id> -R l3x1cn/secure-k8s-aiops --exit-status` dla każdego z trzech przebiegów. `e=$y`.
2. E2E czerwony:
   - `gh run view "$run" -R l3x1cn/secure-k8s-aiops --log-failed | grep -F 'AnomalyDetected orders aktywny'` znajduje wiersz → ponów i zaczekaj na nową próbę. Najwyżej dwa ponowienia, czyli trzy próby:

```bash
before=$(gh run view "$run" -R l3x1cn/secure-k8s-aiops --json attempt --jq .attempt)
gh run rerun "$run" -R l3x1cn/secure-k8s-aiops
for _ in $(seq 40); do
  [ "$(gh run view "$run" -R l3x1cn/secure-k8s-aiops --json attempt --jq .attempt)" -gt "$before" ] && break; sleep 15
done
gh run watch "$run" -R l3x1cn/secure-k8s-aiops --exit-status
```

   - Inny błąd albo trzecia porażka → stop. Zgłoś właścicielowi komunikat i `diagnostics/` z artefaktu: to defekt T28, który wymaga osobnego planu debugowania. Testów, reguł, detektora ani `scripts/report.py` nie zmieniaj, żeby raport przeszedł.
3. `git fetch origin && git switch -c t31-raport-v1 origin/main`. `make report E2E_RUN=$run` → kod 0, a raport nie ma sekcji `## Problemy`. Kod różny od 0 przy zielonych przebiegach → stop i zgłoś właścicielowi listę problemów. Kryteriów nie luzuj.
4. Kontrola linków z kroku 6 Verification na `reports/raport-testow.md` → `wszystkie linki działają`.
5. Utwórz PR2:
   - `cp reports/raport-testow.md docs/raport-testow.md`;
   - w `docs/architektura.md`, sekcja „Struktura repozytorium”, w linii `docs/` zamień `detekcja, runbook, demo` na `detekcja, raport testów (T31), runbook, demo`;
   - w `README.md` pod linią `- Detekcja anomalii (metoda, próg, wyniki prototypu): [docs/detekcja.md](docs/detekcja.md)` dodaj `- Raport testów i mapa kryteriów odbioru (v1.0): [docs/raport-testow.md](docs/raport-testow.md)`;
   - w `docs/bezpieczenstwo.md`, sekcja „Przegląd”, zamień `Raport testów (T31) mapuje kryteria odbioru na testy z tej macierzy.` na `[Raport testów](raport-testow.md) (T31, tag v1.0) mapuje kryteria odbioru i wymogi W1–W4 na testy z tej macierzy i ich wyniki w CI.`;
   - commit `docs: raport testów v1.0 z mapą kryteriów odbioru (T31)`, push, PR „T31 · Raport testów v1.0” z `Część #31` (zamknięcie ręczne w kroku 9);
   - komentarz w #31: „Kryterium »Raport przejrzały 4 osoby«: przegląd według czterech ról R1–R4 (dwie osoby zespołu, każda za swoje dwie role), decyzja właściciela z 2026-12-29. Podpisy w tabeli »Przegląd« w `docs/raport-testow.md` (PR2).”
6. Przegląd i scalenie:
   - Każda osoba wpisuje w PR2 swoje dwa wiersze tabeli „Przegląd” w `docs/raport-testow.md`: osobę, datę `RRRR-MM-DD` i link do swojej recenzji (`…/pull/<nr>#pullrequestreview-<id>`) albo komentarza z podpisem (`…/pull/<nr>#issuecomment-<id>`). Wpisuje je commitem `docs: przegląd raportu testów <role> (T31)` albo przez autora PR na podstawie komentarza. Autor nie zatwierdza własnego PR, więc jego podpisem jest komentarz.
   - Po wypełnieniu czterech wierszy: kontrola linków z kroku 6 Verification na `docs/raport-testow.md` → `wszystkie linki działają`.
   - Zgodność kodu przed scaleniem: `git fetch origin && git diff --stat "$e" origin/main -- . ':!docs' ':!README.md'` → pusto. Diff niepusty (na `main` wszedł kod po `e`): nie scalaj PR2. Właściciel decyduje o nowym raporcie z E2E na nowszym commicie (kroki 1–6 z nowymi `run` i `e`).
   - Scalenie squashem.
7. Ponowna zgodność kodu przed tagiem:

```bash
v=$(gh pr view <nr PR2> -R l3x1cn/secure-k8s-aiops --json mergeCommit --jq .mergeCommit.oid)
git fetch origin && git diff --stat "$e" "$v" -- . ':!docs' ':!README.md'   # pusto
```

   Diff niepusty (na `main` wszedł kod po `e`): nie taguj. Właściciel decyduje o nowym raporcie z E2E na nowszym commicie (kroki 1–6 z nowymi `run` i `e`).
8. Tag i jego sprawdzenie:
   - `git tag -a v1.0 -m "v1.0: MVP; raport testów docs/raport-testow.md (T31)" "$v" && git push origin v1.0`;
   - `git ls-remote --tags origin v1.0` → jeden wiersz;
   - `gh api "repos/l3x1cn/secure-k8s-aiops/contents/docs/raport-testow.md?ref=v1.0" --jq .sha` = `git rev-parse v1.0:docs/raport-testow.md`;
   - `git switch --detach v1.0`, kontrola linków z kroku 6 Verification na `docs/raport-testow.md` → `wszystkie linki działają`, a potem `git switch -`.
9. Zamknięcie #31 przez `gh issue close 31 -R l3x1cn/secure-k8s-aiops --comment "<treść>"`. Treść zawiera:
   - link `https://github.com/l3x1cn/secure-k8s-aiops/blob/v1.0/docs/raport-testow.md`;
   - przebieg E2E `run` i jego commit `e`;
   - PR1 i PR2;
   - odhaczone oba kryteria akceptacji.

## Assumptions & contingencies

- Decyzje właściciela z 2026-12-29: dwa PR-y, istniejące zrzuty, przegląd według ról.
- Decyzje planu, które właściciel może zmienić przy akceptacji:
  - `gh` spoza `mise.toml`;
  - dowody z przebiegów CI i Images pushu commitu E2E;
  - mapowanie kryteriów na testy według `docs/bezpieczenstwo.md` (W1–W4) i karty (KO1–KO5);
  - KO1 uznaje za dwie maszyny R1 (#4) i drugą osobę zespołu (PR #57), a czysty runner E2E za „zielony e2e w CI”;
  - ścisły kod 1 przy każdym problemie.
- **`gh run download` z jedną nazwą `-n` zapisuje artefakt w podkatalogu `<-D>/<nazwa>/`, nie wprost w `-D`:** w `download` pobieraj do `directory` (bez dopisywania nazwy). Asercje przypadku 13 popraw na rzeczywistą ścieżkę. Układ `ci/<artefakt>/…` musi zostać.
- **Prawdziwy JSON Trivy albo JUnit z CI nie pasuje do opisanych pól** (krok 5 Verification daje `błąd odczytu`): popraw parser na podstawie pobranego pliku w `reports/ci/` i dodaj przypadek testowy z tym kształtem. Reguły bramki i kryteriów nie zmieniają się.
- **Artefakt `e2e-reports` wygasł (30 dni) przed krokiem 3 „Po scaleniu PR1”:** uruchom nowy przebieg na bieżącym HEAD `main` i ustal dla niego `run` i `e`:

```bash
start=$(date -u +%Y-%m-%dT%H:%M:%SZ)
gh workflow run e2e.yml -R l3x1cn/secure-k8s-aiops --ref main
for _ in $(seq 40); do
  run=$(gh run list -R l3x1cn/secure-k8s-aiops --workflow e2e.yml --event workflow_dispatch --branch main --limit 1 --json databaseId,createdAt --jq ".[] | select(.createdAt >= \"$start\") | .databaseId")
  [ -n "$run" ] && break; sleep 15
done
e=$(gh run view "$run" -R l3x1cn/secure-k8s-aiops --json headSha --jq .headSha)
```

  Dalej kroki 2–9 z tymi `run` i `e`. Skrypt sam bierze CI i Images z pushu `e`, a kontrole zgodności kodu w krokach 6–7 też używają `e`.
- **Przebieg 50754733161 został już powtórzony albo jego artefakt wygasł przed Verification:** użyj najnowszego czerwonego przebiegu E2E na `main` (`gh run list --workflow e2e.yml --branch main --status failure --limit 1`). Oczekiwania z kroku 5 dostosuj do jego kroku, który padł. Gdy czerwonego nie ma, krok 5 sprowadza się do problemów `unit-reports` dla zielonego przebiegu sprzed T31.

## Open review findings

Plan Review (openai-codex/gpt-6.2-sol, round 2 of 3) found no blockers. These concerns remain open and do not block approval: decide on them when you approve the plan. The plan-review plugin wrote this section; any later review of the plan replaces it.

- [concern] Task 1, krok 3 — walidacja artefaktów: Raport może zwrócić kod 0 mimo braku części wyników. Pusty, poprawny składniowo JUnit jednostek przejdzie odczyt, a do KO5 wystarczy jeden zaliczony test z pliku generatora. Pusty `detection-report.md` też przejdzie, podobnie jak JSON Trivy z poprawnym nagłówkiem, ale bez `Results`. Sam odczyt pliku nie dowodzi kompletności danych. Fix: Określić minimalną zawartość każdego artefaktu: wyniki w każdym oczekiwanym JUnit, nagłówek i wymagane sekcje raportu detekcji oraz rozróżnienie czystego skanu od niekompletnego JSON-u na podstawie rzeczywistych artefaktów Trivy. Dodać przypadki poprawnych składniowo, lecz niekompletnych plików.
- [concern] Task 1, krok 3 — ocena selektorów W1 i W4: Selektor parametryzowanej funkcji uznaje kryterium za spełnione po jednym zaliczeniu, nawet jeśli pozostałych wariantów brakuje lub wszystkie pominięto. Zielony test `test_namespace_has_default_deny[shop]` wystarczy więc do zadeklarowania ochrony także w `loadgen` i `aiops`. Zielona próbka testowa sama utrwala ten problem, umieszczając tylko wariant `[shop]`. Fix: Dla wymogów obejmujących kilka przestrzeni nazw lub wariantów wskazać wymagane przypadki i egzekwować ich zaliczenie. Dodać test, w którym brak jednego wymaganego wariantu daje `niespełnione`.
- [concern] Task 1, krok 3 — powiązanie JUnit z jobami: `JUNIT_FILES` zna job pochodzenia każdego pliku, ale ocena kryteriów ignoruje tę informację i szuka selektorów w połączonej puli wyników. Wynik znaleziony w artefakcie innego joba może zostać przedstawiony jako dowód z joba wskazanego w kryterium. Wspólny SHA nie dowodzi, który job wykonał test. Fix: Oceniać selektor wyłącznie na podstawie wyników z właściwego joba. Oba pliki JUnit z joba `e2e` nadal mogą tworzyć jedną pulę, więc nie trzeba przypisywać selektorów do pliku S1 ani do pliku pozostałych testów.
- [concern] Verification, krok 6; Po scaleniu PR1, kroki 6 i 8: Walidator sprawdza istnienie komentarza po jego ID, ale nie porównuje zwróconego `issue_url` z numerem issue lub PR w linku. Analogicznie, przy linku do joba ignoruje ID przebiegu zapisane w adresie. Może wypisać `wszystkie linki działają` dla adresu, który łączy istniejący obiekt z niewłaściwym rodzicem. Fix: Sprawdzać zgodność komentarza z numerem issue lub PR oraz zgodność `run_id` joba z adresem. Dla podpisów w tabeli „Przegląd” sprawdzić także, czy autor wskazanej recenzji lub komentarza jest podpisującym.
- [concern] Verification, krok 9: `mkdir -p reports/ci-test/ci` nie gwarantuje, że katalog jest nowy. Końcowe `rm -r reports/ci-test` może skasować wcześniejsze dane użytkownika, w tym dane niewidoczne w `git status`. Fix: Utworzyć unikalny katalog tymczasowy przez `mktemp -d` i usuwać wyłącznie ścieżkę zwróconą przez to polecenie.
- [concern] Assumptions & contingencies — wygasły artefakt `e2e-reports`: Ręczny dispatch odświeża tylko E2E. Jeśli artefakty CI i Images z pushu bieżącego HEAD również wygasły, generator wybierze stare przebiegi dla tego SHA i nie będzie mógł pobrać kompletu dowodów. Pętla nie potwierdza też, że znalazła przebieg uruchomiony tym konkretnym poleceniem, a nie równoległy dispatch. Fix: Przed dispatch sprawdzić dostępność wymaganych artefaktów CI i Images dla wybranego SHA. Po dispatch potwierdzić ID i SHA właściwego przebiegu oraz jawnie przerwać po przekroczeniu limitu. Jeśli komplet dowodów wygasł, ustalić sposób odtworzenia wszystkich trzech zestawów dla jednego commitu.
- [concern] Po scaleniu PR1, kroki 8–9; issue #31: Plan zamyka issue z komentarzem, ale nie aktualizuje listy akceptacji w treści #31. Nadal będzie tam widniał nieodhaczony wymóg czterech osób, chociaż raport udokumentuje dwie osoby pełniące cztery role. `docs/karta-projektu.md` wymaga odhaczenia kryteriów w issue. Fix: Zapisać zatwierdzoną zmianę na cztery role w samej liście kryteriów #31, a po sprawdzeniu tagu odhaczyć oba kryteria w treści issue i dopiero je zamknąć.
