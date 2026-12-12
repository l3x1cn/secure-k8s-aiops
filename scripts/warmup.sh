#!/usr/bin/env bash
# Rozgrzewka detektora przed `make test` (T28, krok workflow E2E; lokalnie też działa).
# Użycie: bash scripts/warmup.sh <kontekst kubectl> [TRAIN_WINDOW, np. 10m]
# Z drugim argumentem ustawia TRAIN_WINDOW w Deploymencie aiops/anomaly-detector (nowy pod, rozgrzewka liczy się
# od jego startu; ta sama wartość niczego nie restartuje) i czeka na rollout. Potem czeka, aż w Prometheusie
# sum(aiops_model_ready) = 2 (model frontend i orders gotowy), najdłużej TRAIN_WINDOW + 10 min od startu poda.
# Następne `make deploy` przywraca wartość z deploy/base. Zgodny z bash 3.2 (macOS).
set -euo pipefail

ctx=${1:?użycie: scripts/warmup.sh <kontekst kubectl> [TRAIN_WINDOW]}
window=${2:-}
PROMETHEUS=/api/v1/namespaces/monitoring/services/prometheus-operated:9090/proxy/api/v1/query
QUERY='sum(aiops_model_ready)'
POLL_SECONDS=15

k() { kubectl --context "$ctx" "$@"; }

if [ -n "$window" ]; then
  k -n aiops set env deployment/anomaly-detector -c anomaly-detector "TRAIN_WINDOW=$window"
  k -n aiops rollout status deployment/anomaly-detector --timeout=5m
fi

window=$(k -n aiops get deployment anomaly-detector \
  -o jsonpath='{.spec.template.spec.containers[?(@.name=="anomaly-detector")].env[?(@.name=="TRAIN_WINDOW")].value}')
case "$window" in
  *s) seconds=${window%s} ;;
  *m) seconds=$((${window%m} * 60)) ;;
  *)
    echo "TRAIN_WINDOW w Deploymencie: '$window', oczekiwane <N>s albo <N>m." >&2
    exit 1
    ;;
esac

# Start kontenera najnowszego poda: od niego liczy się rozgrzewka.
started=$(k -n aiops get pods -l app.kubernetes.io/name=anomaly-detector \
  --sort-by=.metadata.creationTimestamp \
  -o jsonpath='{range .items[*]}{.status.containerStatuses[0].state.running.startedAt}{"\n"}{end}' | tail -n 1)
if [ -z "$started" ]; then
  echo "Brak działającego poda anomaly-detector w aiops." >&2
  exit 1
fi
deadline=$(($(date -u -d "$started" +%s 2>/dev/null || date -u -j -f '%Y-%m-%dT%H:%M:%SZ' "$started" +%s) + seconds + 600))
echo "TRAIN_WINDOW=$window, start detektora $started; czekam na $QUERY = 2 do $(date -u -d "@$deadline" +%H:%M:%S 2>/dev/null || date -u -r "$deadline" +%H:%M:%S) UTC."

while :; do
  ready=$(k get --raw "$PROMETHEUS?query=$QUERY" 2>/dev/null | yq -p json '.data.result[0].value[1] // ""' || true)
  if [ "$ready" = "2" ]; then
    echo "Model gotowy dla obu usług ($QUERY = 2)."
    exit 0
  fi
  if [ "$(date +%s)" -ge "$deadline" ]; then
    echo "Model nie jest gotowy po TRAIN_WINDOW + 10 min ($QUERY = ${ready:-brak}): sprawdź logi detektora (kubectl -n aiops logs deploy/anomaly-detector)." >&2
    exit 1
  fi
  sleep "$POLL_SECONDS"
done
