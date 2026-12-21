import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pandas as pd
import pytest

from aiops.evaluate import main

type AlertSeries = dict[str, dict[str, str] | list[tuple[float, str]]]
type RequestHandler = Callable[[httpx.Request], httpx.Response]

URL = "http://prometheus:9090"
RUN: dict[str, str | None] = {
    "commit": "abc1234",
    "start": "2026-12-01T10:00:00+00:00",
    "end": "2026-12-01T11:00:00+00:00",
}
S1 = {
    "scenario": "S1",
    "name": "cpu",
    "target": "orders",
    "start": "2026-12-01T10:10:00+00:00",
    "end": "2026-12-01T10:14:00+00:00",
}
S6 = {
    "scenario": "S6",
    "name": "spike",
    "target": "frontend",
    "start": "2026-12-01T10:30:00+00:00",
    "end": "2026-12-01T10:33:00+00:00",
}


def clock(time: str) -> float:
    """Czas Unix godziny `HH:MM:SS` 2026-12-01 UTC."""
    return pd.Timestamp(f"2026-12-01T{time}Z").timestamp()


def alert(
    alertname: str, state: str, detector: str, service: str, *spans: tuple[str, str]
) -> AlertSeries:
    """Seria ALERTS z próbkami co 30 s w każdym przedziale [od, do]."""
    values: list[tuple[float, str]] = [
        (moment, "1")
        for first, last in spans
        for moment in range(int(clock(first)), int(clock(last)) + 1, 30)
    ]
    metric = {
        "__name__": "ALERTS",
        "alertname": alertname,
        "alertstate": state,
        "detector": detector,
        "service": service,
        "severity": "warning",
    }
    return {"metric": metric, "values": values}


# Przebieg 10:00–11:00 UTC z S1 (orders) i S6 (frontend):
# - S1: HighCPU tylko pending, AnomalyDetected orders pending, potem firing od 10:12:15;
# - S6: AnomalyDetected frontend od 10:31:15;
# - 10:45: HighLatency i AnomalyDetected orders poza oknami (jeden alert hybrid-or);
# - PodRestarts orders działa już przed startem przebiegu, więc się nie liczy.
ALERTS = [
    alert("HighCPU", "pending", "rules", "orders", ("10:11:00", "10:12:30")),
    alert("AnomalyDetected", "pending", "ml", "orders", ("10:11:15", "10:11:45")),
    alert(
        "AnomalyDetected",
        "firing",
        "ml",
        "orders",
        ("10:12:15", "10:14:15"),
        ("10:45:15", "10:45:45"),
    ),
    alert("AnomalyDetected", "firing", "ml", "frontend", ("10:31:15", "10:32:15")),
    alert("HighLatency", "firing", "rules", "orders", ("10:45:00", "10:46:00")),
    alert("PodRestarts", "firing", "rules", "orders", ("09:58:00", "10:01:00")),
]


def watchdog(first: str, last: str = "11:00:00") -> list[AlertSeries]:
    """Próbki Watchdog co 30 s od `first` do `last`."""
    values: list[tuple[float, str]] = [
        (moment, "1") for moment in range(int(clock(first)), int(clock(last)) + 1, 30)
    ]
    metric = {"__name__": "ALERTS", "alertname": "Watchdog", "alertstate": "firing"}
    return [{"metric": metric, "values": values}]


# Próbki Watchdog od pierwszego kroku po początku pobieranego zakresu (09:55 UTC).
WATCHDOG = watchdog("09:55:30")


class FakePrometheus:
    """GET /api/v1/query: odpowiada tylko na zapytania aiops.evaluate o przebieg RUN."""

    def __init__(self, alerts: list[AlertSeries], watchdog: list[AlertSeries]) -> None:
        self.answers = {
            # Oba zapytania: od 5 min przed startem do końca przebiegu, 3900 s.
            'ALERTS{detector=~"rules|ml|hybrid"}[3900s]': alerts,
            'ALERTS{alertname="Watchdog", alertstate="firing"}[3900s]': watchdog,
        }

    def __call__(self, request: httpx.Request) -> httpx.Response:
        params = request.url.params
        if (
            request.url.path == "/api/v1/query"
            and float(params["time"]) == clock("11:00:00")
            and params["query"] in self.answers
        ):
            result = self.answers[params["query"]]
            return httpx.Response(
                200,
                json={
                    "status": "success",
                    "data": {"resultType": "matrix", "result": result},
                },
            )
        return httpx.Response(
            400,
            json={"status": "error", "errorType": "bad_data", "error": "not expected"},
        )


