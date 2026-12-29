Review scope: changes since e9d16d6 (8 files)

Findings: 3 (0 CRITICAL, 0 HIGH, 0 MEDIUM, 3 LOW)

# Code Review: T31 raport testów (`make report`)

Gałąź `t31-raport-testow`, zakres `e9d16d69ce22fae0cd69164adce210e9b220ea78..HEAD`, dostarczone z `docs/plans/2026-12-29-t31-raport-testow.md`. Zmiany: `scripts/report.py`, `scripts/tests/test_report.py`, `pyproject.toml`, `Makefile`, `.github/workflows/ci.yml`, `.github/workflows/images.yml`, `README.md`, `docs/architektura.md`.

Wynik: bez problemów bezpieczeństwa. Zostały trzy uwagi LOW (jedna jakościowa, jedna o kolejności kroków w `main`, jedna dokumentacyjna).

## Findings

### [LOW] MAINT-001: Wiersze tabel dopisują problemy do listy przekazanej z zewnątrz, więc liczba w nagłówku zależy od kolejności instrukcji w `render`
**Status:** ✅ Fixed (2026-12-29)

**ID:** MAINT-001
**Location:** `scripts/report.py:1055`
**Category:** Maintainability
**Effort:** easy

**Problem:**
`_case_rows` (`scripts/report.py:947`), `_scan_rows` (`:994`, `:1010`) i `_criterion_rows` (`:893`) dopisują do listy `problems` przekazanej jako argument. `_scan_rows` i `_criterion_rows` są generatorami, więc dopisują dopiero przy odczycie. `render` zachowuje kolejność problemów (4 → 5 → 6) i poprawną liczbę w nagłówku (`len(problems)`, `:1079`) tylko dlatego, że opakowuje oba w `list(...)` przed zbudowaniem `lines`. Zmiana, która wstawi `*_scan_rows(...)` wprost do listy `lines`, da nagłówek „wszystkie kryteria spełnione” nad sekcją `## Problemy`. Żaden test nie sprawdza kolejności listy problemów (jedyna asercja całej listy to `problems == []`, `scripts/tests/test_report.py:393`).

**Impact:**
Nagłówek raportu mógłby nie zgadzać się z kodem wyjścia przy nieuważnej refaktoryzacji. Dziś zachowanie jest poprawne.

**Remediation:**

```python
# Before
case_rows = _case_rows(runs, by_job, problems)
scan_rows = list(_scan_rows(runs.images is not None, images, config, problems))

# After
case_rows, test_problems = _case_rows(runs, by_job)
scan_rows, gate_problems = _scan_rows(runs.images is not None, images, config)
problems = [
    *run_problems,
    *download_problems,
    *file_problems,
    *test_problems,
    *gate_problems,
]
```

---

### [LOW] MAINT-002: Odmowa dla obcego `reports/ci/` zostawia stary `raport-testow.md`
**Status:** ✅ Fixed (2026-12-29)

**ID:** MAINT-002
**Location:** `scripts/report.py:1183`
**Category:** Maintainability
**Effort:** trivial

**Problem:**
`main` zwraca 1 dla katalogu `ci/` bez znacznika (`:1183-1188`) przed usunięciem starego raportu (`:1192`). Po nieudanym wywołaniu w `reports/` zostaje wczorajszy `raport-testow.md`, a plan zakłada, że wynik nieudanego wywołania nie udaje nowego (zasada z `scripts/trivy.sh:85-87`). Kolejność jest zgodna z planem (krok 2 przed 3), ale oba zabezpieczenia da się utrzymać: strażnik chroni `ci/`, a raport jest osobnym plikiem.

**Impact:**
Stary raport wygląda jak wynik bieżącego przebiegu, mimo kodu wyjścia 1.

**Remediation:**
Usunąć stary raport przed sprawdzeniem katalogu `ci/` (zmiana kolejności kroków 2 i 3 w `main`) i dodać asercję w `test_main_refuses_foreign_ci_directory`, że raport znika.

