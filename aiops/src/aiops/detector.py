"""Detektor anomalii w klastrze (T24).

Po rozgrzewce od startu procesu trenuje model każdej usługi i co 30 s ocenia
ostatni krok. Udostępnia metryki Prometheusa i przy przejściu w anomalię loguje
analizę ze zdarzeniami z Lokiego. Kontrakt: docs/architektura.md, „Detektor (T24)”.
"""

import json
import logging
import math
import os
import signal
import sys
import time
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from threading import Thread
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server
from wsgiref.types import StartResponse, WSGIEnvironment

import pandas as pd
from observability import setup_logging
from prometheus_client import CollectorRegistry, Counter, Gauge, make_wsgi_app
from prometheus_client.exposition import ThreadingWSGIServer

from aiops.features import SERVICES, STEP_SECONDS, fetch_features
from aiops.loki import LogEntry, LokiClient, LokiError
from aiops.model import (
    DETECTORS,
    MIN_TRAIN_ROWS,
    STEP,
    TRAIN_WINDOW_ENV,
    Z_MIN_HISTORY,
    ZSCORE_HISTORY,
    Detector,
    largest_zscores,
    make_detector,
    train_window,
    warmup,
)
from aiops.prometheus import PrometheusClient, PrometheusError

SERVICE_NAME = "anomaly-detector"
PORT = 8080
DETECTOR_ENV = "DETECTOR"
DEFAULT_DETECTOR = "zscore"
PROMETHEUS_URL_ENV = "PROMETHEUS_URL"
DEFAULT_PROMETHEUS_URL = "http://prometheus-operated.monitoring.svc:9090"
LOKI_URL_ENV = "LOKI_URL"
DEFAULT_LOKI_URL = "http://loki.monitoring.svc:3100"
# Limity operacji I/O nie wyznaczają maksymalnego czasu kroku. Jeśli krok się
# zatrzyma, ważność poprzedniej flagi ogranicza znacznik czasu oceny, nie scrape.
PROMETHEUS_TIMEOUT_SECONDS = 1.5
LOKI_TIMEOUT_SECONDS = 5.0
# Z-score wymaga poprzednich 30 min cech; IsolationForest ocenia wiersze niezależnie.
# Issue mówi o 5 min, docs/detekcja.md o 30 min dla z-score.
SCORING_HISTORY = {"isolation-forest": pd.Timedelta(0), "zscore": ZSCORE_HISTORY}
# Z-score przed pierwszym wynikiem wymaga dodatkowo Z_MIN_HISTORY wcześniejszych kroków.
MIN_WINDOW = {
    "isolation-forest": MIN_TRAIN_ROWS * STEP,
    "zscore": (Z_MIN_HISTORY + MIN_TRAIN_ROWS) * STEP,
}
EVENTS_LOOKBACK = pd.Timedelta(minutes=10)
EVENTS_LIMIT = 5
EVENT_FIELDS = ("kind", "name", "reason", "count", "msg")
_MAX_EVENT_LINE = 16 * 1024

logger = logging.getLogger(__name__)


def events_query(service: str) -> str:
    """Zapytanie o zdarzenia Warning zasobów wskazanej usługi w shop."""

    return (
        '{job="loki.source.kubernetes_events", namespace="shop"} | json | type="Warning"'
        f' | name=~"{service}-.*"'
    )


def check_window(detector: str, window: pd.Timedelta) -> None:
    """Sprawdza, czy okno mieści minimum kroków potrzebnych do treningu modelu."""

    seconds = int(window.total_seconds())
    if window % STEP != pd.Timedelta(0):
        raise ValueError(f"{seconds}s is not a multiple of {STEP_SECONDS}s")

    minimum = MIN_WINDOW[detector]
    if window < minimum:
        needed = int(minimum.total_seconds())
        raise ValueError(f"{seconds}s is shorter than {needed}s needed by {detector}")