def write_run(
    tmp_path: Path,
    run: dict[str, str | None] | None = None,
    labels: tuple[dict[str, str], ...] = (S1, S6),
) -> Path:
    directory = tmp_path / "t30-test"
    directory.mkdir()
    if run is not None:
        (directory / "run.json").write_text(json.dumps(run), encoding="utf-8")
    (directory / "labels.jsonl").write_text(
        "".join(json.dumps(label) + "\n" for label in labels), encoding="utf-8"
    )
    return directory


def evaluate_run(directory: Path, handler: RequestHandler) -> int:
    return main(
        ["--run", str(directory), "--prometheus-url", URL],
        transport=httpx.MockTransport(handler),
    )


def test_report_compares_detectors_on_run_alerts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory = write_run(tmp_path, RUN)

    assert evaluate_run(directory, FakePrometheus(ALERTS, WATCHDOG)) == 0

    report = json.loads(
        (directory / "detection-report.json").read_text(encoding="utf-8")
    )
    assert (report["run"], report["commit"]) == ("t30-test", "abc1234")
    assert report["scored"] == {"from": RUN["start"], "to": RUN["end"], "hours": 1.0}
    assert report["truncated_windows"] == []
    summary = {
        name: (
            item["detected"],
            item["recall"],
            item["precision"],
            item["f1"],
            item["mean_delay_seconds"],
            len(item["alerts"]),
            item["false_alarms"],
            item["false_alarms_per_hour"],
        )
        for name, item in report["detectors"].items()
    }
    assert summary == {
        "rules": (0, 0.0, 0.0, 0.0, None, 1, 1, 1.0),
        "ml": (2, 1.0, 2 / 3, pytest.approx(0.8), 105.0, 3, 1, 1.0),
        "hybrid-or": (2, 1.0, 2 / 3, pytest.approx(0.8), 105.0, 3, 1, 1.0),
        "hybrid-and": (0, 0.0, None, 0.0, None, 0, 0, 0.0),
    }
    rules, ml, hybrid_or = (
        report["detectors"][name] for name in ("rules", "ml", "hybrid-or")
    )
    assert [
        (item["scenario"], item["alert"], item["pending_only"])
        for item in rules["detections"]
    ] == [("S1", None, ["HighCPU"]), ("S6", None, [])]
    assert [
        (item["alert"], item["alertnames"], item["delay_seconds"])
        for item in ml["detections"]
    ] == [
        ("2026-12-01T10:12:15+00:00", ["AnomalyDetected"], 135.0),
        ("2026-12-01T10:31:15+00:00", ["AnomalyDetected"], 75.0),
    ]
    assert hybrid_or["alerts"][-1] == {
        "service": "orders",
        "start": "2026-12-01T10:45:00+00:00",
        "end": "2026-12-01T10:46:00+00:00",
        "alertnames": ["AnomalyDetected", "HighLatency"],
        "scenario": None,
    }

    markdown = (directory / "detection-report.md").read_text(encoding="utf-8")
    assert capsys.readouterr().out == markdown
    lines = markdown.splitlines()
    for line in (
        "| rules | 0 z 2 | 0,00 | 0,00 | 0,00 | — | 1 | 1 | 1,00 |",
        "| ml | 2 z 2 | 1,00 | 0,67 | 0,80 | 105 s | 3 | 1 | 1,00 |",
        "| hybrid-and | 0 z 2 | 0,00 | — | 0,00 | — | 0 | 0 | 0,00 |",
        "| S1 cpu | orders | — (pending: HighCPU) | 135 s: AnomalyDetected "
        "| 135 s: AnomalyDetected | — |",
        "| hybrid-or | orders | 2026-12-01 10:45:00 | 2026-12-01 10:46:00 "
        "| AnomalyDetected, HighLatency | fałszywy alarm |",
    ):
        assert line in lines


