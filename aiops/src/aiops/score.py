"""Ocena detektora offline na nagranym przebiegu (T23).

`uv run python -m aiops.score --data aiops/data/<nazwa>.parquet
--labels reports/runs/<id>/labels.jsonl [--detector zscore] [--percentile 95]`.
Trening na rozgrzewce jak aiops.train, potem wynik każdego kroku po rozgrzewce, flaga
wynik > próg, alert `for: 1m` i ewaluacja według definicji T30 (aiops.evaluation,
okna domknięte).
Wypisuje raport JSON; kryterium T23 (co najmniej 5 z 7 przy najwyżej 2 fałszywych
alarmach na godzinę) czyta się z pól `detected` i `false_alarms_per_hour`.
"""

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import pandas as pd

from aiops.evaluation import (
    GRACE_AFTER,
    STEP,
    Alert,
    Label,
    alert_starts,
    alert_state,
    evaluate,
    load_labels,
    matching_label,
)
from aiops.model import (
    TRAIN_WINDOW_ENV,
    largest_zscores,
    load_features,
    train_services,
    train_window,
)
from aiops.train import add_model_arguments


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m aiops.score",
        description="Ocena detektora na nagranym przebiegu S1–S7 z etykietami okien.",
    )
    add_model_arguments(parser)
    parser.add_argument(
        "--labels",
        type=Path,
        required=True,
        help="okna scenariuszy z chaos/run.py, np. reports/runs/<id>/labels.jsonl",
    )
    return parser


def main(
    argv: Sequence[str] | None = None, environ: Mapping[str, str] | None = None
) -> int:
    """`environ` podmienia zmienne środowiska w testach."""

    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        window = train_window(environ)
    except ValueError as exc:
        parser.error(f"{TRAIN_WINDOW_ENV}: {exc}")

    try:
        frame = load_features(args.data)
        labels = load_labels(args.labels)
        detectors = train_services(frame, args.detector, window, args.percentile)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1

    grid = frame.index.get_level_values("timestamp").unique().sort_values()
    first_scored = grid.searchsorted(grid[0] + window)
    if first_scored == len(grid):
        print(
            f"{args.data}: no data after the training window "
            f"({int(window.total_seconds())}s)",
            file=sys.stderr,
        )
        return 1
    scored_from, scored_to = grid[first_scored], grid[-1]
    problem = _outside(labels, scored_from, scored_to)
    if problem is not None:
        print(problem, file=sys.stderr)
        return 1

    alerts: list[Alert] = []
    top_features: dict[Alert, list[str]] = {}
    service_scores: dict[str, pd.Series] = {}
    scored_share: dict[str, float] = {}
    flagged_share: dict[str, float] = {}
    for service, detector in detectors.items():
        service_frame = frame.xs(service, level="service")
        scores = service_scores[service] = detector.score(service_frame)
        flags = scores > detector.threshold
        scored_share[service] = float(scores.loc[scored_from:].notna().mean())
        flagged_share[service] = float(flags.loc[scored_from:].mean())

        starts = [
            start for start in alert_starts(alert_state(flags)) if start >= scored_from
        ]
        if starts:
            zscores = detector.zscores(service_frame)
            for start in starts:
                alert = Alert(service, start)
                alerts.append(alert)
                top_features[alert] = largest_zscores(zscores.loc[start]).index.tolist()

    evaluation = evaluate(alerts, labels, scored_from, scored_to)
    mean_delay = evaluation.mean_delay
    report = {
        "data": str(args.data),
        "labels": str(args.labels),
        "detector": args.detector,
        "percentile": args.percentile,
        "train_window_seconds": int(window.total_seconds()),
        "thresholds": {
            service: detector.threshold for service, detector in detectors.items()
        },
        # Mianownik obu odsetków i godzin (`scored.hours`) to wszystkie kroki
        # ocenianego zakresu. scored_share: kroki z wynikiem (bez NaN); flagged_share:
        # kroki z flagą (wynik > próg), na ruchu bez scenariuszy to odsetek normalnych
        # punktów powyżej progu.
        "scored_share": scored_share,
        "flagged_share": flagged_share,
        "scored": {
            "from": scored_from.isoformat(),
            "to": scored_to.isoformat(),
            "hours": evaluation.hours,
        },
        "detected": evaluation.detected,
        "scenarios": len(labels),
        "false_alarms": len(evaluation.false_alarms),
        "false_alarms_per_hour": evaluation.false_alarms_per_hour,
        "recall": evaluation.recall,
        "precision": evaluation.precision,
        "f1": evaluation.f1,
        "mean_delay_seconds": None
        if mean_delay is None
        else round(mean_delay.total_seconds(), 1),
        "detections": [
            {
                "scenario": detection.label.scenario,
                "name": detection.label.name,
                "target": detection.label.target,
                "start": detection.label.start.isoformat(),
                "end": detection.label.end.isoformat(),
                "alert": None
                if detection.alert is None
                else detection.alert.start.isoformat(),
                "delay_seconds": None
                if detection.delay is None
                else int(detection.delay.total_seconds()),
                # Kroki okna wykrycia [start, end + 5 min] usługi docelowej z wynikiem:
                # przy wartości < 1 brak wykrycia może wynikać z luk w danych.
                "scored_share": _window_share(
                    service_scores[detection.label.target], detection.label
                ),
            }
            for detection in evaluation.detections
        ],
        "alerts": [
            {
                "service": alert.service,
                "start": alert.start.isoformat(),
                "scenario": _scenario(alert, labels),
                "top_features": top_features[alert],
            }
            for alert in evaluation.alerts
        ],
    }
    print(json.dumps(report, indent=2))
    return 0


def _outside(
    labels: Sequence[Label], scored_from: pd.Timestamp, scored_to: pd.Timestamp
) -> str | None:
    """Błąd zakresu, gdy etykieta zaczyna się przed oceną lub jej domknięte okno
    wykrycia obejmuje kolejny krok siatki po `scored_to`."""

    for label in labels:
        if label.start < scored_from:
            return (
                f"label {label.scenario} starts at {label.start.isoformat()}, "
                f"before the end of the training window {scored_from.isoformat()}"
            )
        end = label.end + GRACE_AFTER
        if end >= scored_to + STEP:
            return (
                f"label {label.scenario}: detection window ends at {end.isoformat()}, "
                f"including a grid step after the last data point {scored_to.isoformat()}"
            )
    return None


def _window_share(scores: pd.Series, label: Label) -> float:
    """Odsetek kroków okna wykrycia [start, end + 5 min] z wynikiem (bez NaN)."""
    inside = (scores.index >= label.start) & (scores.index <= label.end + GRACE_AFTER)
    return float(scores[inside].notna().mean())


def _scenario(alert: Alert, labels: Sequence[Label]) -> str | None:
    label = matching_label(alert.start, labels)
    return None if label is None else label.scenario


if __name__ == "__main__":
    sys.exit(main())