---

### [LOW] DOC-001: Drzewo repozytorium wymienia `raport testów (T31)` wśród bieżącej zawartości `docs/`, a plik powstaje w PR2
**Status:** ✅ Fixed (2026-12-29)

**Decision:** A — In docs/architektura.md line 534 change the docs/ comment from `# karta, architektura, bezpieczeństwo, detekcja, raport testów (T31), runbook, demo` to `# karta, architektura, bezpieczeństwo, detekcja, runbook, demo`, and in docs/plans/2026-12-29-t31-raport-testow.md, section „Po scaleniu PR1”, step 5, add a bullet right after the `cp reports/raport-testow.md docs/raport-testow.md` bullet (line 733): ``w `docs/architektura.md`, sekcja „Struktura repozytorium”, w linii `docs/` zamień `detekcja, runbook, demo` na `detekcja, raport testów (T31), runbook, demo`;`` [user, 2026-12-29]
**Verification-plan:** grep -n "└── docs/" docs/architektura.md → 534:└── docs/                  # karta, architektura, bezpieczeństwo, detekcja, runbook, demo; grep -rn "raport testów (T31), runbook" docs/architektura.md README.md → (empty); grep -n "detekcja, raport testów (T31), runbook, demo" docs/plans/2026-12-29-t31-raport-testow.md → one match at a line number above 733 inside step 5 of „Po scaleniu PR1” besides the existing Task 3 match at line 567 (soft)
**Decision-pin:** block=cfd7239a540ceaf67451e61da57391afb865a9bff81ea256ef164f8cc2bee18b | docs/architektura.md=d2facda70c8cfe6766f3e40bcd6e907867445171:edit | docs/plans/2026-12-29-t31-raport-testow.md=548dad67219ba362408bb4510144c7aa4683e5e5:edit
**Dispatch:** attempt 1 dispatched 2026-12-29
**Verification:** advisory — grep -n "└── docs/" docs/architektura.md; grep -rn "raport testów (T31), runbook" docs/architektura.md README.md; grep -n "detekcja, raport testów (T31), runbook, demo" docs/plans/2026-12-29-t31-raport-testow.md (soft)

**ID:** DOC-001
**Location:** `docs/architektura.md:534`
**Category:** Documentation
**Drift-class:** dead-reference
**Fix-policy:** needs-decision
**Effort:** trivial

**Problem:**
Komentarz do `docs/` w „Struktura repozytorium” wymienia `raport testów (T31)`, ale generator zapisuje `reports/raport-testow.md`, a kopię w `docs/` dodaje dopiero PR2 (README mówi: „Wersję końcową kopiuje się do `docs/raport-testow.md`”). Drzewo ma już tak wpisane `runbook` i `demo`, których też nie ma, więc to konwencja drzewa, nie nowy błąd; PR2 domyka ten wpis.

**Impact:**
Do scalenia PR2 czytelnik szuka pliku, którego nie ma.

**Remediation:**
Zostawić do PR2 (decyzja właściciela) albo oznaczyć wpis jako planowany, np. `raport testów (T31, v1.0)` po scaleniu PR2.

---

## Verification Summary

**Method:** Cross-domain correlation and adversarial review (Cross-Verifier + Challenger)

| Metric | Count |
|--------|-------|
| Findings verified | 1 |
| False positives removed | 0 |
| Severity adjustments | 0 |
| Cross-analysis findings | 0 |

### Checks
- secret scan: ran (gitleaks 8.30.1 `git` over the 4 commits in `e9d16d6..HEAD`, plus gitleaks `dir` over a copy of the changed files including the excluded review artifact, 9 files); no leaks found; trufflehog not installed
- SAST: ran (ruff 0.17.3 flake8-bandit `S` rules plus `B`/`BLE`, and grep patterns for eval/exec/pickle/yaml.load/shell=True/os.system, 2 files); unavailable (semgrep and bandit not installed)
- dependency scan: ran (trivy 0.76.0 `fs --scanners vuln`, with and without `--include-dev-deps`, on `uv.lock` using the cached DB dated 2026-12-05 since the update was skipped; `uv lock --check` passed; 2 files)
- linters: ran (ruff, 2 files)
- docs drift: ran