class Metrics:
    """Rejestr metryk detektora, od startu z seriami dla obu usług."""

    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.score = Gauge(
            "aiops_anomaly_score",
            "Wynik anomalii ostatniego kroku (większy = bardziej anomalny); NaN bez wyniku",
            ["service"],
            registry=self.registry,
        )
        self.threshold = Gauge(
            "aiops_anomaly_threshold",
            "Próg wyniku z rozgrzewki; NaN przed treningiem",
            ["service"],
            registry=self.registry,
        )
        self.anomaly = Gauge(
            "aiops_anomaly",
            "1 = wynik ostatniego kroku powyżej progu",
            ["service"],
            registry=self.registry,
        )
        self.model_ready = Gauge(
            "aiops_model_ready",
            "1 = model usługi wytrenowany",
            ["service"],
            registry=self.registry,
        )
        self.evaluated_at = Gauge(
            "aiops_last_evaluation_timestamp_seconds",
            "Czas (unix, s) ostatniego kroku, w którym detektor ocenił co najmniej "
            "jedną usługę na świeżych cechach; 0 przed pierwszą oceną",
            registry=self.registry,
        )
        self.errors = Counter(
            "aiops_scoring_errors",
            "Błędy pobierania cech i zdarzeń oraz nieudane treningi",
            registry=self.registry,
        )
        for service in SERVICES:
            self.score.labels(service).set(math.nan)
            self.threshold.labels(service).set(math.nan)
            self.anomaly.labels(service).set(0)
            self.model_ready.labels(service).set(0)


class DetectorService:
    """Trenuje osobno dla każdej usługi i publikuje ocenę ostatniego kroku."""

    def __init__(
        self,
        prometheus: PrometheusClient,
        loki: LokiClient,
        metrics: Metrics,
        *,
        detector: str,
        window: pd.Timedelta,
        started: datetime,
    ) -> None:
        self._prometheus = prometheus
        self._loki = loki
        self._metrics = metrics
        self._detector = detector
        self._window = window
        self._train_at = started + window
        self._history = SCORING_HISTORY[detector]
        self._models: dict[str, Detector] = {}
        self._anomalous = dict.fromkeys(SERVICES, False)

    def step(self, now: datetime) -> None:
        """Pobiera cechy wspólne dla treningu i oceny, potem wzbogaca nowe anomalie."""

        training = now >= self._train_at and len(self._models) < len(SERVICES)
        if not training and not self._models:
            return

        span = max(self._window, self._history) if training else self._history
        try:
            frame = fetch_features(self._prometheus, now - span, now)
        except PrometheusError as exc:
            self._metrics.errors.inc()
            logger.error("prometheus query failed: %s", exc)
            for service in self._models:
                self._metrics.score.labels(service).set(math.nan)
                self._metrics.anomaly.labels(service).set(0)
                self._anomalous[service] = False
            return

        # Nieskończoność traktujemy jak brak ewaluacji reguły, tak samo jak NaN.
        frame.replace([math.inf, -math.inf], math.nan, inplace=True)
        pending: list[tuple[str, Detector, pd.DataFrame, float]] = []
        evaluated = False
        for service in SERVICES:
            features = frame.xs(service, level="service")
            model = self._models.get(service)
            if model is None and training:
                model = self._train(service, features)
            if model is None:
                continue

            scored = (
                features.loc[features.index[-1] - self._history :]
                if span > self._history
                else features
            )
            onset = self._score(service, model, scored)
            if onset is not None:
                pending.append((service, model, scored, onset))
            evaluated = True

        # Wzbogacanie logów w Lokim nie może opóźniać publikacji oceny drugiej usługi.
        if evaluated:
            self._metrics.evaluated_at.set(now.timestamp())
        for service, model, scored, score in pending:
            self._log_anomaly(service, model, scored, score, now)

    def _train(self, service: str, features: pd.DataFrame) -> Detector | None:
        rows = warmup(features.loc[features.index[-1] - self._window :], self._window)
        try:
            model = make_detector(self._detector).fit(rows)
        except ValueError as exc:
            self._metrics.errors.inc()
            logger.warning(
                "training %s failed, retrying in %d s: %s", service, STEP_SECONDS, exc
            )
            return None

        self._models[service] = model
        self._metrics.threshold.labels(service).set(model.threshold)
        self._metrics.model_ready.labels(service).set(1)
        logger.info(
            "model ready: %s, threshold %.4f from %d warm-up scores",
            service,
            model.threshold,
            model.train_rows,
        )

        return model

    def _score(
        self, service: str, model: Detector, scored: pd.DataFrame
    ) -> float | None:
        """Publikuje wynik i zwraca go do analizy tylko przy przejściu w anomalię."""

        score = float(model.score(scored).iloc[-1])
        flag = score > model.threshold
        onset = flag and not self._anomalous[service]
        self._metrics.score.labels(service).set(score)
        self._metrics.anomaly.labels(service).set(int(flag))
        self._anomalous[service] = flag

        return score if onset else None

    def _log_anomaly(
        self,
        service: str,
        model: Detector,
        scored: pd.DataFrame,
        score: float,
        now: datetime,
    ) -> None:
        top = largest_zscores(model.zscores(scored).iloc[-1])
        latest = scored.iloc[-1]
        try:
            entries = self._loki.query_range(
                events_query(service), now - EVENTS_LOOKBACK, now, EVENTS_LIMIT
            )
        except LokiError as exc:
            self._metrics.errors.inc()
            logger.error("loki query failed: %s", exc)
            events = None
        else:
            events = [_event(entry) for entry in entries]

        logger.warning(
            "anomaly detected: %s",
            service,
            extra={
                "fields": {
                    "target": service,
                    "detector": self._detector,
                    "score": score,
                    "threshold": model.threshold,
                    "top_features": [
                        {"feature": name, "value": float(latest[name]), "z": float(z)}
                        for name, z in top.items()
                    ],
                    "events": events,
                }
            },
        )


