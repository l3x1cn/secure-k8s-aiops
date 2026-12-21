#!/usr/bin/env bash
# Rozgrzewka detektora przed testami na klastrze (`make test` albo kroki testów w workflow E2E, T28).
# Działa też lokalnie na klastrze z `make up`.
# Użycie: bash scripts/warmup.sh <kontekst kubectl> <TRAIN_WINDOW: <N>s albo <N>m, np. 10m>
# Ustawia TRAIN_WINDOW w Deploymencie aiops/anomaly-detector i czeka na rollout (najdłużej 3 min). Nowa wartość to
# nowy pod, a rozgrzewka liczy się od startu procesu detektora; ta sama wartość niczego nie restartuje. Potem
# odpytuje Prometheusa przez proxy API serwera: aiops_model_ready musi wynosić 1 dla frontend i orders na aktualnym
# podzie. Gdy modele nie są gotowe, ponawia odczyt. Ostatni błąd zapytania zgłasza po limicie TRAIN_WINDOW + 5 min.
# Okno krótsze niż minimum detektora (z-score: 10m) albo niebędące wielokrotnością 30 s detektor odrzuca kodem 2.
# Następne `make deploy` przywraca wartość z deploy/base (30m).
# Kod 0: oba modele gotowe; kod 1: błąd kubectl, rolloutu albo limit czasu; kod 2: złe argumenty.
# Zgodny z bash 3.2 (macOS).
set -euo pipefail

usage() {
  echo "Użycie: $0 <kontekst kubectl> <TRAIN_WINDOW: <N>s albo <N>m, np. 10m>" >&2
  exit 2
}

[ "$#" -eq 2 ] && [ -n "$1" ] || usage
ctx=$1
window=$2
# Format jak parse_window w aiops/src/aiops/model.py: <N>s albo <N>m z N ≥ 1 (tu bez zer wiodących).
pattern='^([1-9][0-9]*)([sm])$'
[[ $window =~ $pattern ]] || usage
seconds=${BASH_REMATCH[1]}
if [ "${BASH_REMATCH[2]}" = m ]; then
  seconds=$((seconds * 60))
fi

cd "$(dirname "$0")/.."
# kubectl i yq z mise.toml mają pierwszeństwo, także bez make i bez aktywacji mise (jak scripts/trivy.sh).
PATH="$(mise bin-paths 2>/dev/null | tr '\n' ':' || true)$PATH"

POLL_SECONDS=15
REQUEST_SECONDS=10
# Zapas na pętlę detektora co 30 s, scrape co 15 s i kroki rozgrzewki bez danych.
MARGIN_SECONDS=300
READY_SERVICES='
  {
    "valid": (.status == "success" and .data.resultType == "vector" and (.data.result | tag) == "!!seq"),
    "ready": ([.data.result[] | select(.value[1] == "1") | .metric.service] | unique | sort | join(","))
  } | select(.valid) | .ready
'

k() { kubectl --context "$ctx" "$@"; }

k --request-timeout="${REQUEST_SECONDS}s" -n aiops set env deployment/anomaly-detector -c anomaly-detector "TRAIN_WINDOW=$window" || exit 1
k --request-timeout=3m -n aiops rollout status deployment/anomaly-detector --timeout=3m || exit 1
limit=$((seconds + MARGIN_SECONDS))
deadline=$((SECONDS + limit))

# Po rolloucie stary pod może być jeszcze usuwany, a jego próbki nadal mogą być widoczne w Prometheusie.
pod=$(k --request-timeout="${REQUEST_SECONDS}s" -n aiops get pods -l app.kubernetes.io/name=anomaly-detector \
  --field-selector=status.phase=Running \
  -o go-template='{{range .items}}{{if not .metadata.deletionTimestamp}}{{.metadata.name}}{{"\n"}}{{end}}{{end}}') || exit 1
case $pod in
  ''|*$'\n'*)
    echo 'Oczekiwano jednego działającego, nieusuwanego poda aiops/anomaly-detector po rolloucie.' >&2
    exit 1
    ;;
esac

# Selektor jak w deploy/observability/ml-alert-rules.yaml; honorLabels w ServiceMonitorze zachowuje service.
query='/api/v1/namespaces/monitoring/services/prometheus-operated:9090/proxy/api/v1/query?query='
query+="aiops_model_ready%7Bnamespace%3D%22aiops%22%2Cjob%3D%22anomaly-detector%22%2Cpod%3D%22$pod%22%2Cservice%3D~%22frontend%7Corders%22%7D"
# Ostrzeżenia kubectl na stderr nie są częścią odpowiedzi JSON.
query_stderr=$(mktemp "${TMPDIR:-/tmp}/aiops-warmup.XXXXXX") || exit 1
trap 'rm -f -- "$query_stderr"' EXIT
last_error=
last_ready='brak poprawnego wyniku'
echo "TRAIN_WINDOW=$window: czekam na gotowość modeli frontend i orders w podzie $pod, najdłużej $limit s od rolloutu."
while :; do
  request=$((deadline - SECONDS))
  [ "$request" -gt 0 ] || break
  [ "$request" -le "$REQUEST_SECONDS" ] || request=$REQUEST_SECONDS
  if response=$(k --request-timeout="${request}s" get --raw "$query" 2>"$query_stderr"); then
    if ready=$(yq -e -p json -r "$READY_SERVICES" <<< "$response" 2>&1); then
      if [ "$ready" = frontend,orders ]; then
        echo "Modele frontend i orders w podzie $pod są gotowe (aiops_model_ready = 1 dla obu usług)."
        exit 0
      fi
      last_ready=${ready:-brak}
    else
      last_error="odczyt odpowiedzi Prometheusa: $ready"
    fi
  else
    last_error="zapytanie do Prometheusa: $(<"$query_stderr")"
  fi

  delay=$((deadline - SECONDS))
  [ "$delay" -gt 0 ] || break
  [ "$delay" -le "$POLL_SECONDS" ] || delay=$POLL_SECONDS
  sleep "$delay"
done

echo "Nie wszystkie modele w podzie $pod są gotowe po $limit s. Gotowe usługi: $last_ready." >&2
if [ -n "$last_error" ]; then
  echo "Ostatni błąd: $last_error" >&2
fi
echo "Logi treningu: kubectl --context $ctx -n aiops logs $pod" >&2
exit 1
