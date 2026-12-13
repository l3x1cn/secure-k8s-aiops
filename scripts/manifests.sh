#!/usr/bin/env bash
# Walidacja manifestów (T06): `kustomize build` każdego overlayu z deploy/overlays → `kubeconform -strict`,
# a spec każdego PrometheusRule z tego wyniku → `promtool check rules` (T19; yq wycina spec do osobnego pliku)
# i na tych plikach testy jednostkowe alertów z tests/rules → `promtool test rules` (T25). Overlay cloud jest
# obowiązkowy i musi spełniać kontrakt z T29 (funkcja check_cloud): od deploy/base różni się tylko typem LoadBalancer
# usługi shop/frontend i obrazami projektu przypiętymi wpisami images: (tag sha-<7 znaków> i digest).
# Uruchamiaj przez `make manifests` (to samo robi job manifests w CI); make podaje IMAGE_REPO z Makefile. Sprawdza
# wszystkie overlaye, czyli katalogi z kustomization.yaml (local, cloud; nowy overlay wchodzi automatycznie),
# i kończy się kodem 1, gdy któryś się nie buduje, ma zasób niezgodny ze schematem, nie ma żadnego PrometheusRule,
# któraś reguła nie przechodzi promtool albo overlay cloud nie istnieje lub łamie kontrakt. Zgodny z bash 3.2 (macOS).
# Schematy: Kubernetes w wersji węzłów kind (KIND_NODE_IMAGE z platform/versions.env) z yannh/kubernetes-json-schema
# i CRD z datreeio/CRDs-catalog; obie lokalizacje przypięte po commicie, więc wynik nie zależy od zmian upstreamu.
# Zasób bez schematu to błąd: kubeconform działa bez -ignore-missing-schemas.
set -euo pipefail

cd "$(dirname "$0")/.."

# Repozytorium obrazów projektu (IMAGE_REPO z Makefile), po którym check_cloud rozpoznaje obrazy projektu.
: "${IMAGE_REPO:?uruchamiaj przez make manifests (IMAGE_REPO z Makefile)}"

# Schematy podstawowe: yannh/kubernetes-json-schema, commit z 2026-11-05 (zawiera v1.36.4-standalone-strict).
# Brak schematu dla nowej wersji Kubernetes: podbij na nowszy commit z master.
K8S_SCHEMAS_COMMIT=102361970337d65537d40141dc29b991b8e95786
k8s_location="https://raw.githubusercontent.com/yannh/kubernetes-json-schema/$K8S_SCHEMAS_COMMIT/{{.NormalizedKubernetesVersion}}-standalone{{.StrictSuffix}}/{{.ResourceKind}}{{.KindSuffix}}.json"

# datreeio/CRDs-catalog, commit z 2026-11-05. CRD bez schematu w tym commicie: podbij na nowszy commit z main.
CRDS_CATALOG_COMMIT=c86448cbf1a840ca62d119259864863897c8748a
crds_location="https://raw.githubusercontent.com/datreeio/CRDs-catalog/$CRDS_CATALOG_COMMIT/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json"

. platform/versions.env
# kindest/node:v1.36.4@sha256:… → 1.36.4
k8s_version=${KIND_NODE_IMAGE#*:v}
k8s_version=${k8s_version%%@*}
case $k8s_version in
  '' | *[!0-9.]*)
    echo "Nie da się odczytać wersji Kubernetes z KIND_NODE_IMAGE=$KIND_NODE_IMAGE." >&2
    exit 1
    ;;
esac

work_dir=$(mktemp -d)
trap 'rm -rf "$work_dir"' EXIT
rules_dir=$work_dir/rules
manifest_file=$work_dir/overlay.yaml
mkdir "$rules_dir"