def test_late_joining_source_is_not_credited_for_detection(tmp_path: Path) -> None:
    # HighCPU dołącza do trwającego alertu hybrid-or po końcu okna S1 o 10:19.
    alerts = [
        alert("AnomalyDetected", "firing", "ml", "orders", ("10:12:15", "10:19:15")),
        alert("HighCPU", "firing", "rules", "orders", ("10:19:30", "10:21:00")),
    ]
    directory = write_run(tmp_path, RUN, labels=(S1,))

    assert evaluate_run(directory, FakePrometheus(alerts, WATCHDOG)) == 0

    report = json.loads(
        (directory / "detection-report.json").read_text(encoding="utf-8")
    )
    hybrid_or = report["detectors"]["hybrid-or"]
    [detection] = hybrid_or["detections"]
    assert detection["alert"] == "2026-12-01T10:12:15+00:00"
    assert detection["alertnames"] == ["AnomalyDetected"]
    [merged] = hybrid_or["alerts"]
    assert merged["alertnames"] == ["AnomalyDetected", "HighCPU"]

    lines = (directory / "detection-report.md").read_text(encoding="utf-8").splitlines()
    assert (
        "| S1 cpu | orders | — | 135 s: AnomalyDetected | 135 s: AnomalyDetected | — |"
        in lines
    )
    assert (
        "| hybrid-or | orders | 2026-12-01 10:12:15 | 2026-12-01 10:21:00 "
        "| AnomalyDetected, HighCPU | S1 |" in lines
    )


def test_window_cut_by_run_end_is_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    s7 = S1 | {
        "scenario": "S7",
        "name": "scan",
        "start": "2026-12-01T10:54:00+00:00",
        "end": "2026-12-01T10:56:00+00:00",
    }
    directory = write_run(tmp_path, RUN, labels=(s7,))

    assert evaluate_run(directory, FakePrometheus([], WATCHDOG)) == 0

    report = json.loads(
        (directory / "detection-report.json").read_text(encoding="utf-8")
    )
    assert report["truncated_windows"] == ["S7"]
    markdown = capsys.readouterr().out
    assert (
        "- Uwaga: okno wykrycia kończy się po końcu przebiegu dla: S7; alerty "
        "z początkiem po 2026-12-01 11:00:00 nie są liczone." in markdown
    )
    assert "Brak alertów." in markdown


def test_alert_active_at_window_start_is_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # AnomalyDetected frontend od 10:28 (poza oknami) trwa na starcie S6 (10:30).
    early = alert(
        "AnomalyDetected", "firing", "ml", "frontend", ("10:28:00", "10:32:00")
    )
    directory = write_run(tmp_path, RUN, labels=(S6,))

    assert evaluate_run(directory, FakePrometheus([early], WATCHDOG)) == 0

    report = json.loads(
        (directory / "detection-report.json").read_text(encoding="utf-8")
    )
    [detection] = report["detectors"]["ml"]["detections"]
    assert detection["alert"] is None
    assert detection["active_at_start"] == {
        "start": "2026-12-01T10:28:00+00:00",
        "alertnames": ["AnomalyDetected"],
    }
    assert report["detectors"]["ml"]["false_alarms"] == 1
    assert (
        "| S6 spike | frontend | — | — (aktywny od 2026-12-01 10:28:00: "
        "AnomalyDetected) | — (aktywny od 2026-12-01 10:28:00: AnomalyDetected) | — |"
        in capsys.readouterr().out.splitlines()
    )


def test_report_escapes_label_values_in_markdown_tables(tmp_path: Path) -> None:
    service = "orders\\|api\r\n<worker>"
    firing = "High[CPU]|load\r<limit>"
    pending = "High*Memory*\n& pending"
    alerts = [
        alert(firing, "firing", "ml", "orders", ("10:12:00", "10:14:00")),
        alert(firing, "firing", "ml", "frontend", ("10:28:00", "10:32:00")),
        alert(firing, "firing", "ml", service, ("10:45:00", "10:46:00")),
        alert(pending, "pending", "rules", "frontend", ("10:31:00", "10:32:00")),
    ]
    directory = write_run(tmp_path, RUN)

    assert evaluate_run(directory, FakePrometheus(alerts, WATCHDOG)) == 0

    report = json.loads(
        (directory / "detection-report.json").read_text(encoding="utf-8")
    )
    ml = report["detectors"]["ml"]
    assert ml["alerts"][-1]["service"] == service
    assert ml["detections"][0]["alertnames"] == [firing]

    lines = (directory / "detection-report.md").read_text(encoding="utf-8").splitlines()
    escaped_service = "orders&#92;&#124;api &lt;worker&gt;"
    escaped_firing = "High&#91;CPU&#93;&#124;load &lt;limit&gt;"
    escaped_pending = "High&#42;Memory&#42; &amp; pending"
    assert (
        f"| ml | {escaped_service} | 2026-12-01 10:45:00 | 2026-12-01 10:46:00 "
        f"| {escaped_firing} | fałszywy alarm |" in lines
    )
    assert (
        f"| S1 cpu | orders | — | 120 s: {escaped_firing} "
        f"| 120 s: {escaped_firing} | — |" in lines
    )
    assert (
        f"| S6 spike | frontend | — (pending: {escaped_pending}) "
        f"| — (aktywny od 2026-12-01 10:28:00: {escaped_firing}) "
        f"| — (aktywny od 2026-12-01 10:28:00: {escaped_firing}; "
        f"pending: {escaped_pending}) | — |" in lines
    )


