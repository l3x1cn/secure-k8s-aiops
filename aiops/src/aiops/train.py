"""Trening detektora na rozgrzewce z pliku Parquet (T23), bez zapisu modelu.

`uv run python -m aiops.train --data aiops/data/<nazwa>.parquet [--detector zscore]
[--percentile 95]`. Rozgrzewka: pierwsze TRAIN_WINDOW danych każdej usługi (zmienna
środowiska, domyślnie 30m). Wypisuje JSON z oknem, liczbą wyników i progiem każdej usługi.
"""

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from aiops.model import (
    DETECTORS,
    THRESHOLD_PERCENTILE,
    TRAIN_WINDOW_ENV,
    load_features,
    train_services,
    train_window,
    warmup,
)


def add_model_arguments(parser: argparse.ArgumentParser) -> None:
    """Opcje wspólne dla aiops.train i aiops.score."""

    parser.add_argument(
        "--data",
        type=Path,
        required=True,
        help="ramka cech z aiops.export, np. aiops/data/t23-s1-s7.parquet",
    )
    parser.add_argument(
        "--detector",
        choices=DETECTORS,
        default=DETECTORS[0],
        help="isolation-forest (model T23, domyślny) albo zscore (kroczący z-score)",
    )
    parser.add_argument(
        "--percentile",
        type=_percentile,
        default=THRESHOLD_PERCENTILE,
        help=f"percentyl wyników z rozgrzewki jako próg (domyślnie {THRESHOLD_PERCENTILE})",
    )


def _percentile(value: str) -> float:
    try:
        number = float(value)
    except ValueError:
        number = float("nan")
    if not 0 < number <= 100:
        raise argparse.ArgumentTypeError(
            f"expected a percentile in (0, 100], got {value!r}"
        )
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m aiops.train",
        description=f"Trening detektora na rozgrzewce ({TRAIN_WINDOW_ENV}, domyślnie 30m).",
    )
    add_model_arguments(parser)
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
        detectors = train_services(frame, args.detector, window, args.percentile)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1

    services = {}
    for service, detector in detectors.items():
        rows = warmup(frame.xs(service, level="service"), window)
        services[service] = {
            "from": rows.index[0].isoformat(),
            "to": rows.index[-1].isoformat(),
            "rows": detector.train_rows,
            "threshold": detector.threshold,
        }

    summary = {
        "data": str(args.data),
        "detector": args.detector,
        "percentile": args.percentile,
        "train_window_seconds": int(window.total_seconds()),
        "services": services,
    }
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