def _event_scalar(value: object) -> str | int | float | bool | None:
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return value if isinstance(value, (str, int, bool)) else None


def _event(entry: LogEntry) -> dict[str, object]:
    event: object = None
    if len(entry.line) <= _MAX_EVENT_LINE:
        try:
            event = json.loads(entry.line)
        except (ValueError, RecursionError):
            event = None

    fields: dict[str, object] = {"ts": entry.timestamp.isoformat()}
    if isinstance(event, dict):
        for key in EVENT_FIELDS:
            fields[key] = _event_scalar(event.get(key))
    else:
        for key in EVENT_FIELDS:
            fields[key] = None
        fields["msg"] = entry.line[:_MAX_EVENT_LINE]
    return fields


class _QuietHandler(WSGIRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        """Nie zapisuje zwykłych logów HTTP sond i scrape'u poza kontraktem JSON."""


def serve(registry: CollectorRegistry, port: int = PORT) -> WSGIServer:
    """Uruchamia serwer metryk i sondy w wątku niezależnym od pętli detektora."""

    metrics_app = make_wsgi_app(registry)

    def app(environ: WSGIEnvironment, start_response: StartResponse) -> Iterable[bytes]:
        path = environ["PATH_INFO"]
        if path == "/metrics":
            return metrics_app(environ, start_response)
        if path == "/healthz":
            start_response("200 OK", [("Content-Type", "application/json")])
            return [b'{"status": "ok"}']

        start_response("404 Not Found", [("Content-Type", "text/plain")])
        return [b""]

    server = make_server(
        "", port, app, ThreadingWSGIServer, handler_class=_QuietHandler
    )
    Thread(target=server.serve_forever, daemon=True).start()

    return server


def main(environ: Mapping[str, str] | None = None) -> int:
    """Uruchamia detektor; przy niepoprawnej konfiguracji zwraca kod 2."""

    env = os.environ if environ is None else environ
    setup_logging(SERVICE_NAME)
    try:
        window = train_window(env)
    except ValueError as exc:
        logger.error("%s: %s", TRAIN_WINDOW_ENV, exc)
        return 2

    name = env.get(DETECTOR_ENV, DEFAULT_DETECTOR)
    if name not in DETECTORS:
        logger.error(
            "%s: expected one of %s, got %r", DETECTOR_ENV, ", ".join(DETECTORS), name
        )
        return 2

    try:
        check_window(name, window)
    except ValueError as exc:
        logger.error("%s: %s", TRAIN_WINDOW_ENV, exc)
        return 2

    # PID 1 bez własnej obsługi ignoruje SIGTERM, więc rollout czekałby cały
    # terminationGracePeriodSeconds. SystemExit zamyka klientów i serwer metryk.
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(0))

    metrics = Metrics()
    prometheus_url = env.get(PROMETHEUS_URL_ENV, DEFAULT_PROMETHEUS_URL)
    loki_url = env.get(LOKI_URL_ENV, DEFAULT_LOKI_URL)
    with serve(metrics.registry) as server:
        try:
            started = datetime.now(UTC)
            logger.info(
                "started: detector %s, TRAIN_WINDOW %ds, training at %s",
                name,
                window.total_seconds(),
                (started + window).isoformat(),
            )
            with (
                PrometheusClient(
                    prometheus_url, timeout=PROMETHEUS_TIMEOUT_SECONDS
                ) as prometheus,
                LokiClient(loki_url, timeout=LOKI_TIMEOUT_SECONDS) as loki,
            ):
                service = DetectorService(
                    prometheus,
                    loki,
                    metrics,
                    detector=name,
                    window=window,
                    started=started,
                )
                while True:
                    tick = time.monotonic()
                    service.step(datetime.now(UTC))
                    time.sleep(max(0.0, STEP_SECONDS - (time.monotonic() - tick)))
        finally:
            server.shutdown()


if __name__ == "__main__":
    sys.exit(main())
