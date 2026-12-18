"""Reading an OTLP/JSON payload (`run-events.py otel --dry-run` prints {"traces": ..., "metrics": ...})."""
from __future__ import annotations


def resource_spans(payload: dict) -> dict:
    return payload["traces"]["resourceSpans"][0]


def spans(payload: dict) -> list[dict]:
    return resource_spans(payload)["scopeSpans"][0]["spans"]


def metrics(payload: dict) -> dict[str, dict]:
    """name -> metric."""
    return {metric["name"]: metric for metric in payload["metrics"]["resourceMetrics"][0]["scopeMetrics"][0]["metrics"]}


def metric_points(payload: dict) -> dict[str, list[dict]]:
    """name -> gauge data points."""
    return {name: metric["gauge"]["dataPoints"] for name, metric in metrics(payload).items()}


def attributes(item: dict) -> dict:
    """{key: value} of a span's or data point's attribute list (the value's single typed field)."""
    return {attr["key"]: list(attr["value"].values())[0] for attr in item["attributes"]}