# Reguły z PrometheusRule w wyniku kustomize build ($1: overlay, $2: plik manifestów): promtool czyta plik z kluczem groups,
# czyli spec obiektu. Kod 1, gdy któraś reguła jest błędna albo overlay nie ma żadnej.
# set -e nie działa w funkcji wołanej w warunku (`elif ! check_rules`), stąd jawne `|| return 1`.
check_rules() {
  local overlay=$1 manifest_file=$2 rule count=0
  rm -rf "${rules_dir:?}"/*
  yq 'select(.kind == "PrometheusRule")' --split-exp "\"$rules_dir/\" + .metadata.namespace + \"-\" + .metadata.name" <"$manifest_file" \
    || { echo "kustomize build | yq: błąd dla $overlay" >&2; return 1; }
  for rule in "$rules_dir"/*.yml; do
    [ -f "$rule" ] || continue
    count=$((count + 1))
    # -e: kod błędu, gdy spec jest puste (promtool przyjąłby pusty plik jako 0 reguł).
    yq -e '.spec' "$rule" >"${rule%.yml}.rules.yaml" || return 1
    echo "promtool: $(basename "${rule%.yml}")"
    promtool check rules "${rule%.yml}.rules.yaml" || return 1
  done
  if [ "$count" -eq 0 ]; then
    echo "Brak PrometheusRule w $overlay." >&2
    return 1
  fi
  # Testy jednostkowe alertów (T25): tests/rules/*.test.yaml obok wyciętych reguł, bo rule_files w teście
  # to nazwy <namespace>-<nazwa>.rules.yaml względem pliku testu. Każdy overlay testuje własne reguły.
  local test
  for test in tests/rules/*.test.yaml; do
    [ -f "$test" ] || continue
    cp "$test" "$rules_dir/"
    echo "promtool test: $(basename "$test")"
    promtool test rules "$rules_dir/$(basename "$test")" || return 1
  done
}

# Kontrakt overlayu cloud (T29; $1: kustomization.yaml, $2: plik manifestów). Dozwolone są tylko dwie zmiany:
# - Service shop/frontend ma type: LoadBalancer;
# - każdy obraz projektu (z $IMAGE_REPO) to <name>:<newTag>@<digest> z wpisu images: overlayu. Wpisów jest dokładnie
#   po jednym na każdy obraz projektu z deploy/base, każdy z newTag sha-<7 znaków> i digest sha256:<64 znaki>,
#   wszystkie z tym samym newTag. To spójność z jednym commitem main, nie dowód pochodzenia obrazu (ten da dopiero
#   podpisana atestacja, T33).
# Po cofnięciu tych zmian wynik kustomize build overlayu ma być identyczny z deploy/base, także dla workloadów
# i ich kont, selektorów i portów usług, namespace'ów z PSA, RBAC i NetworkPolicy. Niezależnie od deploy/base
# sprawdzamy typy usług i brak jawnych nodePort, FAULTS_ENABLED=false, brak tokenu API w podach intruder
# i fault-runner oraz digest każdego obrazu.
# Wypisuje każde naruszenie i kończy się kodem 1, gdy jest choć jedno. Jak w check_rules: jawne `|| return 1`.
check_cloud() {
  local kustomization=$1 manifest_file=$2 base rendered found pinned project normalized workload bad=0
  local revert='(load(strenv(KUSTOMIZATION)).images // [] | map({"key": .name + ":" + .newTag + "@" + .digest, "value": .name}) | from_entries) as $pins
    | (.. | select(tag == "!!map" and has("image")) | .image) |= ($pins[.] // .)
    | (select(.kind == "Service" and .metadata.namespace == "shop" and .metadata.name == "frontend" and .spec.type == "LoadBalancer") | .spec) |= del(.type)'
  base=$(kustomize build deploy/base) || return 1

  found=$(yq -N 'select(.kind == "Service" and .metadata.namespace == "shop" and .metadata.name == "frontend") | .spec.type // "ClusterIP"' <"$manifest_file") || return 1
  if [ "$found" != LoadBalancer ]; then
    echo "Service shop/frontend ma typ '$found' zamiast LoadBalancer." >&2
    bad=1
  fi
  found=$(yq -N 'select(.kind == "Service") | select(
    .spec.type == "NodePort" or (.spec.ports // [] | any_c(has("nodePort"))) or
    (.spec.type == "LoadBalancer" and
      (.metadata.namespace != "shop" or .metadata.name != "frontend" or .spec.allocateLoadBalancerNodePorts == false))
    ) | .metadata.namespace + "/" + .metadata.name' <"$manifest_file") || return 1
  if [ -n "$found" ]; then
    echo "Niedozwolone ustawienia Service w cloud: bez typu NodePort i jawnego nodePort, tylko shop/frontend jako LoadBalancer (z włączoną alokacją portów węzła):" >&2
    printf '%s\n' "$found" | sed 's/^/  /' >&2
    bad=1
  fi

  # Przypisanie zbiera wartości tylko dla wybranego Deploymentu; bez niego wynik jest pusty, a nie [].
  found=$(yq -N -o=json -I=0 '
    select(.kind == "Deployment" and .metadata.namespace == "shop" and .metadata.name == "orders")
    | . |= [.spec.template.spec.containers[] | select(.name == "orders") | .env[] | select(.name == "FAULTS_ENABLED") | .value]' <"$manifest_file") || return 1
  if [ -z "$found" ]; then
    echo 'Brak Deploymentu shop/orders w overlayu cloud.' >&2
    bad=1
  elif [ "$found" != '["false"]' ]; then
    echo 'Deployment shop/orders musi mieć dokładnie jeden wpis FAULTS_ENABLED o wartości "false".' >&2
    bad=1
  fi
  for workload in intruder/intruder loadgen/fault-runner; do
    found=$(WORKLOAD=$workload yq -N '
      select(.kind == "Deployment" and (.metadata.namespace + "/" + .metadata.name) == strenv(WORKLOAD))
      | .spec.template.spec
      | (.automountServiceAccountToken == false and
        ([.volumes[]?.projected.sources[]? | select(has("serviceAccountToken"))] | length == 0))' <"$manifest_file") || return 1
    if [ -z "$found" ]; then
      echo "Brak Deploymentu $workload w overlayu cloud." >&2
      bad=1
    elif [ "$found" != true ]; then
      echo "Deployment $workload musi mieć automountServiceAccountToken: false i nie może montować projektowanego tokenu API." >&2
      bad=1
    fi
  done

  rendered=$(yq -N '.. | select(tag == "!!map" and has("image")) | .image' <"$manifest_file" | sort -u) || return 1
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

  normalized=$(KUSTOMIZATION=$kustomization yq "$revert" <"$manifest_file") || return 1
  base=$(printf '%s\n' "$base" | yq '.') || return 1
  if [ "$normalized" != "$base" ]; then
    echo "Overlay cloud różni się od deploy/base nie tylko typem shop/frontend i przypięciem obrazów projektu (diff base → cloud):" >&2
    diff <(printf '%s\n' "$base") <(printf '%s\n' "$normalized") >&2 || true
    bad=1
  fi

  [ "$bad" -eq 0 ] || return 1
  echo "Kontrakt overlayu cloud zgodny (T29)."
}

total=0
failed=0
for kustomization in deploy/overlays/*/kustomization.yaml; do
  [ -f "$kustomization" ] || continue
  overlay=${kustomization%/kustomization.yaml}
  total=$((total + 1))
  echo "== $overlay (Kubernetes $k8s_version)"
  # tee zachowuje ten sam render do sprawdzenia reguł i kontraktu cloud.
  # pipefail: nieudany kustomize build daje pusty strumień, który kubeconform uznałby za poprawny.
  if ! kustomize build "$overlay" | tee "$manifest_file" | kubeconform -strict -summary \
    -kubernetes-version "$k8s_version" \
    -schema-location "$k8s_location" \
    -schema-location "$crds_location" \
    -; then
    echo "BŁĄD: $overlay" >&2
    failed=$((failed + 1))
  elif ! check_rules "$overlay" "$manifest_file"; then
    echo "BŁĄD (reguły Prometheusa): $overlay" >&2
    failed=$((failed + 1))
  elif [ "$overlay" = deploy/overlays/cloud ] && ! check_cloud "$kustomization" "$manifest_file"; then
    echo "BŁĄD (kontrakt overlayu cloud): $overlay" >&2
    failed=$((failed + 1))
  fi
done

# Overlay cloud (T29) jest obowiązkowy: karta projektu wymaga w CI walidacji obu overlayów, local i cloud.
if [ ! -f deploy/overlays/cloud/kustomization.yaml ]; then
  echo "BŁĄD: brak deploy/overlays/cloud/kustomization.yaml (overlay cloud, T29)." >&2
  total=$((total + 1))
  failed=$((failed + 1))
fi

if [ "$total" -eq 0 ]; then
  echo "Brak overlayów: deploy/overlays/*/kustomization.yaml." >&2
  exit 1
fi
if [ "$failed" -gt 0 ]; then
  echo "Błędne overlaye: $failed z $total." >&2
  exit 1
fi
echo "Wszystkie overlaye poprawne ($total)."
