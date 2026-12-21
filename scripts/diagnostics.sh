#!/usr/bin/env bash
# Stan klastra po nieudanym kroku (T28): krok workflow E2E (.github/workflows/e2e.yml); działa też lokalnie.
# Użycie: bash scripts/diagnostics.sh <kontekst kubectl>
# DIAGNOSTICS_DIR zmienia katalog wyników (domyślnie reports/diagnostics; ścieżka względna od korzenia repozytorium).
# Nadpisuje nodes.txt, pods.txt (kubectl get pods -A -o wide) i events.txt (od najstarszego) oraz odtwarza logs/:
# <namespace>/<pod>.log (wszystkie kontenery, niezależne odczyty) i <namespace>/<pod>.<kontener>.previous.log
# (poprzednie instancje kontenerów, także inicjalizacyjnych).
# Błąd kubectl (np. brak klastra) trafia do wyników i nie przerywa zbierania. Kod 0 po zebraniu; kod 1, jeśli nie
# można przygotować katalogu wyników; kod 2 przy złych argumentach. Skrypt nie odczytuje obiektów Secret.
# Zgodny z bash 3.2 (macOS).
set -uo pipefail

if [ "$#" -ne 1 ] || [ -z "$1" ]; then
  echo "Użycie: $0 <kontekst kubectl>" >&2
  exit 2
fi
ctx=$1
out=${DIAGNOSTICS_DIR:-reports/diagnostics}

cd "$(dirname "$0")/.." || exit 1
# kubectl z mise.toml ma pierwszeństwo, także bez make i bez aktywacji mise (jak scripts/trivy.sh).
PATH="$(mise bin-paths 2>/dev/null | tr '\n' ':' || true)$PATH"

k() { kubectl --context "$ctx" --request-timeout=10s "$@"; }

rm -rf -- "$out/logs" && mkdir -p -- "$out/logs" || exit 1

k get nodes -o wide >"$out/nodes.txt" 2>&1
k get pods -A -o wide >"$out/pods.txt" 2>&1
# Sortowanie po creationTimestamp: zdarzenia z events.k8s.io mogą mieć puste lastTimestamp.
k get events -A --sort-by=.metadata.creationTimestamp >"$out/events.txt" 2>&1

# Bieżące logi: spec, żeby spróbować odczytu także dla kontenera bez statusu. Poprzednie: restartCount w statusie.
pod_template='
{{- range .items -}}
  {{- $ns := .metadata.namespace -}}
  {{- $pod := .metadata.name -}}
  {{- printf "%s %s\n" $ns $pod -}}
  {{- range .spec.initContainers -}}{{printf "%s %s %s\n" $ns $pod .name}}{{- end -}}
  {{- range .spec.containers -}}{{printf "%s %s %s\n" $ns $pod .name}}{{- end -}}
  {{- range .spec.ephemeralContainers -}}{{printf "%s %s %s\n" $ns $pod .name}}{{- end -}}
  {{- range .status.initContainerStatuses -}}{{if .restartCount}}{{printf "%s %s %s previous\n" $ns $pod .name}}{{end}}{{- end -}}
  {{- range .status.containerStatuses -}}{{if .restartCount}}{{printf "%s %s %s previous\n" $ns $pod .name}}{{end}}{{- end -}}
{{- end -}}'
pods=$(k get pods -A -o "go-template=$pod_template" 2>>"$out/pods.txt")
while read -r ns pod container mode; do
  [ -n "$pod" ] || continue
  log="$out/logs/$ns/$pod"
  if [ -z "$container" ]; then
    mkdir -p -- "$out/logs/$ns" || exit 1
    : >"$log.log" || exit 1
  elif [ "$mode" = previous ]; then
    k -n "$ns" logs "$pod" -c "$container" --previous --timestamps >"$log.$container.previous.log" 2>&1
  else
    printf '\n--- Kontener: %s ---\n' "$container" >>"$log.log"
    k -n "$ns" logs "$pod" -c "$container" --prefix --timestamps >>"$log.log" 2>&1
  fi
done <<< "$pods"

echo "Diagnostyka w $out/."
exit 0
