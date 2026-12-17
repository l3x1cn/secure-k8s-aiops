"""Ewaluacja detekcji przebiegu chaos/run.py na alertach z Prometheusa (T30).

`uv run --locked python -m aiops.evaluate --run reports/runs/<id>
[--prometheus-url URL]`; Prometheus z hosta: `make prometheus` w drugim terminalu.
Czyta run.json i labels.jsonl przebiegu oraz surowe próbki ALERTS od 5 min przed
startem przebiegu do jego końca, ocenia detektory rules, ml, hybrid-or i hybrid-and
(aiops.alerts) według definicji T30 (aiops.evaluation), zapisuje detection-report.json
i detection-report.md w katalogu przebiegu i wypisuje raport Markdown. Kod 1: błąd
plików przebiegu albo Prometheusa lub przerwa dłuższa niż 2 min w próbkach Watchdog.
Próbki Watchdog potwierdzają tylko dostępność danych Prometheusa, nie działanie grup
rules-baseline, ml-anomaly ani hybrid-incident. Kod 2: błędne opcje.
Kontrakt: docs/architektura.md („Alerty”).
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import httpx
import pandas as pd

from aiops.alerts import (
    DETECTORS,
    RULE_INTERVAL,
    WATCHDOG_SELECTOR,
    DetectorAlert,
    Episode,
    detector_alerts,
    fetch_episodes,
    pending_only,
    rule_evaluation_gaps,
)
from aiops.evaluation import (
    GRACE_AFTER,
    Alert,
    Label,
    Run,
    evaluate,
    load_labels,
    load_run,
    matching_label,
)
from aiops.export import DEFAULT_PROMETHEUS_URL
from aiops.prometheus import PrometheusClient, PrometheusError

# Próbki sprzed startu: alert aktywny już na starcie przebiegu nie zaczyna się w nim.
LOOKBACK = pd.Timedelta(minutes=5)
REPORT_JSON = "detection-report.json"
REPORT_MARKDOWN = "detection-report.md"

# Encja kreski nie jest separatorem, nawet po odwrotnym ukośniku.
_CELL_ESCAPES = str.maketrans(
    {
        **{char: f"&#{ord(char)};" for char in "\\|`*_~[]$.@#:"},
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        "\r": " ",
        "\n": " ",
    }
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m aiops.evaluate",
        description="Ewaluacja detekcji przebiegu chaos/run.py na alertach "
        "z Prometheusa (ALERTS).",
    )
    parser.add_argument(
        "--run",
        type=Path,
        required=True,
        help="katalog przebiegu z run.json i labels.jsonl, np. reports/runs/<id>",
    )
    parser.add_argument(
        "--prometheus-url",
        default=DEFAULT_PROMETHEUS_URL,
        help="adres Prometheusa (domyślnie port-forward z make prometheus)",
    )
    return parser


def main(
    argv: Sequence[str] | None = None, transport: httpx.BaseTransport | None = None
) -> int:
    """`transport` podmienia połączenia HTTP w testach."""

    args = build_parser().parse_args(argv)
    try:
        run = load_run(args.run / "run.json")
        labels = load_labels(args.run / "labels.jsonl")
        _check_inside(labels, run)
        fetched_from = run.start - LOOKBACK
        with PrometheusClient(args.prometheus_url, transport=transport) as client:
            watchdog = client.query_samples(WATCHDOG_SELECTOR, fetched_from, run.end)
            gaps = rule_evaluation_gaps(watchdog, fetched_from, run.end)
            if gaps:
                left, right = gaps[0]
                raise ValueError(
                    "gap in Prometheus data coverage (Watchdog samples) between "
                    f"{left.isoformat()} and {right.isoformat()}: "
                    "the cluster may have been recreated, Prometheus may have been down "
                    "or the data may be older than the 3 d retention"
                )
            found = fetch_episodes(client, fetched_from, run.end)
    except (OSError, ValueError, PrometheusError, httpx.InvalidURL) as exc:
        print(exc, file=sys.stderr)
        return 1

    report = build_report(args.run.name, run, labels, found)
    markdown = render_markdown(report)
    report_json = json.dumps(report, indent=2, ensure_ascii=False) + "\n"

    try:
        (args.run / REPORT_JSON).write_text(report_json, encoding="utf-8")
        (args.run / REPORT_MARKDOWN).write_text(markdown, encoding="utf-8")
    except OSError as exc:
        print(exc, file=sys.stderr)
        return 1

    sys.stdout.write(markdown)
    return 0


def build_report(
    run_id: str, run: Run, labels: Sequence[Label], found: Sequence[Episode]
) -> dict:
    """Raport JSON przebiegu (kontrakt: docs/architektura.md, „Alerty”)."""
    return {
        "run": run_id,
        "commit": run.commit,
        "scored": {
            "from": run.start.isoformat(),
            "to": run.end.isoformat(),
            "hours": (run.end - run.start) / pd.Timedelta(hours=1),
        },
        "truncated_windows": [
            label.scenario for label in labels if label.end + GRACE_AFTER > run.end
        ],
        "detectors": {name: _detector(name, run, labels, found) for name in DETECTORS},
    }


def render_markdown(report: dict) -> str:
    """Raport Markdown z raportu JSON: liczby z przecinkiem dziesiętnym, czas UTC."""
    scored = report["scored"]
    detectors = report["detectors"]
    lines = [
        f"# Ewaluacja detekcji: przebieg {report['run']}",
        "",
        f"- Commit: `{report['commit']}`.",
        f"- Oceniany zakres: {_time(scored['from'])} – {_time(scored['to'])} UTC "
        f"({_number(scored['hours'])} h); liczą się alerty z początkiem w tym "
        "zakresie.",
        "- Wykrycie: pierwszy początek alertu detektora dla usługi docelowej "
        "w [start, end + 5 min]; fałszywy alarm: początek alertu poza wszystkimi "
        "oknami [start − 1 min, end + 5 min]; alert detektora: okres, w którym działa "
        "(firing) co najmniej jeden jego alert tej samej usługi.",
        '- Detektory: rules (`detector="rules"`), ml (`detector="ml"`), hybrid-or '
        '(rules lub ml), hybrid-and (`detector="hybrid"`, IncidentConfirmed).',
    ]
    if report["truncated_windows"]:
        lines.append(
            "- Uwaga: okno wykrycia kończy się po końcu przebiegu dla: "
            f"{', '.join(report['truncated_windows'])}; alerty z początkiem po "
            f"{_time(scored['to'])} nie są liczone."
        )
    lines += [
        "",
        "## Miary",
        "",
        "| Detektor | Wykryte | Recall | Precision | F1 | Średnie opóźnienie "
        "| Alerty | Fałszywe alarmy | Fałszywe alarmy / h |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, item in detectors.items():
        lines.append(
            f"| {name} | {item['detected']} z {item['scenarios']} "
            f"| {_number(item['recall'])} | {_number(item['precision'])} "
            f"| {_number(item['f1'])} | {_delay(item['mean_delay_seconds'])} "
            f"| {len(item['alerts'])} | {item['false_alarms']} "
            f"| {_number(item['false_alarms_per_hour'])} |"
        )
    lines += ["", "## Wykrycia według scenariusza", ""]
    rows = list(zip(*(item["detections"] for item in detectors.values())))
    if rows:
        lines += [
            "Opóźnienie od początku okna i alerty źródłowe, które rozpoczęły alert "
            "detektora; „—” = brak wykrycia. W nawiasie: alert detektora usługi "
            "docelowej, który trwał już na starcie okna, i alerty, które w oknie "
            "wykrycia były w stanie pending i nie przeszły w firing.",
            "",
            "| Scenariusz | Cel | " + " | ".join(detectors) + " |",
            "|---|---|" + "---|" * len(detectors),
        ]
        for cells in rows:
            label = cells[0]
            lines.append(
                f"| {_cell(label['scenario'])} {_cell(label['name'])} "
                f"| {_cell(label['target'])} | "
                + " | ".join(_detection(cell) for cell in cells)
                + " |"
            )
    else:
        lines.append("Brak scenariuszy w labels.jsonl.")
    lines += ["", "## Alerty detektorów", ""]
    if any(item["alerts"] for item in detectors.values()):
        lines += [
            "| Detektor | Usługa | Początek | Koniec | Alerty | Scenariusz |",
            "|---|---|---|---|---|---|",
        ]
        lines.extend(
            f"| {name} | {_cell(alert['service'])} | {_time(alert['start'])} "
            f"| {_time(alert['end'])} | {_cell(', '.join(alert['alertnames']))} "
            f"| {_cell(alert['scenario'] or 'fałszywy alarm')} |"
            for name, item in detectors.items()
            for alert in item["alerts"]
        )
    else:
        lines.append("Brak alertów.")
    return "\n".join(lines) + "\n"


def _check_inside(labels: Sequence[Label], run: Run) -> None:
    for label in labels:
        if label.start < run.start or label.end > run.end:
            raise ValueError(
                f"label {label.scenario} ({label.start.isoformat()} – "
                f"{label.end.isoformat()}) is outside the run "
                f"{run.start.isoformat()} – {run.end.isoformat()}"
            )


def _detector(
    name: str, run: Run, labels: Sequence[Label], found: Sequence[Episode]
) -> dict:
    merged = detector_alerts(found, name)
    alerts = {Alert(alert.service, alert.start): alert for alert in merged}
    evaluation = evaluate(
        list(alerts), labels, run.start, run.end, step=pd.Timedelta(0)
    )
    return {
        "sources": list(DETECTORS[name]),
        "scenarios": len(labels),
        "detected": evaluation.detected,
        "recall": evaluation.recall,
        "precision": evaluation.precision,
        "f1": evaluation.f1,
        "mean_delay_seconds": _seconds(evaluation.mean_delay),
        "false_alarms": len(evaluation.false_alarms),
        "false_alarms_per_hour": evaluation.false_alarms_per_hour,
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
                "alertnames": []
                if detection.alert is None
                else list(alerts[detection.alert].start_alertnames),
                "delay_seconds": _seconds(detection.delay),
                "active_at_start": _active_at_start(merged, detection.label),
                "pending_only": pending_only(
                    found,
                    name,
                    detection.label.target,
                    detection.label.start,
                    detection.label.end + GRACE_AFTER,
                    run.end,
                ),
            }
            for detection in evaluation.detections
        ],
        "alerts": [
            {
                "service": alert.service,
                "start": alert.start.isoformat(),
                "end": alerts[alert].end.isoformat(),
                "alertnames": list(alerts[alert].alertnames),
                "scenario": _scenario(alert, labels),
            }
            for alert in evaluation.alerts
        ],
    }


def _active_at_start(merged: Sequence[DetectorAlert], label: Label) -> dict | None:
    """Alert detektora usługi docelowej, który działał już na starcie okna: w tym oknie
    nie może zacząć się nowy alert tej usługi, dopóki ten trwa."""
    for alert in merged:
        if (
            alert.service == label.target
            and alert.start < label.start < alert.end + RULE_INTERVAL
        ):
            return {
                "start": alert.start.isoformat(),
                "alertnames": list(alert.alertnames),
            }
    return None


def _seconds(delay: pd.Timedelta | None) -> float | None:
    return None if delay is None else round(delay.total_seconds(), 1)


def _scenario(alert: Alert, labels: Sequence[Label]) -> str | None:
    label = matching_label(alert.start, labels)
    return None if label is None else label.scenario


def _number(value: float | None) -> str:
    return "—" if value is None else f"{value:.2f}".replace(".", ",")


def _delay(seconds: float | None) -> str:
    return "—" if seconds is None else f"{seconds:.0f} s"


def _time(moment: str) -> str:
    return pd.Timestamp(moment).strftime("%Y-%m-%d %H:%M:%S")


def _cell(value: str) -> str:
    """Tekst jednej komórki Markdown, bez końców linii i składni formatowania."""
    return value.replace("\r\n", "\n").translate(_CELL_ESCAPES)


def _detection(cell: dict) -> str:
    if cell["alert"] is not None:
        return (
            f"{_delay(cell['delay_seconds'])}: {_cell(', '.join(cell['alertnames']))}"
        )
    notes = []
    active = cell["active_at_start"]
    if active is not None:
        notes.append(
            f"aktywny od {_time(active['start'])}: "
            f"{_cell(', '.join(active['alertnames']))}"
        )
    if cell["pending_only"]:
        notes.append(f"pending: {_cell(', '.join(cell['pending_only']))}")
    return "—" if not notes else f"— ({'; '.join(notes)})"


if __name__ == "__main__":
    sys.exit(main())
