# T29 · Przenośność: overlay cloud (issue #29)

## Context

Issue #29 (T29, R1 Platforma, Sprint 3, MVP; zależności T04 i T10 zamknięte). Cel: te same manifesty gotowe do zarządzanego Kubernetes. Zakres z issue:
- `deploy/overlays/cloud`: obrazy z GHCR (tag `sha-…`), frontend jako Service `LoadBalancer` bez NodePortów, `FAULTS_ENABLED=false`, PSA, RBAC i NetworkPolicy bez zmian;
- walidacja w CI: `kustomize build deploy/overlays/cloud | kubeconform -strict`;
- README, sekcja „Wdrożenie w chmurze”: tabela różnic local vs cloud i wymóg CNI egzekwującego NetworkPolicy.

Kryteria akceptacji: walidacja overlayu cloud jest zielona w CI; tabela różnic jest w README. Rzeczywiste wdrożenie w chmurze (klaster, CNI, kontroler LoadBalancera, stos obserwowalności, testy bezpieczeństwa w chmurze) to T33 (#33, rozszerzenie). T29 niczego nie wdraża.

### Decyzje właściciela (2026-12-12, odpowiedzi w planowaniu)

1. Overlay cloud wdraża wszystkie workloady z base, także intrudera i fault-runnera, a `/faults/*` zwraca 404. Polecenia S6 (`fault-runner spike`) i S7 (skan z intrudera) mają więc w chmurze swoje pody. Uruchomienie scenariuszy w chmurze należy do T33, bo `chaos/run.py` przed pierwszym scenariuszem sprawdza Grafanę pod stałym adresem `127.0.0.1:3000` (`chaos/run.py:37-38`, `500-504`). To odpowiedź na brak reguły zgłoszony w review T12 (`docs/reviews/2026-11-09-t12-networkpolicy.md:129`).
2. „Bez NodePortów” znaczy: w overlayu nie ma usługi `NodePort` ani pola `nodePort`, a frontend to jedyny `type: LoadBalancer`, z domyślnym przydziałem portów węzła. Bez `allocateLoadBalancerNodePorts: false`, bo domyślny LB w AKS, GKE i EKS potrzebuje portów węzła. Dostawcę, kontroler LoadBalancera oraz adres publiczny albo wewnętrzny wybiera i sprawdza T33.
3. `make manifests` sprawdza też kontrakt overlayu cloud (nowa funkcja `check_cloud` w `scripts/manifests.sh`), a brak overlayu cloud jest błędem. Kontrakt: po cofnięciu dwóch dozwolonych zmian (typ LoadBalancer usługi `shop/frontend`, obrazy projektu przypięte wpisami `images:`) wynik `kustomize build` overlayu jest identyczny z `deploy/base`.

### Ustalone fakty (sprawdzone 2026-12-12)

- `scripts/manifests.sh:73-90` buduje każdy `deploy/overlays/*/kustomization.yaml` → `kubeconform -strict` (Kubernetes 1.36.4 z `KIND_NODE_IMAGE`) → `check_rules` (promtool i `tests/rules`). Sam katalog z `kustomization.yaml` spełnia więc wymóg walidacji z issue. Job `manifests` (`.github/workflows/ci.yml:71-94`) jest wymaganą kontrolą rulesetu, uruchamia `make manifests` i `make trivy-config` (`trivy config deploy/`, każdy plik YAML w `deploy/`).
- `deploy/overlays/cloud/` ma tylko `.gitkeep`. `IMAGE_REPO := ghcr.io/l3x1cn/secure-k8s-aiops` jest w `Makefile:22`.
- W base wszystkie usługi (frontend, orders, anomaly-detector, mailpit, mailpit-ui) nie mają `type`, czyli są ClusterIP. Overlay local zmienia frontend i mailpit-ui na NodePort 30080 i 30825 patchami inline w `kustomization.yaml`. `deploy/base/orders/deployment.yaml:43-44` ma `FAULTS_ENABLED: "false"`, local zmienia je na `"true"` i dodaje `imagePullPolicy: IfNotPresent` wszystkim Deploymentom.
- `frontend-ingress` (`deploy/base/networkpolicies/shop.yaml:11-20`) wpuszcza dowolne źródło na 8080, więc ruch z LoadBalancera przechodzi bez zmian polityk.
- kustomize 5.8.3 (mise) z `newTag` i `digest` w jednym wpisie `images:` renderuje `nazwa:tag@digest` (`api/filters/imagetag/updater.go` w kustomize v5.8.0). Overlay z Task 1 zbudował 56 obiektów, wszystkie poprawne w `kubeconform -strict`. Różnice względem local: NodePorty dwóch usług, 4 obrazy, `imagePullPolicy` (7 Deploymentów) i `FAULTS_ENABLED`.
- GHCR: przebieg Images (zdarzenie `push`) na `main` dla `9141a11` (obecny `main`) zakończył się sukcesem. Dla czterech obrazów `sha-9141a11` tag wskazuje digest z Task 1, a indeks, manifest linux/amd64 i wszystkie bloby są dostępne bez logowania. Każdy indeks ma też atestację provenance. GHCR nie wydaje anonimowego tokenu dla pakietu prywatnego albo nieistniejącego (`DENIED`), a dla brakującego tagu w dostępnym pakiecie zwraca HTTP 404.
- Obrazy zewnętrzne w `deploy/` (curl, locust, mailpit) są już przypięte digestem.
- Listy obrazów z dopiskiem „zmieniaj razem”: `.github/workflows/images.yml:14`, `Makefile:131`, `docs/architektura.md:110` („w sześciu miejscach”).
- Model zagrożeń: R1, R2, R3, R4, R6, R8, R9 i R10 mają w kolumnie „Kiedy wracamy” T29 (`docs/bezpieczenstwo.md:111-120`). `docs/bezpieczenstwo.md:9` wymaga przeglądu modelu przy overlayu cloud, `docs/architektura.md:109` odkłada podpisaną atestację do T29, a `deploy/observability/values/alloy.yaml:117` odkłada ingress i TLS portu 12345 do T29.
- Odrzucenia w dashboardzie Bezpieczeństwo pochodzą z `hubble_drop_total`, a odpowiedzi 403 z metryk serwera API (`deploy/observability/dashboards/bezpieczenstwo.json:4`). `service:policy_drops:rate1m` ma zastępcze 0, gdy nie ma serii Hubble (`deploy/observability/recording-rules.yaml:135-136`).
- Na kopii `Makefile`, `scripts/`, `deploy/`, `platform/` i `tests/rules/` z pełną treścią z Task 1 sprawdzono: `make manifests` przechodzi. Overlay z samym `resources` daje 4 naruszenia z kroku 5 Task 1. Każda z 14 mutacji z kroku 7 kończy się błędem z oczekiwanym fragmentem. Bez `IMAGE_REPO` skrypt kończy się komunikatem `uruchamiaj przez make manifests`. `check_pins` z kroku 0 daje 0 dla wartości z Task 1, 2 dla brakującego tagu, 3 dla niedostępnego pakietu i 1 dla tagu wskazującego inny digest albo braku pliku z wpisami. Blok bash z sekcji README z Task 2 wypisał 4 poprawne linie.

### Stan docelowy

- `make manifests` wypisuje `== deploy/overlays/cloud (Kubernetes 1.36.4)`, `Kontrakt overlayu cloud zgodny (T29).` i na końcu `Wszystkie overlaye poprawne (2).`. Naruszenie kontraktu albo brak overlayu cloud kończą go błędem.
- README ma sekcję `## Wdrożenie w chmurze` z tabelą różnic, wymaganiami wobec klastra i działającą procedurą podbicia obrazów.
- Model zagrożeń i architektura opisują overlay cloud. Warunki powrotu, które wymagają działającego wdrożenia w chmurze, wskazują T33. Do modelu dochodzą wiersze macierzy dla `check_cloud` i ryzyko R11 (intruder w chmurze).

## Approach

Taski idą po kolei: README (Task 2) opisuje overlay i `check_cloud` z Task 1, a dokumenty z Task 3 odsyłają do sekcji README z Task 2. Wszystkie pliki to konfiguracja, skrypty i dokumentacja (jeden stack).

### Task 1: Overlay cloud z kontraktem w make manifests
**Commit:** feat(deploy): overlay cloud z obrazami GHCR po digeście, frontendem LoadBalancer i kontraktem w make manifests (T29)

**Files:**
- Create: `deploy/overlays/cloud/kustomization.yaml`
- Delete: `deploy/overlays/cloud/.gitkeep`
- Modify: `scripts/manifests.sh`
- Modify: `Makefile`
- Modify: `.github/workflows/images.yml`

Najpierw warunek wstępny i test (kontrakt), potem overlay. Polecenia uruchamiaj z korzenia repozytorium. `make` sam dodaje narzędzia z mise do PATH, a pozostałe polecenia potrzebują `export PATH="$(mise bin-paths | tr '\n' ':')$PATH"`.

0. Warunek wstępny: przypięte obrazy istnieją, tag wskazuje digest, a obraz linux/amd64 da się pobrać bez logowania (jak w klastrze bez `imagePullSecrets`; curl nie czyta `~/.docker/config.json`). Wczytaj funkcję i uruchom ją na wartościach z kroku 5:

```bash
set -o pipefail
# check_pins: stdin to linie "<obraz> <tag> <digest>". Bez poświadczeń (curl nie czyta ~/.docker/config.json):
# anonimowy token GHCR, tag wskazuje dokładnie ten digest, indeks ma linux/amd64, a manifest tej platformy
# i wszystkie jego bloby (config, warstwy) są dostępne. Kody: 0 — 4 zgodne obrazy; 2 — brak tagu (HTTP 404);
# 3 — pakiet niedostępny bez logowania (prywatny albo nie istnieje); 1 — każdy inny błąd, także tag wskazujący
# inny digest (możliwe nadpisanie tagu, ryzyko R6).
check_pins() {
  local name tag digest repo token status got manifest blobs blob n=0
  local index_type='application/vnd.oci.image.index.v1+json' manifest_type='application/vnd.oci.image.manifest.v1+json'
  while read -r name tag digest; do
    [ -n "$name" ] || continue
    repo=${name#ghcr.io/}
    token=$(curl -sS "https://ghcr.io/token?scope=repository:$repo:pull" | yq -p json '.token // ""') || return 1
    if [ -z "$token" ]; then
      echo "$name: pakiet niedostępny bez logowania (prywatny albo nie istnieje)." >&2
      return 3
    fi
    status=$(curl -sS -o /dev/null -w '%{http_code}' -I -H "Authorization: Bearer $token" -H "Accept: $index_type" \
      "https://ghcr.io/v2/$repo/manifests/$tag") || return 1
    if [ "$status" = 404 ]; then
      echo "$name: brak tagu $tag." >&2
      return 2
    fi
    got=$(curl -fsSI -H "Authorization: Bearer $token" -H "Accept: $index_type" "https://ghcr.io/v2/$repo/manifests/$tag" \
      | tr -d '\r' | awk 'tolower($1) == "docker-content-digest:" { print $2 }') || return 1
    if [ "$got" != "$digest" ]; then
      echo "$name:$tag wskazuje '$got', a nie $digest (możliwe nadpisanie tagu, ryzyko R6)." >&2
      return 1
    fi
    manifest=$(curl -fsS -H "Authorization: Bearer $token" -H "Accept: $index_type" "https://ghcr.io/v2/$repo/manifests/$digest" \
      | yq -p json '.manifests[] | select(.platform.os == "linux" and .platform.architecture == "amd64") | .digest') || return 1
    if [ -z "$manifest" ]; then
      echo "$name@$digest: indeks bez linux/amd64." >&2
      return 1
    fi
    blobs=$(curl -fsS -H "Authorization: Bearer $token" -H "Accept: $manifest_type" "https://ghcr.io/v2/$repo/manifests/$manifest" \
      | yq -p json '.config.digest, .layers[].digest') || return 1
    [ -n "$blobs" ] || return 1
    for blob in $blobs; do
      curl -fsSIL -o /dev/null -H "Authorization: Bearer $token" "https://ghcr.io/v2/$repo/blobs/$blob" \
        || { echo "$name: blob $blob niedostępny." >&2; return 1; }
    done
    echo "OK $name:$tag@$digest (linux/amd64 $manifest)"
    n=$((n + 1))
  done
  if [ "$n" -ne 4 ]; then
    echo "Sprawdzone obrazy: $n zamiast 4." >&2
    return 1
  fi
}
printf '%s\n' \
  'ghcr.io/l3x1cn/secure-k8s-aiops/frontend sha-9141a11 sha256:fe852d3d89cc52943ea114d2ca90eba4bc5a0256c6162497d915f5de798cdbd2' \
  'ghcr.io/l3x1cn/secure-k8s-aiops/orders sha-9141a11 sha256:7469302fcc1dd2f38246a67940d6fb47fbac75f61c3a6aba52a0ee30c8abcbe0' \
  'ghcr.io/l3x1cn/secure-k8s-aiops/fault-runner sha-9141a11 sha256:7fc1931276b1e62a963ea4db842f7c327a372a1f9c9a79febecb24678dadfedf' \
  'ghcr.io/l3x1cn/secure-k8s-aiops/anomaly-detector sha-9141a11 sha256:9ec8d06ba88e4064db4179c08e0a7217f9321bb043af241067205d0a6f4e30db' \
  | check_pins
```

   Oczekiwane: 4 linie `OK …` i kod 0. Inny kod:
   - 2 (brak tagu): weź najnowszy commit `main` z zielonym przebiegiem push: `gh run list --repo l3x1cn/secure-k8s-aiops --workflow images.yml --branch main --event push --status success --limit 1 --json headSha --jq '.[0].headSha[:7]'`. Dla każdej nazwy wyznacz digest: `docker buildx imagetools inspect ghcr.io/l3x1cn/secure-k8s-aiops/<nazwa>:sha-<7 znaków> --format '{{.Manifest.Digest}}'`. Powtórz `check_pins` na nowych wartościach i używaj ich zamiast `sha-9141a11` i digestów z kroku 5 wszędzie, także w oczekiwanych wynikach Verification.
   - 3 (pakiet niedostępny bez logowania): przerwij Task 1 i zgłoś właścicielowi repozytorium. Widoczność pakietu zmienia tylko on w UI (`docs/architektura.md:108`); inny tag tego samego pakietu tego nie naprawi.
   - 1 (inny błąd, w tym tag wskazujący inny digest): przerwij Task 1 i zgłoś komunikat; nie podmieniaj digestu.

1. `scripts/manifests.sh`, linie 2-8 (nagłówek do `promtool. Zgodny z bash 3.2 (macOS).` włącznie): zastąp tym tekstem. Linie 9-11 (`# Schematy: …`) zostają.

```bash
# Walidacja manifestów (T06): `kustomize build` każdego overlayu z deploy/overlays → `kubeconform -strict`,
# a spec każdego PrometheusRule z tego wyniku → `promtool check rules` (T19; yq wycina spec do osobnego pliku)
# i na tych plikach testy jednostkowe alertów z tests/rules → `promtool test rules` (T25). Overlay cloud jest
# obowiązkowy i musi spełniać kontrakt z T29 (funkcja check_cloud): od deploy/base różni się tylko typem LoadBalancer
# usługi shop/frontend i obrazami projektu przypiętymi wpisami images: (tag sha-<7 znaków> i digest).
# Uruchamiaj przez `make manifests` (to samo robi job manifests w CI); make podaje IMAGE_REPO z Makefile. Sprawdza
# wszystkie overlaye, czyli katalogi z kustomization.yaml (local, cloud; nowy overlay wchodzi automatycznie),
# i kończy się kodem 1, gdy któryś się nie buduje, ma zasób niezgodny ze schematem, nie ma żadnego PrometheusRule,
# któraś reguła nie przechodzi promtool albo overlay cloud nie istnieje lub łamie kontrakt. Zgodny z bash 3.2 (macOS).
```

   Po linii `cd "$(dirname "$0")/.."` (i jej pustej linii) wstaw, z pustą linią po nim:

```bash
# Repozytorium obrazów projektu (IMAGE_REPO z Makefile), po którym check_cloud rozpoznaje obrazy projektu.
: "${IMAGE_REPO:?uruchamiaj przez make manifests (IMAGE_REPO z Makefile)}"
```

2. `scripts/manifests.sh`: między końcem `check_rules` (linia 69, `}`) a `total=0` wstaw pustą linię i tę funkcję (dokładnie). Wzór `|| return 1` jak w `check_rules`, bo funkcja działa w warunku `elif`, gdzie `set -e` nie działa:

```bash
# Kontrakt overlayu cloud (T29; $1: overlay). Overlay wolno różnić się od deploy/base tylko dwiema zmianami:
# - Service shop/frontend ma type: LoadBalancer;
# - każdy obraz projektu (z $IMAGE_REPO) to <name>:<newTag>@<digest> z wpisu images: overlayu. Wpisów jest dokładnie
#   po jednym na każdy obraz projektu z deploy/base, każdy z newTag sha-<7 znaków> i digest sha256:<64 znaki>,
#   wszystkie z tym samym newTag. To spójność z jednym commitem main, nie dowód pochodzenia obrazu (ten da dopiero
#   podpisana atestacja, T33).
# Po cofnięciu tych zmian wynik kustomize build overlayu ma być identyczny z deploy/base, więc kontrakt obejmuje też
# brak NodePortów, FAULTS_ENABLED=false, workloady (także intruder i fault-runner) z ich kontami i tokenami, selektory
# i porty usług, namespace'y z PSA, RBAC i NetworkPolicy. Ponadto każdy obraz w wyniku ma digest.
# Wypisuje każde naruszenie i kończy się kodem 1, gdy jest choć jedno. Jak w check_rules: jawne `|| return 1`.
check_cloud() {
  local overlay=$1 kustomization=$1/kustomization.yaml out base rendered found pinned project normalized bad=0
  local revert='(load(strenv(KUSTOMIZATION)).images // [] | map({"key": .name + ":" + .newTag + "@" + .digest, "value": .name}) | from_entries) as $pins
    | (.. | select(tag == "!!map" and has("image")) | .image) |= ($pins[.] // .)
    | (select(.kind == "Service" and .metadata.namespace == "shop" and .metadata.name == "frontend" and .spec.type == "LoadBalancer") | .spec) |= del(.type)'
  out=$(kustomize build "$overlay") || return 1
  base=$(kustomize build deploy/base) || return 1

  found=$(printf '%s\n' "$out" | yq -N 'select(.kind == "Service" and .metadata.namespace == "shop" and .metadata.name == "frontend") | .spec.type // "ClusterIP"') || return 1
  if [ "$found" != LoadBalancer ]; then
    echo "Service shop/frontend ma typ '$found' zamiast LoadBalancer." >&2
    bad=1
  fi

  rendered=$(printf '%s\n' "$out" | yq -N '.. | select(tag == "!!map" and has("image")) | .image' | sort -u) || return 1
  found=$(printf '%s\n' "$rendered" | grep -v '@sha256:[0-9a-f]\{64\}$' || true)
  if [ -n "$found" ]; then
    echo "Obrazy bez digestu (obraz projektu potrzebuje wpisu images: w $kustomization, zewnętrzny digestu w swoim manifeście):" >&2
    printf '%s\n' "$found" | sed 's/^/  /' >&2
    bad=1
  fi

  pinned=$(yq -N '.images[].name' "$kustomization" | sort) || return 1
  project=$(printf '%s\n' "$base" | yq -N '.. | select(tag == "!!map" and has("image")) | .image' | awk -v prefix="$IMAGE_REPO/" 'index($0, prefix) == 1' | sort -u) || return 1
  if [ "$pinned" != "$project" ]; then
    echo "Wpisy images: to nie dokładnie po jednym wpisie na obraz projektu z deploy/base (< tylko w images:, > tylko w deploy/base):" >&2
    diff <(printf '%s\n' "$pinned") <(printf '%s\n' "$project") >&2 || true
    bad=1
  fi
  found=$(yq -N '.images[] | select(((.newTag // "") | test("^sha-[0-9a-f]{7}$") | not) or ((.digest // "") | test("^sha256:[0-9a-f]{64}$") | not)) | .name' "$kustomization") || return 1
  if [ -n "$found" ]; then
    echo "Wpisy images: bez newTag sha-<7 znaków> albo bez digest sha256:<64 znaki>:" >&2
    printf '%s\n' "$found" | sed 's/^/  /' >&2
    bad=1
  fi
  found=$(yq '[.images[].newTag] | unique | length' "$kustomization") || return 1
  if [ "$found" != 1 ]; then
    echo "Wpisy images: mają $found różnych newTag zamiast jednego (obrazy projektu z jednego commita main)." >&2
    bad=1
  fi

  normalized=$(printf '%s\n' "$out" | KUSTOMIZATION=$kustomization yq "$revert") || return 1
  base=$(printf '%s\n' "$base" | yq '.') || return 1
  if [ "$normalized" != "$base" ]; then
    echo "Overlay cloud różni się od deploy/base nie tylko typem shop/frontend i przypięciem obrazów projektu (diff base → cloud):" >&2
    diff <(printf '%s\n' "$base") <(printf '%s\n' "$normalized") >&2 || true
    bad=1
  fi

  [ "$bad" -eq 0 ] || return 1
  echo "Kontrakt overlayu cloud zgodny (T29)."
}
```

3. `scripts/manifests.sh`, pętla po overlayach i koniec skryptu:
   - po gałęzi `elif ! check_rules "$overlay"; then` (jej linia `failed=$((failed + 1))`, obecnie 88), a przed zamykającym `fi` pętli wstaw:

```bash
  elif [ "$overlay" = deploy/overlays/cloud ] && ! check_cloud "$overlay"; then
    echo "BŁĄD (kontrakt overlayu cloud): $overlay" >&2
    failed=$((failed + 1))
```

   - między `done` pętli a `if [ "$total" -eq 0 ]; then` wstaw (z pustą linią przed i po):

```bash
# Overlay cloud (T29) jest obowiązkowy: karta projektu wymaga w CI walidacji obu overlayów, local i cloud.
if [ ! -f deploy/overlays/cloud/kustomization.yaml ]; then
  echo "BŁĄD: brak deploy/overlays/cloud/kustomization.yaml (overlay cloud, T29)." >&2
  total=$((total + 1))
  failed=$((failed + 1))
fi
```

4. `Makefile`, linie 51-53 (druga linia komentarza celu `manifests`, `manifests:` i receptura `@bash scripts/manifests.sh`): zastąp tymi czterema liniami; linia receptury zaczyna się tabulatorem, jak obecnie:

```make
# PrometheusRule → promtool check rules; overlay cloud jest obowiązkowy i przechodzi też kontrakt z T29, który
# rozpoznaje obrazy projektu po IMAGE_REPO (scripts/manifests.sh).
manifests:
	@IMAGE_REPO='$(IMAGE_REPO)' bash scripts/manifests.sh
```

5. Test przed overlayem: usuń `deploy/overlays/cloud/.gitkeep`. Utwórz `deploy/overlays/cloud/kustomization.yaml` na razie tylko z komentarzem nagłówka z kroku 6 oraz liniami `apiVersion`, `kind` i `resources` (bez `images:` i `patches:`). Uruchom `make manifests`. Ma się zakończyć błędem (make: kod 2), a dla cloud mają być dokładnie te naruszenia: `Service shop/frontend ma typ 'ClusterIP' zamiast LoadBalancer.`; `Obrazy bez digestu …` z czterema obrazami `ghcr.io/l3x1cn/secure-k8s-aiops/{anomaly-detector,fault-runner,frontend,orders}` bez tagu; `Wpisy images: to nie dokładnie po jednym wpisie …` z diffem tych czterech obrazów; `Wpisy images: mają 0 różnych newTag …`. Potem `BŁĄD (kontrakt overlayu cloud): deploy/overlays/cloud` i `Błędne overlaye: 1 z 2.`. Overlay local przechodzi.

6. Uzupełnij `deploy/overlays/cloud/kustomization.yaml` do tej treści (dokładnie):

```yaml
# Overlay cloud (T29): te same manifesty co local, gotowe dla zarządzanego Kubernetes; nic go jeszcze nie wdraża
# (wdrożenie w chmurze to T33). Różnice wobec local:
# - obrazy projektu z GHCR, przypięte tagiem sha-<7 znaków> i digestem z jednego przebiegu workflow Images na main;
# - frontend jako Service LoadBalancer (port 8080) i żadnego NodePortu: Mailpit UI zostaje ClusterIP z base;
# - FAULTS_ENABLED=false z base, więc /faults/* zwraca 404 (ryzyko R9 w docs/bezpieczenstwo.md);
# - workloady (także intruder i fault-runner), namespace'y z PSA, RBAC i NetworkPolicy z base bez zmian,
#   więc klaster potrzebuje CNI egzekwującego NetworkPolicy.
# make manifests (job manifests w CI) waliduje go jak local, a funkcja check_cloud w scripts/manifests.sh pilnuje,
# że poza typem usługi frontend i obrazami projektu nic nie różni się od deploy/base.
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ../../base
# Tylko obrazy projektu (zewnętrzne są przypięte digestem w swoich manifestach), wszystkie z tego samego commita main
# z zielonym przebiegiem Images. Digest indeksu: docker buildx imagetools inspect <obraz>:sha-<7 znaków> --format '{{.Manifest.Digest}}'.
images:
  - name: ghcr.io/l3x1cn/secure-k8s-aiops/frontend
    newTag: sha-9141a11
    digest: sha256:fe852d3d89cc52943ea114d2ca90eba4bc5a0256c6162497d915f5de798cdbd2
  - name: ghcr.io/l3x1cn/secure-k8s-aiops/orders
    newTag: sha-9141a11
    digest: sha256:7469302fcc1dd2f38246a67940d6fb47fbac75f61c3a6aba52a0ee30c8abcbe0
  - name: ghcr.io/l3x1cn/secure-k8s-aiops/fault-runner
    newTag: sha-9141a11
    digest: sha256:7fc1931276b1e62a963ea4db842f7c327a372a1f9c9a79febecb24678dadfedf
  - name: ghcr.io/l3x1cn/secure-k8s-aiops/anomaly-detector
    newTag: sha-9141a11
    digest: sha256:9ec8d06ba88e4064db4179c08e0a7217f9321bb043af241067205d0a6f4e30db
patches:
  # Adres od kontrolera LoadBalancera dostawcy; polityka frontend-ingress (T12) wpuszcza dowolne źródło na porcie 8080.
  - patch: |-
      apiVersion: v1
      kind: Service
      metadata:
        name: frontend
        namespace: shop
      spec:
        type: LoadBalancer
```

   Patche tylko inline w `kustomization.yaml`, jak w local: `trivy config deploy/` skanuje każdy plik YAML w `deploy/`, więc osobny plik z częściowym manifestem nie wchodzi w grę. Nie dodawaj `allocateLoadBalancerNodePorts`, `externalTrafficPolicy`, adnotacji dostawcy, `imagePullPolicy` ani patcha `FAULTS_ENABLED`: `false` pochodzi z base, a kontrakt wymaga zgodności z base. `make manifests` kończy się teraz kodem 0. Dla cloud wypisuje `Summary: 56 resources found parsing stdin - Valid: 56, Invalid: 0, Errors: 0, Skipped: 0` i `Kontrakt overlayu cloud zgodny (T29).`, a na końcu `Wszystkie overlaye poprawne (2).`.

7. Mutacje kontraktu na kopiach w katalogu tymczasowym; drzewo robocze się nie zmienia. Zapisz skrypt poza repozytorium (np. `script=$(mktemp)`) i uruchom `bash "$script"` z korzenia repozytorium. Oczekiwane: 14 linii `OK: …`, `Mutacje z błędem: 0`, kod 0; `git status --short` jak przed uruchomieniem.

```bash
# Mutacje kontraktu overlayu cloud (T29). Uruchamiaj z korzenia repozytorium: bash <ten plik>.
# Każda mutacja zmienia kopię (Makefile, scripts, deploy, platform, tests/rules) w katalogu tymczasowym i uruchamia
# w niej make manifests; drzewo robocze się nie zmienia. Tylko yq -i, printf i sed -n (bez sed -i), jak na macOS.
set -u
export PATH="$(mise bin-paths | tr '\n' ':')$PATH"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
fails=0
project=ghcr.io/l3x1cn/secure-k8s-aiops

# Każda funkcja dostaje ścieżkę kopii deploy/overlays/cloud/kustomization.yaml; patches: to ostatni klucz pliku,
# więc printf >> dopisuje element tej listy.
m_lb_to_nodeport() { yq -i '.patches[0].patch |= sub("LoadBalancer"; "NodePort")' "$1"; }
m_lb_with_nodeport() { printf '%s\n' '  - patch: |-' '      apiVersion: v1' '      kind: Service' '      metadata:' '        name: frontend' '        namespace: shop' '      spec:' '        ports:' '          - name: http' '            port: 8080' '            nodePort: 30080' >>"$1"; }
m_mailpit_lb() { printf '%s\n' '  - patch: |-' '      apiVersion: v1' '      kind: Service' '      metadata:' '        name: mailpit-ui' '        namespace: monitoring' '      spec:' '        type: LoadBalancer' >>"$1"; }
m_frontend_backend() { printf '%s\n' '  - patch: |-' '      apiVersion: v1' '      kind: Service' '      metadata:' '        name: frontend' '        namespace: shop' '      spec:' '        ports:' '          - name: http' '            port: 8080' '            targetPort: 9090' >>"$1"; }
m_faults_on() { sed -n '52,65p' deploy/overlays/local/kustomization.yaml >>"$1"; }
m_no_intruder() { printf '%s\n' '  - patch: |-' '      $patch: delete' '      apiVersion: apps/v1' '      kind: Deployment' '      metadata:' '        name: intruder' '        namespace: intruder' >>"$1"; }
m_automount() { printf '%s\n' '  - patch: |-' '      apiVersion: apps/v1' '      kind: Deployment' '      metadata:' '        name: fault-runner' '        namespace: loadgen' '      spec:' '        template:' '          spec:' '            automountServiceAccountToken: true' >>"$1"; }
m_psa() { printf '%s\n' '  - patch: |-' '      apiVersion: v1' '      kind: Namespace' '      metadata:' '        name: shop' '        labels:' '          pod-security.kubernetes.io/enforce: baseline' >>"$1"; }
m_missing_entry() { yq -i "del(.images[] | select(.name == \"$project/anomaly-detector\"))" "$1"; }
m_mixed_tags() {
  local tag=sha-0000000
  [ "$(yq ".images[] | select(.name == \"$project/orders\") | .newTag" "$1")" = "$tag" ] && tag=sha-1111111
  yq -i "(.images[] | select(.name == \"$project/orders\") | .newTag) = \"$tag\"" "$1"
}
m_registry() { yq -i "(.images[] | select(.name == \"$project/orders\") | .newName) = \"docker.io/l3x1cn/orders\"" "$1"; }
m_external_image() { printf '%s\n' '  - patch: |-' '      apiVersion: apps/v1' '      kind: Deployment' '      metadata:' '        name: frontend' '        namespace: shop' '      spec:' '        template:' '          spec:' '            containers:' '              - name: frontend' '                image: docker.io/library/busybox:1.37.0@sha256:0000000000000000000000000000000000000000000000000000000000000000' >>"$1"; }
m_pinned_outside() { printf '%s\n' '  - patch: |-' '      apiVersion: apps/v1' '      kind: Deployment' '      metadata:' '        name: fault-runner' '        namespace: loadgen' '      spec:' '        template:' '          spec:' '            containers:' '              - name: fault-runner' "                image: $project/fault-runner-old@sha256:0000000000000000000000000000000000000000000000000000000000000000" >>"$1"; }
m_no_overlay() { rm "$1"; }

# mutate <funkcja> <fragment wyjścia make manifests, który musi się pojawić>
mutate() {
  local copy
  copy=$(mktemp -d "$work/m.XXXXXX")
  cp -R Makefile scripts deploy platform "$copy/"
  mkdir "$copy/tests" && cp -R tests/rules "$copy/tests/"
  "$1" "$copy/deploy/overlays/cloud/kustomization.yaml"
  if make -C "$copy" manifests >"$copy/out" 2>&1; then
    echo "BŁĄD: $1 przeszła make manifests"
    fails=$((fails + 1))
  elif grep -qF -- "$2" "$copy/out"; then
    echo "OK: $1"
  else
    echo "BŁĄD: $1 bez fragmentu: $2"
    cat "$copy/out"
    fails=$((fails + 1))
  fi
}

mutate m_lb_to_nodeport "Service shop/frontend ma typ 'NodePort' zamiast LoadBalancer."
mutate m_lb_with_nodeport "nodePort: 30080"
mutate m_mailpit_lb "type: LoadBalancer"
mutate m_frontend_backend "targetPort: 9090"
mutate m_faults_on 'value: "true"'
mutate m_no_intruder "curlimages/curl"
mutate m_automount "automountServiceAccountToken: true"
mutate m_psa "enforce: baseline"
mutate m_missing_entry "Obrazy bez digestu"
mutate m_mixed_tags "Wpisy images: mają 2 różnych newTag"
mutate m_registry "docker.io/l3x1cn/orders"
mutate m_external_image "docker.io/library/busybox"
mutate m_pinned_outside "fault-runner-old"
mutate m_no_overlay "BŁĄD: brak deploy/overlays/cloud/kustomization.yaml (overlay cloud, T29)."
echo "Mutacje z błędem: $fails"
[ "$fails" -eq 0 ]
```

8. Komentarze z listami obrazów (zastąp całe linie):
   - `Makefile:20` → `# Obrazy budowane w projekcie (w deploy/base bez tagu; overlay local ustawia :dev, a overlay cloud tag sha-<7 znaków> z digestem z GHCR).`
   - `Makefile:131` → `# Ta sama lista obrazów jest w matrixach jobów build, push i sarif w .github/workflows/images.yml, w deploy/overlays/local/kustomization.yaml (images:, newTag: dev) i w deploy/overlays/cloud/kustomization.yaml (images:, newTag i digest z GHCR): zmieniaj razem.`
   - `.github/workflows/images.yml:14` → `# Lista obrazów jest w matrixach jobów build, push i sarif, w celu images w Makefile, w deploy/overlays/local/kustomization.yaml (images:, newTag: dev) i w deploy/overlays/cloud/kustomization.yaml (images:, newTag i digest opublikowanego obrazu): zmieniaj razem.`

9. `make trivy-config` kończy się kodem 0 (`Bramka Trivy: deploy/ bez znalezisk HIGH i CRITICAL.`).

### Task 2: README, sekcja „Wdrożenie w chmurze”
**Commit:** docs: sekcja Wdrożenie w chmurze w README z tabelą różnic local i cloud (T29)

**Files:**
- Modify: `README.md`

Wstaw poniższą sekcję (treść między zewnętrznymi płotkami, dokładnie) bezpośrednio przed linią `## Jak pracujemy` (obecnie 193), z pustą linią przed nią i po niej. Pozostałych sekcji README nie zmieniaj.

````markdown
## Wdrożenie w chmurze

Overlay `deploy/overlays/cloud` (T29) to te same manifesty co overlay `local`, gotowe dla zarządzanego Kubernetes. `make manifests` (wymagany job `manifests` w CI) waliduje go tak samo jak `local`: `kubeconform -strict` ze schematami Kubernetes 1.36, `promtool` dla reguł i testów alertów. Do tego kontrakt overlayu (`check_cloud` w `scripts/manifests.sh`): poza typem LoadBalancer usługi frontend i obrazami projektu przypiętymi w `images:` wynik `kustomize build` musi być identyczny z `deploy/base`, a brak overlayu cloud jest błędem. Nic go jeszcze nie wdraża: klaster w chmurze, stos obserwowalności i jednorazowe wdrożenie to rozszerzenie T33.

| | `local` (kind) | `cloud` (zarządzany Kubernetes) |
|---|---|---|
| Obrazy projektu | `:dev` z `make images`, załadowane do węzłów kind, `imagePullPolicy: IfNotPresent` | z GHCR, `sha-<7 znaków>@sha256:<digest>` z jednego przebiegu workflow Images na `main`; pakiety są publiczne, więc bez `imagePullSecrets` |
| frontend | NodePort 30080: http://localhost:8080 (`extraPortMappings` tylko na `127.0.0.1`) | jedyny Service `LoadBalancer`, port 8080; adres nadaje kontroler LoadBalancera dostawcy (kolumna `EXTERNAL-IP` w `kubectl -n shop get service frontend`) |
| Mailpit UI | NodePort 30825: http://localhost:8025 | `ClusterIP`: `kubectl -n monitoring port-forward service/mailpit-ui 8025:8025` |
| Awarie `/faults/*` | włączone (`FAULTS_ENABLED=true`), scenariusze S1–S7 | wyłączone (`FAULTS_ENABLED=false` z `deploy/base`, odpowiedź 404): S1–S5 nie działają; pody fault-runner i intruder zostają dla S6 i S7, ale `chaos/run.py` wymaga Grafany pod `127.0.0.1:3000`, więc przebieg scenariuszy w chmurze należy do T33 |
| Workloady, namespace'y z PSA, RBAC, NetworkPolicy | z `deploy/base` | z `deploy/base` bez zmian, także intruder i fault-runner |
| CNI | Cilium z Hubble (`make cluster`) | dowolny CNI, który egzekwuje NetworkPolicy `networking.k8s.io/v1` dla ruchu przychodzącego i wychodzącego |
| Klaster, CRD, charty Helm, sekrety | `make up` | poza overlayem (T33) |

Wymagania wobec klastra:

- CNI egzekwujący NetworkPolicy, np. Cilium (jak w kind) albo Calico. Bez niego serwer API przyjmuje polityki z `deploy/base/networkpolicies`, ale nic ich nie egzekwuje: każdy pod łączy się z orders i z internetem, a testy odmowy z `tests/security/test_network_policies.py` nie przechodzą.
- Telemetria odrzuceń wymaga Cilium z metrykami Hubble. Bez Hubble polityki dalej działają (egzekwuje je CNI), ale alert `PolicyDeniedConnections` nie widzi odrzuceń: cecha ML `service:policy_drops:rate1m` ma wtedy zastępcze 0, a panele odrzuceń w dashboardzie Bezpieczeństwo nie mają danych. Panele odpowiedzi 403 serwera API nie potrzebują Hubble.
- Kontroler LoadBalancera (zwykle cloud controller manager dostawcy): bez niego `EXTERNAL-IP` frontendu zostaje `<pending>`. Adres publiczny albo wewnętrzny (adnotacje dostawcy) wybiera i sprawdza T33.
- DNS klastra w podach z etykietą `k8s-app: kube-dns` w kube-system: tylko do nich polityka `allow-dns` przepuszcza zapytania z shop, loadgen i aiops.
- CRD prometheus-operator (ServiceMonitor, PrometheusRule) przed `kubectl apply` overlayu; w kind instaluje je `make cluster`.
- Sekrety `orders-api-token`, `fault-token` i `grafana-admin` przed startem podów: `bash scripts/secrets.sh <kontekst kubectl>` po utworzeniu namespace'ów, jak `make secrets`.
- Węzły linux/amd64: obrazy projektu mają tylko tę platformę.
- Wartości chartów z `deploy/observability/values/` zakładają kind (m.in. Grafana na NodePort 30300, StorageClass `standard`); ich wersja dla chmury należy do T33.

Podbicie obrazów: poniższy blok (curl, yq z mise i Docker Buildx) bierze commit z najnowszego zielonego przebiegu workflow Images po pushu na `main` i wypisuje digest każdego obrazu. Wpisz ten tag jako `newTag`, a digesty jako `digest` we wszystkich czterech wpisach `images:` w `deploy/overlays/cloud/kustomization.yaml`, potem uruchom `make manifests`. Odrzuca on obraz bez digestu, brakujący albo nadmiarowy wpis i różne tagi.

```bash
sha=sha-$(curl -fsS 'https://api.github.com/repos/l3x1cn/secure-k8s-aiops/actions/workflows/images.yml/runs?branch=main&event=push&status=success&per_page=1' | yq -p json '.workflow_runs[0].head_sha' | cut -c1-7)
if [ "${#sha}" -ne 11 ]; then
  echo "Brak zielonego przebiegu Images po pushu na main." >&2
else
  for name in frontend orders fault-runner anomaly-detector; do
    echo "$name $sha $(docker buildx imagetools inspect "ghcr.io/l3x1cn/secure-k8s-aiops/$name:$sha" --format '{{.Manifest.Digest}}')"
  done
fi
```
````

Sprawdzenie (z korzenia, z narzędziami mise w PATH): `grep -c '^## Wdrożenie w chmurze$' README.md` → `1`, a linia sekcji jest przed `## Jak pracujemy`. Blok bash z sekcji działa:

```bash
awk '/^## Wdrożenie w chmurze$/,/^## Jak pracujemy$/' README.md | awk '/^```bash$/{f=1; next} /^```$/{f=0} f' | bash \
  | grep -cE '^(frontend|orders|fault-runner|anomaly-detector) sha-[0-9a-f]{7} sha256:[0-9a-f]{64}$'
```

→ `4`.

### Task 3: Model zagrożeń i architektura po overlayu cloud
**Commit:** docs: overlay cloud (T29) w architekturze i modelu zagrożeń; warunki powrotu do T33

**Files:**
- Modify: `docs/bezpieczenstwo.md`
- Modify: `docs/architektura.md`
- Modify: `deploy/observability/values/alloy.yaml`

Poprawki tekstowe; każdą linię zastępuj w całości podanym tekstem. Strażnik kontekstu kind w `tests/security/mutation_check.sh` (kandydat z review T26), podpisana atestacja, kontroler LoadBalancera i polityka dla portu Alloy 12345 nie wchodzą do T29: zmieniają się tylko warunki powrotu w dokumentach (T33). Linii `docs/bezpieczenstwo.md:3` (data stanu) i diagramu mermaid nie zmieniaj.

1. `docs/bezpieczenstwo.md:9` (punkt zaczynający się od `- Platforma działa na klastrze kind`) →
```text
- Platforma działa na klastrze kind na laptopie albo runnerze CI. Porty z hosta (`extraPortMappings`) słuchają tylko na `127.0.0.1`. Overlay `cloud` (T29) jest gotowy i walidowany w CI (`make manifests`), ale nic go jeszcze nie wdraża: wdrożenie w chmurze, z frontendem za LoadBalancerem dostawcy (adres publiczny albo wewnętrzny wybiera T33), to rozszerzenie T33. Ryzyka, które zmienia to wdrożenie, mają w „Ryzykach szczątkowych” warunek powrotu T33.
```

2. `docs/bezpieczenstwo.md`, macierz — wstaw cztery wiersze, każdy bezpośrednio pod wskazanym:
   - pod wierszem `| Z1 | wykrycie: alert \`PolicyDeniedConnections\` …` (obecnie 83):
```text
| Z1 | overlay `cloud` (T29) ma te same NetworkPolicy co `deploy/base` | T29 | wymagany job CI `manifests` (`make manifests`, `check_cloud` w `scripts/manifests.sh`: wynik `kustomize build` overlayu `cloud` po cofnięciu typu LoadBalancer frontendu i przypięcia obrazów projektu jest identyczny z `deploy/base`) | działa |
```
   - pod wierszem `| Z3 | PSA \`restricted\` …` (obecnie 89):
```text
| Z3 | overlay `cloud` (T29) ma te same namespace'y z etykietami PSA, konta usług bez tokenu API i role zespołu co `deploy/base` | T29 | wymagany job CI `manifests` (`check_cloud`: zgodność z `deploy/base` jak w wierszu Z1 overlayu `cloud`) | działa |
```
   - pod wierszem `| Z5 | publikacja tylko z \`main\` …` (obecnie 99):
```text
| Z5 | overlay `cloud` (T29) przypina każdy obraz digestem, a obrazy projektu biorą tylko z wpisów `images:` z jednym tagiem `sha-<7 znaków>`, więc nadpisany tag w GHCR nie zmienia wdrożenia. Wspólny tag to spójność z jednym commitem `main`, nie dowód pochodzenia: ten da podpisana atestacja (R6, T33) | T29 | wymagany job CI `manifests` (`check_cloud`: obraz bez digestu, wpisy `images:` inne niż po jednym na obraz projektu z `deploy/base`, wpis bez `sha-<7 znaków>` i digestu, różne `newTag` albo obraz spoza wpisów w miejscu obrazu projektu kończą `make manifests` błędem) | działa |
```
   - pod wierszem `| Z6 Nadużycie awarii | …` (obecnie 100):
```text
| Z6 | overlay `cloud` (T29) zostawia `FAULTS_ENABLED=false` z `base` | T29 | wymagany job CI `manifests` (`check_cloud`: zgodność z `deploy/base`, więc orders w overlayu `cloud` ma `FAULTS_ENABLED=false`) | działa |
```

3. `docs/bezpieczenstwo.md`, „Ryzyka szczątkowe” (obecnie 111-120):
   - R1: w ostatniej komórce zamień początek `overlay \`cloud\` (T29): ingress NetworkPolicy` na `wdrożenie w chmurze (T33): ingress NetworkPolicy`; reszta wiersza bez zmian.
   - R2: ostatnia komórka `overlay \`cloud\` (T29)` → `wdrożenie w chmurze (T33)`.
   - R3, R4 i R10: ostatnia komórka `T29` → `wdrożenie w chmurze (T33)`.
   - R6 (cały wiersz) →
```text
| R6 | Tag `sha-<7 znaków>` w GHCR jest mutowalny i niepodpisany. Osoba z uprawnieniem zapisu albo skradziony PAT może go nadpisać bez review ([Obrazy](architektura.md#obrazy)). Overlay `cloud` (T29) przypina digest, więc nadpisany tag go nie zmienia, ale digest wpisany przy podbiciu sprawdza tylko review: nic nie weryfikuje, że obraz zbudował workflow z `main`. | Lokalnie wdrażamy obrazy `:dev` zbudowane z drzewa roboczego, nie z GHCR, a overlayu `cloud` nic jeszcze nie wdraża. | wdrożenie w chmurze (T33): podpisana atestacja (`actions/attest-build-provenance`) i `gh attestation verify` przed wdrożeniem |
```
   - R8 (cały wiersz) →
```text
| R8 | Publiczny frontend nie ma uwierzytelnienia ani limitu żądań. W overlayu `cloud` (T29) to Service `LoadBalancer`; czy adres jest publiczny, zależy od dostawcy i jego adnotacji. Skok ruchu (S6) widzi tylko ML. | To demo sklepu. Orders ogranicza magazyn (`MAX_ORDERS`), więc ruch nie zjada pamięci bez końca. | wdrożenie w chmurze (T33): wybór adresu publicznego albo wewnętrznego i limit żądań przed LoadBalancerem |
```
   - R9 (cały wiersz) →
```text
| R9 | Overlay `local` włącza `/faults/*`. Kto ma `fault-token` albo `exec` w podzie fault-runner, może wywołać awarię orders. | Awarie są potrzebne do uczenia i ewaluacji. Role zespołu nie mają `pods/exec`, więc `exec` ma tylko administrator klastra. Overlay `cloud` (T29) zostawia `FAULTS_ENABLED=false` z base, więc `/faults/*` zwraca tam 404; pilnuje tego `check_cloud` w `make manifests`. | gdy awarie miałyby działać poza overlayem `local` |
```
   - pod R10 nowy wiersz:
```text
| R11 | Overlay `cloud` (T29) wdraża te same workloady co `local`, także intrudera (`curlimages/curl` w namespace intruder bez NetworkPolicy) i fault-runnera. W chmurze intruder to gotowe narzędzie do skanowania sieci klastra i połączeń z internetem dla każdego, kto ma `exec` w jego podzie. | Pody intruder i fault-runner są potrzebne, żeby w chmurze dało się uruchomić scenariusze S6 i S7 (sam przebieg, z Grafaną dla `chaos/run.py`, należy do T33); `/faults/*` zwraca tam 404 (`FAULTS_ENABLED=false`). Żaden z nich nie ma uprawnień RBAC ani tokenu API (pilnuje tego `check_cloud`), a role zespołu z `deploy/base/rbac` nie mają `pods/exec`. Kto ma `exec` w klastrze dostawcy, zależy od jego IAM, którego repozytorium nie opisuje. | wdrożenie w chmurze (T33), przed `kubectl apply` overlayu: przegląd, kto ma `pods/exec` w intruder i loadgen, i zasięgu sieciowego intrudera w tym klastrze |
```

4. `docs/architektura.md`:
   - linia 100 (zaczyna się od `  - komplet obrazów commita istnieje`) →
```text
  - komplet obrazów commita istnieje, gdy wszystkie joby `push` jego przebiegu są zielone. Overlay `cloud` (T29) przypina `sha-<7 znaków>@sha256:<digest>` z jednego przebiegu `main` (`newTag` i `digest` każdego wpisu `images:` w `deploy/overlays/cloud/kustomization.yaml`; digest indeksu OCI z obrazem linux/amd64 i atestacją provenance), więc digest przechodzi review, jak digesty chartów Helm. `make manifests` odrzuca w tym overlayu obraz bez digestu, brakujący albo nadmiarowy wpis `images:` względem obrazów projektu z `deploy/base`, różne tagi i każdą inną różnicę względem `deploy/base` poza typem LoadBalancer frontendu, a podbicie opisuje README („Wdrożenie w chmurze”);
```
   - linia 109: ostatnie zdanie `Dlatego wdrożenie ma używać digestu, nie samego tagu; podpisaną atestację (\`actions/attest-build-provenance\` z weryfikacją \`gh attestation verify\`) rozważymy, gdy deploy z GHCR stanie się realny (T29).` zastąp zdaniem:
```text
Dlatego overlay `cloud` (T29) przypina digest, nie sam tag; podpisaną atestację (`actions/attest-build-provenance` z weryfikacją `gh attestation verify`) rozważymy przy pierwszym wdrożeniu w chmurze (T33).
```
   - linia 110: pierwsze zdanie (`- Nowy obraz dopisuje się w sześciu miejscach: … i tabela powyżej.`) zastąp tekstem poniżej; zdania od `Końcowy etap jego Dockerfile'a` do końca linii zostają:
```text
- Nowy obraz dopisuje się w siedmiu miejscach: matrixy jobów `build`, `push` i `sarif` w `images.yml`, cel `images` w `Makefile`, lista `images:` (`newTag: dev`) w `deploy/overlays/local/kustomization.yaml`, lista `images:` (`newTag` i `digest`) w `deploy/overlays/cloud/kustomization.yaml` i tabela powyżej. Overlay `cloud` przypina tylko obrazy opublikowane w GHCR, a `make manifests` wymaga w nim wpisu z digestem dla każdego obrazu projektu z `deploy/base`, więc nowy obraz wchodzi dwoma PR-ami: pierwszy dodaje Dockerfile, matrixy, cel `images` i wiersz tabeli, a po jego scaleniu i zielonym przebiegu Images na `main` drugi dodaje Deployment w `deploy/base`, wpisy `images:` w obu overlayach i podbija wszystkie wpisy overlayu `cloud` do tego commita.
```
   - linia 178 (`Nie ma kontrolera Ingress …`): dopisz na końcu linii zdanie ` Overlay \`cloud\` (T29) nie ma NodePortów: frontend jest tam jedynym Service \`LoadBalancer\` (port 8080, adres od kontrolera LoadBalancera dostawcy), a Mailpit UI zostaje \`ClusterIP\` (README, „Wdrożenie w chmurze”).`
   - linia 195 (pierwszy wiersz tablicy przepływów) →
```text
| dowolne | shop/frontend | 8080 | publiczna usługa (NodePort w `local`, LoadBalancer w `cloud`, Locust, fault-runner, intruder) |
```
   - linia 208: po zdaniu `… a jego ruch do orders odrzuca polityka \`orders-ingress\`.` wstaw zdanie ` Overlay \`cloud\` (T29) też go wdraża, żeby scenariusz S7 miał pod także w chmurze (ryzyko szczątkowe R11 w [modelu zagrożeń](bezpieczenstwo.md#ryzyka-szczątkowe)).`

5. `deploy/observability/values/alloy.yaml:117`: końcówkę `ingress/TLS w T29.` zastąp `ingress/TLS przy wdrożeniu w chmurze (T33).`

Sprawdzenie: `grep -nE '\|[^|]*T29[^|]*\|$' docs/bezpieczenstwo.md` nic nie wypisuje (przed zmianą trafia w R1, R2, R3, R4, R6, R8, R9 i R10: ostatnia komórka z T29). `grep -c '^| R11 |' docs/bezpieczenstwo.md` → `1`. `make trivy-config` kończy się kodem 0 (zmiana w `deploy/`).

## Critical files & anchors

- `scripts/manifests.sh`: `check_rules` (42-69) to wzór funkcji wołanej w warunku (`|| return 1`); w pętli (73-90) dochodzi `elif` dla `deploy/overlays/cloud`, a po pętli kontrola obecności overlayu cloud.
- `Makefile`: `IMAGE_REPO` (22) i cel `manifests` (50-53), który przekazuje go skryptowi.
- `deploy/overlays/local/kustomization.yaml`: wzór patchy inline i listy `images:`; patch `FAULTS_ENABLED` (52-65) to treść mutacji `m_faults_on`.
- `docs/bezpieczenstwo.md`: macierz (78-105) i „Ryzyka szczątkowe” (109-120), które zmienia Task 3.
- `README.md`: punkt wstawienia przed `## Jak pracujemy` (193).

## Verification

Z korzenia repozytorium, po Task 3. `make` sam bierze narzędzia z mise; pozostałe polecenia po `export PATH="$(mise bin-paths | tr '\n' ':')$PATH"`. `make manifests` i punkty 4, 5 i 9 potrzebują sieci (schematy kubeconform, GHCR, API GitHuba).

1. `make manifests` → kod 0. Dla cloud wypisuje `== deploy/overlays/cloud (Kubernetes 1.36.4)`, `Summary: 56 resources found parsing stdin - Valid: 56, Invalid: 0, Errors: 0, Skipped: 0` i `Kontrakt overlayu cloud zgodny (T29).`. Ostatnia linia to `Wszystkie overlaye poprawne (2).`.
2. Wyrenderowane obrazy: `kustomize build deploy/overlays/cloud | yq -N '.. | select(tag == "!!map" and has("image")) | .image' | sort -u` → dokładnie 7 linii: mailpit, curl i locust z digestem oraz `ghcr.io/l3x1cn/secure-k8s-aiops/{anomaly-detector,fault-runner,frontend,orders}:sha-9141a11@sha256:<digest z Task 1>`.
3. Różnice z local: `diff <(kustomize build deploy/overlays/local) <(kustomize build deploy/overlays/cloud)` pokazuje tylko: `nodePort: 30825` i `type: NodePort` (mailpit-ui, usunięte), `nodePort: 30080` i `type: NodePort` → `type: LoadBalancer` (frontend), 4 linie `image:`, 7 usuniętych `imagePullPolicy: IfNotPresent` i `FAULTS_ENABLED` `"true"` → `"false"`.
4. Kontrakt działa: skrypt mutacji z Task 1, krok 7, zapisany poza repozytorium i uruchomiony z korzenia (`bash "$script"`) → 14 linii `OK: …`, `Mutacje z błędem: 0`, kod 0; `git status --short` taki sam przed i po.
5. Przypięte obrazy: wczytaj `check_pins` z Task 1, krok 0, i uruchom `set -o pipefail; yq '.images[] | .name + " " + .newTag + " " + .digest' deploy/overlays/cloud/kustomization.yaml | check_pins` → 4 linie `OK ghcr.io/l3x1cn/secure-k8s-aiops/<nazwa>:sha-9141a11@sha256:… (linux/amd64 …)` i kod 0.
6. `make trivy-config` → kod 0, `Bramka Trivy: deploy/ bez znalezisk HIGH i CRITICAL.`
7. `uv run --locked pytest tests/security/test_secrets.py` → `3 passed`; `test_overlays_render_no_secret_values` buduje teraz oba overlaye.
8. `make lint` i `make gitleaks` → kod 0.
9. README: `grep -n '^## Wdrożenie w chmurze$\|^## Jak pracujemy$' README.md` → dwie linie, „Wdrożenie w chmurze” pierwsza; tabela ma 7 wierszy danych; blok bash z sekcji uruchomiony poleceniem ze sprawdzenia Task 2 daje `4`.
10. Kryterium akceptacji 1: w PR z `Closes #29` wymagany job `manifests` jest zielony, a jego log zawiera `== deploy/overlays/cloud (Kubernetes 1.36.4)`, `Kontrakt overlayu cloud zgodny (T29).` i `Wszystkie overlaye poprawne (2).`.

## Assumptions & contingencies

- Przypięty commit `9141a11` może być starszy niż `main` w chwili scalenia. Tak ma być: digest przechodzi review, a podbicie opisuje README. Brakujący tag, prywatny pakiet i tag wskazujący inny digest wykrywa Task 1, krok 0, który mówi też, co wtedy zrobić.

## Open review findings

Plan Review (openai-codex/gpt-6.2-sol, round 3 of 3) found no blockers. These concerns remain open and do not block approval: decide on them when you approve the plan. The plan-review plugin wrote this section; any later review of the plan replaces it.

- [concern] Task 1, krok 7 — skrypt mutacji: Skrypt nie sprawdza wyniku `mktemp -d`, `cp` ani przygotowania kopii. Jeśli utworzenie katalogu mutacji się nie powiedzie, puste `$copy` zamienia cel kopiowania w `/`, a ścieżkę mutacji w `/deploy/overlays/cloud/kustomization.yaml`. Skrypt nie gwarantuje wtedy, że działa tylko na kopii. Fix: Przerwij po każdym błędzie tworzenia katalogu, kopiowania lub nakładania mutacji. Przed zapisem sprawdź, że katalog mutacji istnieje pod `$work`. Dla mutacji istniejącego overlayu wymagaj także komunikatu błędu `check_cloud`, nie tylko dowolnego niezerowego wyniku i fragmentu tekstu.
- [concern] Task 1, krok 2 i Task 3 — Z6, R9, R11: `check_cloud` porównuje overlay z bieżącym `deploy/base`, a dokumentacja przypisuje mu gwarancje niezależne od base. Zmiana `FAULTS_ENABLED` na `"true"` w `deploy/base/orders/deployment.yaml` albo włączenie automountu tokenu w base zmieni oba rendery tak samo i przejdzie kontrakt. Mutacje wyłącznie w overlayu tego nie sprawdzają. Fix: Sprawdzaj niezależnie w wyrenderowanym cloud wymagane stałe, zwłaszcza `FAULTS_ENABLED=false`. W macierzy odróżnij te asercje od kontroli zgodności z base; dla gwarancji niezależnych od base dodaj mutację zmieniającą samo base.
- [concern] Task 1, krok 6; Task 2 — tabela; Task 3, krok 4 — Dostęp z hosta i przepływy: Plan świadomie zachowuje domyślną alokację portu węzła dla LoadBalancera, ale komentarz i architektura mówią, że cloud nie ma NodePortów. Tablica przepływów nazywa też usługę publiczną, choć wybór adresu publicznego lub prywatnego zostawiono T33. Fix: We wszystkich opisach rozróżnij brak Service typu `NodePort` i jawnego `spec.ports[].nodePort` w renderze od portu przydzielanego przez API po wdrożeniu. Oznacz dostęp publiczny jako decyzję T33 i uwzględnij tam sprawdzenie, czy ruch bezpośrednio na port węzła nie omija ograniczeń LoadBalancera.
- [concern] Task 2 — Podbicie obrazów; Verification, pkt 9: Procedura aktualizacji omija anonimową walidację z Task 1. Buildx może użyć zapisanych poświadczeń, a `make manifests` nie wykrywa prywatnego lub nieistniejącego obrazu. Do tego `echo` maskuje błąd `imagetools inspect`, a gałąź braku przebiegu również kończy się sukcesem. Test README sprawdza tylko poprawny przypadek. Fix: Wymagaj anonimowego sprawdzenia kompletu obrazu, tagu, digestu i platformy również przy podbiciu. Nie wypisuj zestawu do wklejenia po częściowym błędzie; zwracaj kod różny od zera i zweryfikuj przypadki braku przebiegu oraz błędu odczytu jednego obrazu.
- [concern] Task 3, krok 4 — procedura dodawania obrazu: Lista siedmiu miejsc pomija nową listę nazw w bloku README z Task 2. Po dodaniu piątego obrazu zgodnie z instrukcją procedura podbicia nadal wypisze tylko cztery, a `check_cloud` odrzuci zmianę ich tagów bez zmiany piątego. Zielony push nie oznacza też, że nowy pakiet jest już publiczny; poprzedni akapit architektury mówi, że pierwsza publikacja tworzy pakiet prywatny. Fix: Pobieraj listę nazw do podbicia z `images:` istniejącego overlayu albo dopisz README do listy miejsc aktualizowanych w drugim PR. Przed drugim PR wymagaj potwierdzonego anonimowego dostępu do nowego pakietu po decyzji właściciela o jego upublicznieniu.
- [concern] Task 2 — wymagania CNI; Task 3 — granica T29/T33: CNI bez Hubble może egzekwować polityki, ale nie przejdzie niezmienionego zestawu testów bezpieczeństwa wymaganego przez #33. `tests/security/test_network_policies.py:318-344` wymaga `kube-system/svc/hubble-relay` i zgłasza błąd, nie pominięcie. README opisuje tę zależność dla telemetrii, ale nie dla odbioru T33. Fix: Rozdziel minimalne wymagania overlayu od wymagań obecnego zestawu testów. Dla T33 zapisz wybór Cilium z Hubble Relay albo jawne dostosowanie testu telemetrii do wybranego CNI z zachowaniem testów odmowy połączeń.
- [concern] Task 3 — odroczenie strażnika kontekstu kind: `tests/security/mutation_check.sh` honoruje `KUBE_CONTEXT` i usuwa `shop/default-deny` na wskazanym klastrze. Plan odracza strażnika, ale nie zapisuje zakazu używania tego skryptu do odbioru cloud ani warunku, który musi zostać spełniony przed testami T33. Fix: Zostaw zmianę skryptu poza T29, ale jawnie ogranicz ten test mutacyjny do jednorazowego klastra kind. Dla T33 wymagaj oddzielnego przebiegu testów bezpieczeństwa bez usuwania polityki albo osobno zatwierdzonej mutacji na izolowanym klastrze.
