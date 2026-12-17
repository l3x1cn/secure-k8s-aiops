"""Alerty detektorów z serii ALERTS Prometheusa (T30, docs/architektura.md, „Alerty”).

Prometheus zapisuje próbkę ALERTS przy każdej ewaluacji grupy reguł (co RULE_INTERVAL),
dopóki alert jest pending albo firing. Epizod to ciąg próbek jednej pary (alertname,
service) w jednym stanie, w którym kolejne próbki dzieli najwyżej EVAL_GAP; dłuższa
przerwa (rozwiązanie alertu albo brak ewaluacji) zaczyna nowy epizod.

Alert detektora to okres, w którym działa co najmniej jeden epizod firing jego źródeł
(etykieta `detector`, DETECTORS) dla tej samej usługi. Epizod jest aktywny od pierwszej
próbki do RULE_INTERVAL po ostatniej; epizody, które się nakładają albo stykają, tworzą
jeden alert. Początek alertu to pierwsza próbka, koniec to ostatnia próbka firing.
`alertnames` obejmuje wszystkie źródła scalonego alertu, a `start_alertnames` tylko te,
których epizody zaczęły się wraz z nim. Obie krotki są posortowane i bez powtórzeń.

Luki w próbkach Watchdog służą do oceny dostępności danych Prometheusa.
Pokrycie tymi próbkami nie potwierdza ewaluacji grup reguł detektorów.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from itertools import groupby
from operator import attrgetter

import pandas as pd

from aiops.prometheus import PrometheusClient, PrometheusError, RangeSeries

# Interval grup rules-baseline, ml-anomaly i hybrid-incident (deploy/observability/).
RULE_INTERVAL = pd.Timedelta(seconds=30)
EVAL_GAP = pd.Timedelta(seconds=45)
# Najdłuższa dopuszczalna przerwa w próbkach Watchdog.
MAX_RULE_GAP = pd.Timedelta(minutes=2)
# Detektor T30 → wartości etykiety `detector` alertów, które się na niego składają.
DETECTORS = {
    "rules": ("rules",),
    "ml": ("ml",),
    "hybrid-or": ("rules", "ml"),
    "hybrid-and": ("hybrid",),
}
ALERTS_SELECTOR = 'ALERTS{detector=~"rules|ml|hybrid"}'
# Próbki Watchdog z kube-prometheus-stack sprawdzają dostępność danych Prometheusa,
# nie działanie grup rules-baseline, ml-anomaly ani hybrid-incident.
WATCHDOG_SELECTOR = 'ALERTS{alertname="Watchdog", alertstate="firing"}'
REQUIRED_LABELS = ("alertname", "alertstate", "detector")


@dataclass(frozen=True)
class Episode:
    alertname: str
    service: str
    detector: str  # etykieta detector: rules, ml albo hybrid
    state: str  # alertstate: pending albo firing
    first: pd.Timestamp
    last: pd.Timestamp


@dataclass(frozen=True)
class DetectorAlert:
    """Scalony alert i nazwy źródeł z całego okresu oraz z jego początku."""

    service: str
    start: pd.Timestamp
    end: pd.Timestamp  # ostatnia próbka firing
    alertnames: tuple[str, ...]
    start_alertnames: tuple[str, ...]


def fetch_episodes(
    client: PrometheusClient, start: datetime, end: datetime
) -> list[Episode]:
    """Epizody alertów z etykietą detector z próbek w (start, end]."""
    return episodes(client.query_samples(ALERTS_SELECTOR, start, end))


def episodes(series: Sequence[RangeSeries]) -> list[Episode]:
    """Epizody z surowych próbek ALERTS, posortowane po (first, alertname, service, state).

    Serie o tych samych alertname, service, detector i alertstate łączą się przed
    podziałem; seria bez próbek nie daje epizodu. Czasy są zaokrąglone do 1 ms
    (Prometheus zapisuje milisekundy, a API zwraca je jako float). Seria bez etykiety
    z REQUIRED_LABELS to PrometheusError.
    """
    samples: defaultdict[tuple[str, str, str, str], set[pd.Timestamp]] = defaultdict(
        set
    )
    for item in series:
        labels = item.labels
        missing = [key for key in REQUIRED_LABELS if key not in labels]
        if missing:
            raise PrometheusError(
                f"ALERTS series without {', '.join(missing)}: {labels}"
            )
        if item.values.empty:
            continue
        key = (
            labels["alertname"],
            labels.get("service", ""),
            labels["detector"],
            labels["alertstate"],
        )
        samples[key].update(item.values.index.round("ms"))

    found = []
    for (alertname, service, detector, state), moments in samples.items():
        ordered = sorted(moments)
        first = last = ordered[0]
        for moment in ordered[1:]:
            if moment - last > EVAL_GAP:
                found.append(Episode(alertname, service, detector, state, first, last))
                first = moment
            last = moment
        found.append(Episode(alertname, service, detector, state, first, last))

    return sorted(found, key=lambda e: (e.first, e.alertname, e.service, e.state))


def detector_alerts(found: Sequence[Episode], detector: str) -> list[DetectorAlert]:
    """Alerty detektora z DETECTORS, posortowane po (start, service)."""
    sources = DETECTORS[detector]
    firing = sorted(
        (e for e in found if e.state == "firing" and e.detector in sources),
        key=lambda e: (e.service, e.first),
    )
    alerts = []
    for service, group in groupby(firing, key=attrgetter("service")):
        merged: list[Episode] = []
        until: pd.Timestamp | None = None
        for episode in group:
            if until is not None and episode.first > until:
                alerts.append(_alert(service, merged))
                merged, until = [], None
            end = episode.last + RULE_INTERVAL
            until = end if until is None else max(until, end)
            merged.append(episode)
        alerts.append(_alert(service, merged))

    return sorted(alerts, key=lambda alert: (alert.start, alert.service))


def pending_only(
    found: Sequence[Episode],
    detector: str,
    service: str,
    since: pd.Timestamp,
    until: pd.Timestamp,
    cutoff: pd.Timestamp,
) -> list[str]:
    """Alerty źródeł detektora dla usługi, które w [since, until] były pending i nie
    przeszły w firing. Posortowane, bez powtórzeń.

    Liczy się epizod pending, który nakłada się na [since, until]. Przejście w firing to
    epizod firing tej pary (alertname, service) z pierwszą próbką w (last, last + EVAL_GAP]
    epizodu pending. Epizod pending, dla którego last + EVAL_GAP wypada po `cutoff`
    (koniec pobranych próbek), ma nieznany wynik i się nie liczy.
    """
    sources = DETECTORS[detector]
    fired = [e for e in found if e.state == "firing"]
    names = {
        pending.alertname
        for pending in found
        if pending.state == "pending"
        and pending.detector in sources
        and pending.service == service
        and pending.first <= until
        and pending.last >= since
        and pending.last + EVAL_GAP <= cutoff
        and not any(
            episode.alertname == pending.alertname
            and episode.service == pending.service
            and pending.last < episode.first <= pending.last + EVAL_GAP
            for episode in fired
        )
    }
    return sorted(names)


def rule_evaluation_gaps(
    series: Sequence[RangeSeries], start: pd.Timestamp, end: pd.Timestamp
) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Zwraca luki dłuższe niż MAX_RULE_GAP w pokryciu [start, end] próbkami Watchdog.

    Uwzględnia brzegi zakresu. Bez próbek cały zakres jest jedną luką, jeśli
    przekracza limit. Sprawdza dostępność danych, nie ewaluację reguł detektorów.
    """
    moments = sorted({moment for item in series for moment in item.values.index})
    edges = [start, *moments, end]
    return [
        (left, right)
        for left, right in zip(edges, edges[1:])
        if right - left > MAX_RULE_GAP
    ]


def _alert(service: str, merged: Sequence[Episode]) -> DetectorAlert:
    start = merged[0].first
    end = merged[0].last
    names: set[str] = set()
    start_names: set[str] = set()
    for episode in merged:
        end = max(end, episode.last)
        names.add(episode.alertname)
        if episode.first == start:
            start_names.add(episode.alertname)

    return DetectorAlert(
        service, start, end, tuple(sorted(names)), tuple(sorted(start_names))
    )
