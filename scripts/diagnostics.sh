#!/usr/bin/env bash
# Stan klastra po nieudanym przebiegu (T28, krok workflow E2E; lokalnie też działa) do reports/diagnostics/:
# węzły, pody, zdarzenia ze wszystkich namespace'ów i logi każdego poda (wszystkie kontenery, także poprzednie
# instancje po restarcie). Nie przerywa się na błędzie (np. bez klastra) i zawsze kończy się kodem 0,
# żeby workflow wysłał artefakt. Sekrety (wartości) nie trafiają do plików: tylko get pods/events/nodes i logi.
# Użycie: bash scripts/diagnostics.sh <kontekst kubectl>
set -uo pipefail

ctx=${1:?użycie: scripts/diagnostics.sh <kontekst kubectl>}
out=reports/diagnostics

k() { kubectl --context "$ctx" "$@"; }

rm -rf "$out"
mkdir -p "$out/logs"
k get nodes -o wide >"$out/nodes.txt" 2>&1
k get pods -A -o wide >"$out/pods.txt" 2>&1
k get events -A --sort-by=.lastTimestamp >"$out/events.txt" 2>&1

k get pods -A -o jsonpath='{range .items[*]}{.metadata.namespace} {.metadata.name}{"\n"}{end}' 2>/dev/null |
  while read -r ns pod; do
    mkdir -p "$out/logs/$ns"
    k -n "$ns" logs "$pod" --all-containers --prefix --timestamps >"$out/logs/$ns/$pod.log" 2>&1
    if ! k -n "$ns" logs "$pod" --all-containers --prefix --timestamps --previous \
      >"$out/logs/$ns/$pod.previous.log" 2>/dev/null; then
      rm -f "$out/logs/$ns/$pod.previous.log"
    fi
  done

echo "Diagnostyka w $out/."
exit 0
