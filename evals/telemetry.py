"""Eval scores as OpenTelemetry: metrics for Prometheus, one log record per score for Loki, over OTLP/HTTP JSON.

When a session ends with scores, `send` exports them, if telemetry is on: `OTEL_EXPORTER_OTLP_ENDPOINT` is set, or
`QR_EVAL_TELEMETRY=1` (then the local stack, http://localhost:4318). `OTEL_EXPORTER_OTLP_HEADERS` (`k=v,k2=v2`)
carries a hosted backend's token, so switching from the local stack to a hosted Grafana is two environment
variables. An unreachable backend never fails the evals: the scores are in the report either way.

Metrics (gauges, one point per suite, task and metric; the last value wins): `qr.eval.score` (mean over the trials),
`qr.eval.pass_rate`, `qr.eval.pass_k` (1 when every trial passed), `qr.eval.trials`. The data-point attributes are
`qr.suite`, `qr.task`, `qr.metric`, `qr.mode` (Prometheus labels `qr_suite`, ...). The commit is not a label, so a
new commit does not start new series: it is on the logs, where the dashboard reads it for annotations.

Logs: one record per score (trial-level, body = the reason) and one per run (body "eval run", with the commit,
mode, trials and the failure count). The service is `quality-runner-evals`, apart from the runs' own telemetry.
"""
from __future__ import annotations

import logging
import os
import time

from _otel import SCOPE, headers_from_env, otlp_attributes, payloads, post

from evals.scoring import Scorecard

log = logging.getLogger("qr.evals")

SERVICE = "quality-runner-evals"
LOCAL = "http://localhost:4318"
METRICS = ("qr.eval.score", "qr.eval.pass_rate", "qr.eval.pass_k", "qr.eval.trials")


def endpoint(env: dict | None = None) -> str | None:
    """Where to send, None when telemetry is off."""
    env = os.environ if env is None else env
    if env.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return env["OTEL_EXPORTER_OTLP_ENDPOINT"].rstrip("/")
    return LOCAL if env.get("QR_EVAL_TELEMETRY") == "1" else None


def build(card: Scorecard, run_id: str, commit: str, now_ns: int) -> tuple[dict, dict]:
    """(metrics payload, logs payload) for a session's scores."""
    stamp = str(now_ns)
    series: dict[str, list[dict]] = {name: [] for name in METRICS}
    for key, row in card.summary().items():
        suite, task, metric = key.split("/", 2)
        attributes = otlp_attributes({"qr.suite": suite, "qr.task": task, "qr.metric": metric, "qr.mode": card.mode})
        for name, value in zip(METRICS, (row["mean"], row["pass_rate"], 1.0 if row["pass_k"] else 0.0, row["trials"]),
                               strict=True):
            series[name].append({"timeUnixNano": stamp, "asDouble": float(value), "attributes": attributes})
    metrics = [{"name": name, "unit": "", "gauge": {"dataPoints": points}} for name, points in series.items()]
    _, metrics_payload = payloads(SERVICE, {}, [], metrics)
    records = [{"timeUnixNano": stamp, "severityText": "INFO" if score.success else "WARN", "body": {"stringValue": score.reason or "ok"},
                "attributes": otlp_attributes({"qr.run": run_id, "qr.commit": commit, "qr.mode": card.mode, "qr.suite": score.suite,
                                               "qr.task": score.task, "qr.metric": score.metric, "qr.trial": score.trial,
                                               "qr.agent": score.agent, "qr.score": score.score, "qr.success": score.success})}
               for score in card.scores]
    failed = sum(not score.success for score in card.scores)
    records.append({"timeUnixNano": stamp, "severityText": "INFO", "body": {"stringValue": "eval run"},
                    "attributes": otlp_attributes({"qr.run": run_id, "qr.commit": commit, "qr.mode": card.mode,
                                                   "qr.trials": card.trials, "qr.failed": failed})})
    resource = {"attributes": otlp_attributes({"service.name": SERVICE})}
    logs_payload = {"resourceLogs": [{"resource": resource, "scopeLogs": [{"scope": SCOPE, "logRecords": records}]}]}
    return metrics_payload, logs_payload


def send(card: Scorecard, run_id: str, commit: str, timeout: float = 5) -> str:
    """Export the session's scores; returns what happened, in one line. Never raises."""
    url = endpoint()
    if url is None:
        return "telemetry off (set OTEL_EXPORTER_OTLP_ENDPOINT, or QR_EVAL_TELEMETRY=1 for the local stack)"
    metrics, logs = build(card, run_id, commit, time.time_ns())
    headers = headers_from_env("OTEL_EXPORTER_OTLP_HEADERS")
    try:
        post(url + "/v1/metrics", metrics, headers, timeout)
        post(url + "/v1/logs", logs, headers, timeout)
    except Exception as error:                     # the scores are in the report; telemetry only mirrors them
        log.warning("eval telemetry not sent to %s: %s", url, error)
        return f"telemetry not sent to {url}: {error}"
    return f"telemetry sent to {url}: {len(card.summary())} series, {len(card.scores)} scores"
