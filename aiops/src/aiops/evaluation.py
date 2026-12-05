"""Ewaluacja detekcji w T23 według aiops/notebooks/01-prototyp.ipynb.

- alert = flaga utrzymana przez `for` alertu AnomalyDetected (1 min przy ewaluacji co 30 s,
  czyli w 3 kolejnych krokach); początek alertu to krok, w którym przechodzi w firing;
- wykrycie = pierwszy początek alertu usługi docelowej w [start, end + 5 min),
  opóźnienie = początek alertu − start;
- fałszywy alarm = początek alertu dowolnej usługi poza wszystkimi oknami
  [start − 1 min, end + 5 min).

Przedziały w T23 są prawostronnie otwarte jak w notebooku. Konwencję T30 rozstrzygnie #30.
Etykiety: reports/runs/<id>/labels.jsonl z chaos/run.py (docs/architektura.md,
„Scenariusze awarii”).
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

from aiops.features import SERVICES, STEP_SECONDS

ALERT_FOR = pd.Timedelta(minutes=1)
GRACE_BEFORE = pd.Timedelta(minutes=1)
GRACE_AFTER = pd.Timedelta(minutes=5)
STEP = pd.Timedelta(seconds=STEP_SECONDS)
LABEL_KEYS = ("scenario", "name", "target", "start", "end")


@dataclass(frozen=True)
class Label:
    scenario: str
    name: str
    target: str
    start: pd.Timestamp
    end: pd.Timestamp


@dataclass(frozen=True)
class Alert:
    service: str
    start: pd.Timestamp


@dataclass(frozen=True)
class Detection:
    label: Label
    # Pierwszy alert usługi docelowej w [start, end + GRACE_AFTER) albo None.
    alert: Alert | None

    @property
    def delay(self) -> pd.Timedelta | None:
        return None if self.alert is None else self.alert.start - self.label.start


@dataclass(frozen=True)
class Evaluation:
    detections: list[Detection]
    # Alerty z początkiem w ocenianym zakresie, posortowane po czasie.
    alerts: list[Alert]
    false_alarms: list[Alert]
    hours: float

    @property
    def detected(self) -> int:
        return sum(detection.alert is not None for detection in self.detections)

    @property
    def false_alarms_per_hour(self) -> float:
        return len(self.false_alarms) / self.hours


def load_labels(path: Path) -> list[Label]:
    """Okna scenariuszy z labels.jsonl; pusta linia jest pomijana."""

    labels = []
    with path.open(encoding="utf-8") as source:
        for number, line in enumerate(source, start=1):
            if not line.strip():
                continue
            try:
                labels.append(_label(json.loads(line)))
            except ValueError as exc:
                raise ValueError(f"{path}:{number}: {exc}") from exc

    return labels


def _label(item: object) -> Label:
    if not isinstance(item, dict):
        raise ValueError("expected a JSON object")

    missing = [key for key in LABEL_KEYS if key not in item]
    if missing:
        raise ValueError(f"missing {', '.join(missing)}")

    target = item["target"]
    if target not in SERVICES:
        raise ValueError(f"unknown target {target!r}")

    start, end = _aware(item["start"]), _aware(item["end"])
    if end < start:
        raise ValueError("end is before start")

    return Label(str(item["scenario"]), str(item["name"]), target, start, end)


def _aware(value: object) -> pd.Timestamp:
    if not isinstance(value, str):
        raise ValueError(f"expected ISO 8601 time, got {value!r}")

    moment = datetime.fromisoformat(value)
    if moment.tzinfo is None:
        raise ValueError(f"expected time with timezone, got {value!r}")

    return pd.Timestamp(moment).tz_convert("UTC")


def alert_state(flags: pd.Series, alert_for: pd.Timedelta = ALERT_FOR) -> pd.Series:
    """Stan firing w każdym kroku: flaga prawdziwa w alert_for / STEP + 1 kolejnych krokach.

    `flags`: wartości logiczne na pełnej siatce kroków (kolejne wiersze = kolejne kroki).
    """
    flags = flags.astype(bool)
    run = flags.astype(int).groupby((~flags).cumsum()).cumsum()
    return run > int(alert_for / STEP)


def alert_starts(state: pd.Series) -> list[pd.Timestamp]:
    """Kroki, w których stan przechodzi w firing."""
    started = state & ~state.shift(1, fill_value=False)
    return list(state.index[started])


def matching_label(start: pd.Timestamp, labels: Sequence[Label]) -> Label | None:
    """Pierwsza etykieta, której okno [start − 1 min, end + 5 min) zawiera `start`."""

    for label in labels:
        if label.start - GRACE_BEFORE <= start < label.end + GRACE_AFTER:
            return label

    return None


def evaluate(
    alerts: Sequence[Alert],
    labels: Sequence[Label],
    scored_from: pd.Timestamp,
    scored_to: pd.Timestamp,
) -> Evaluation:
    """Wykrycia i fałszywe alarmy dla alertów z początkiem w [scored_from, scored_to].

    `scored_to` to ostatni oceniany krok; godziny = liczba ocenianych kroków × 30 s.
    """
    if scored_to < scored_from:
        raise ValueError("empty scored range")

    counted = sorted(
        (alert for alert in alerts if scored_from <= alert.start <= scored_to),
        key=lambda alert: (alert.start, alert.service),
    )
    detections = []
    for label in labels:
        end = label.end + GRACE_AFTER
        hit = next(
            (
                alert
                for alert in counted
                if alert.service == label.target and label.start <= alert.start < end
            ),
            None,
        )
        detections.append(Detection(label, hit))

    false_alarms = [
        alert for alert in counted if matching_label(alert.start, labels) is None
    ]
    hours = (scored_to - scored_from + STEP) / pd.Timedelta(hours=1)

    return Evaluation(detections, counted, false_alarms, hours)