def refuse(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("Connection refused", request=request)


@pytest.mark.parametrize(
    ("run", "labels", "handler", "message"),
    [
        (None, (S1,), FakePrometheus(ALERTS, WATCHDOG), "run.json"),
        (
            RUN | {"end": None},
            (S1,),
            FakePrometheus(ALERTS, WATCHDOG),
            "run has not finished (end is null)",
        ),
        (
            RUN,
            (S1 | {"start": "2026-12-01T09:59:00+00:00"},),
            FakePrometheus(ALERTS, WATCHDOG),
            "label S1 (2026-12-01T09:59:00+00:00 – 2026-12-01T10:14:00+00:00) "
            "is outside the run",
        ),
        (
            RUN,
            (S1,),
            FakePrometheus(ALERTS, []),
            "gap in Prometheus data coverage (Watchdog samples) between "
            "2026-12-01T09:55:00+00:00 and 2026-12-01T11:00:00+00:00",
        ),
        (
            RUN,
            (S1,),
            FakePrometheus(ALERTS, watchdog("10:30:00")),
            "gap in Prometheus data coverage (Watchdog samples) between "
            "2026-12-01T09:55:00+00:00 and 2026-12-01T10:30:00+00:00",
        ),
        (
            RUN,
            (S1,),
            FakePrometheus(
                [
                    {
                        "metric": {"alertname": "HighCPU"},
                        "values": [(clock("10:12:00"), "1")],
                    }
                ],
                WATCHDOG,
            ),
            "ALERTS series without alertstate, detector",
        ),
        (RUN, (S1,), refuse, "prometheus unreachable"),
    ],
    ids=[
        "missing-run-json",
        "unfinished-run",
        "label-outside-run",
        "no-watchdog-samples",
        "watchdog-samples-start-late",
        "invalid-alerts-series",
        "prometheus-unreachable",
    ],
)
def test_run_problem_is_reported_without_report(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    run: dict[str, str | None] | None,
    labels: tuple[dict[str, str], ...],
    handler: RequestHandler,
    message: str,
) -> None:
    directory = write_run(tmp_path, run, labels)

    assert evaluate_run(directory, handler) == 1

    assert message in capsys.readouterr().err
    assert not (directory / "detection-report.json").exists()
    assert not (directory / "detection-report.md").exists()


def test_invalid_prometheus_url_is_reported_without_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory = write_run(tmp_path, RUN)

    assert (
        main(
            ["--run", str(directory), "--prometheus-url", "http://localhost:notaport"],
            transport=httpx.MockTransport(FakePrometheus(ALERTS, WATCHDOG)),
        )
        == 1
    )

    stderr = capsys.readouterr().err
    assert "Invalid port" in stderr
    assert "Traceback" not in stderr
    assert not (directory / "detection-report.json").exists()
    assert not (directory / "detection-report.md").exists()


@pytest.mark.parametrize("filename", ["detection-report.json", "detection-report.md"])
def test_report_write_error_is_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], filename: str
) -> None:
    directory = write_run(tmp_path, RUN)
    (directory / filename).mkdir()

    assert evaluate_run(directory, FakePrometheus(ALERTS, WATCHDOG)) == 1

    captured = capsys.readouterr()
    assert filename in captured.err
    assert captured.out == ""


def test_run_directory_is_required() -> None:
    with pytest.raises(SystemExit) as exit_info:
        main([])
    assert exit_info.value.code == 2