### Cross-Analysis (Security <-> Quality)
- Brak korelacji: jedyny zaakceptowany wpis dotyczy utrzymania `scripts/report.py`.

### Challenged Findings
- MAINT-001 potwierdzony przez Challengera (nagłówek jest dziś poprawny dzięki `list(...)`, ryzyko dotyczy przyszłych zmian).
- Reinstated po spot-checku Challengera: MAINT-002 (LOW, jakość) i DOC-001 (LOW, dokumentacja).

### Rejected by auditors (self-falsification)
- Wywołanie `subprocess` z niezaufanym wejściem (ruff S603) — lista argv bez powłoki; argumenty to stałe, zwalidowany ID przebiegu albo nazwy artefaktów bez separatorów ścieżki.
- Parsowanie XML bez defusedxml (S314) — expat 2.9 nie rozwiązuje zewnętrznych encji; pliki pochodzą tylko z przebiegów push na `main` albo dispatchu z uprawnieniem zapisu.
- Wstrzyknięcie Markdown przez identyfikatory testów, gałąź, `ArtifactName` i nazwy jobów — żadna granica zaufania nie jest przekroczona (producentami są workflowy repozytorium).
- `detection-report.md` wklejany bez zmian — zgodnie z planem; GitHub sanityzuje HTML.
- Niszczący `rmtree` katalogu `reports/ci` — odmowa dla symlinku i katalogu bez znacznika przed każdym wywołaniem `gh`.
- Path traversal przy rozpakowaniu artefaktów — stałe nazwy `-n`, `gh` 2.108.0 zawiera poprawkę CVE-2024-54132.
- Wstrzyknięcie komendy przez `E2E_RUN` — brak interpolacji w Makefile, walidacja `[1-9][0-9]*` także dla wartości domyślnej.
- Artefakt `unit-reports` z PR z forka — raport czyta tylko przebiegi `--event push`, a push w `ci.yml` obejmuje tylko `main`.
- Trzy CVE w `uv.lock` — poza zakresem, `uv.lock` nie zmieniony.
- Jeden moduł łączy I/O `gh`, parsowanie, renderowanie i CLI (SRP); `render` czyta pliki z dysku; flagi `Criterion`; kopia `_CELL_ESCAPES`; odtworzenie bramki Trivy z JSON; podwójne nazwy artefaktów; szeroki `try` w `main` — decyzje planu, brak wykazanego kosztu.
- README.md:261 wskazuje na przyszły `docs/raport-testow.md`; Makefile wymienia mniej przyczyn kodu 1 niż README; README „Wymagania” bez `gh`; backlog T31; karta i model zagrożeń opisują T31 jako przyszłe — opisują krok PR2 albo są prawdziwe dla tej zmiany.

### Doctrine-gap candidates
- Brak reguły, które pola z artefaktów trzeba escapować w generowanym Markdownie: węzły testów, `ArtifactName`, nazwy jobów, gałąź i stderr `gh` idą bez escapowania, bezpieczne tylko dlatego, że wszyscy producenci mają uprawnienie zapisu.
- Brak standardu napisanego przez właściciela (`CLAUDE.md`, `AGENTS.md`, `REVIEW.md`, `CONTRIBUTING`): konwencje projektu żyją w planach, `docs/architektura.md` i kodzie.
- Drzewo w `docs/architektura.md` miesza istniejące i planowane elementy bez oznaczenia.
- Kolumna statusu w `docs/backlog.md` nie jest aktualizowana dla scalonych zadań (T28–T30).

### Out of scope (scope check)
None
