"""Eval telemetry: off unless asked for, the scores as OTLP metrics and logs, a hosted backend's token from the
environment, an unreachable backend never fails the evals; and a dashboard that queries only what is sent."""
import json
import re

import pytest
from helpers import REPO

from evals.scoring import Score, Scorecard
from evals.telemetry import LOCAL, METRICS, SERVICE, build, endpoint, send

DASHBOARD = json.loads((REPO / "observability" / "grafana" / "evals.json").read_text(encoding="utf-8"))
PANELS = [panel for panel in DASHBOARD["panels"] if panel["type"] != "row"]
CARD = Scorecard("real", 2, [
    Score("step0", "lib-31", 1, "real", "Context recall", 1.0, 1.0, True, "ok"),
    Score("step0", "lib-31", 2, "real", "Context recall", 0.9, 1.0, False, "not read: comments 11-14 of 14 on LIB-31")])


def attributes(item):
    return {entry["key"]: next(iter(entry["value"].values())) for entry in item["attributes"]}


@pytest.mark.parametrize(("env", "url"), [
    ({}, None),
    ({"OTEL_EXPORTER_OTLP_ENDPOINT": ""}, None),                     # an unset GitHub secret arrives as ""
    ({"QR_EVAL_TELEMETRY": "1"}, LOCAL),
    ({"QR_EVAL_TELEMETRY": "1", "OTEL_EXPORTER_OTLP_ENDPOINT": "https://otlp.example.net/otlp/"}, "https://otlp.example.net/otlp"),
], ids=["off-by-default", "empty-endpoint-is-off", "local-stack", "endpoint-wins"])
def test_endpoint(env, url):
    assert endpoint(env) == url


def test_metrics_carry_the_summary_with_labels_and_no_commit():
    metrics, _ = build(CARD, "2026-12-19T19-00-00Z", "abc1234", 1)
    series = {metric["name"]: metric["gauge"]["dataPoints"] for metric in metrics["resourceMetrics"][0]["scopeMetrics"][0]["metrics"]}

    assert tuple(series) == METRICS
    assert {name: points[0]["asDouble"] for name, points in series.items()} == \
           {"qr.eval.score": 0.95, "qr.eval.pass_rate": 0.5, "qr.eval.pass_k": 0.0, "qr.eval.trials": 2.0}
    assert attributes(series["qr.eval.score"][0]) == {"qr.suite": "step0", "qr.task": "lib-31", "qr.metric": "Context recall", "qr.mode": "real"}
    assert attributes(metrics["resourceMetrics"][0]["resource"])["service.name"] == SERVICE


def test_logs_carry_each_score_and_the_run():
    _, logs = build(CARD, "2026-12-19T19-00-00Z", "abc1234", 1)
    records = logs["resourceLogs"][0]["scopeLogs"][0]["logRecords"]

    assert [(record["severityText"], record["body"]["stringValue"]) for record in records] == [
        ("INFO", "ok"), ("WARN", "not read: comments 11-14 of 14 on LIB-31"), ("INFO", "eval run")]
    assert attributes(records[1])["qr.success"] is False
    assert (attributes(records[1])["qr.trial"], attributes(records[1])["qr.commit"]) == ("2", "abc1234")
    assert (attributes(records[2])["qr.failed"], attributes(records[2])["qr.run"]) == ("1", "2026-12-19T19-00-00Z")


def test_send_posts_metrics_then_logs_with_the_token(otlp_receiver, monkeypatch):
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", otlp_receiver.url)
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_HEADERS", "Authorization=Bearer%20t0k")

    assert send(CARD, "run-1", "abc1234") == f"telemetry sent to {otlp_receiver.url}: 1 series, 2 scores"
    assert [(path, token) for path, _, token in otlp_receiver.received] == [("/v1/metrics", "Bearer t0k"), ("/v1/logs", "Bearer t0k")]


def test_telemetry_off_sends_nothing(otlp_receiver, monkeypatch):
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    monkeypatch.delenv("QR_EVAL_TELEMETRY", raising=False)

    assert send(CARD, "run-1", "abc1234").startswith("telemetry off")
    assert otlp_receiver.received == []


def test_an_unreachable_backend_does_not_fail_the_evals(closed_port, monkeypatch):
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", f"http://127.0.0.1:{closed_port}")

    assert send(CARD, "run-1", "abc1234", timeout=1).startswith(f"telemetry not sent to http://127.0.0.1:{closed_port}")


@pytest.mark.parametrize("panel", PANELS, ids=lambda panel: panel["title"])
def test_every_metric_a_panel_queries_is_sent(panel):
    queried = {metric for target in panel["targets"] for metric in re.findall(r"\b(qr_eval_[a-z_]+)\{", target["expr"])}

    assert queried <= {name.replace(".", "_") for name in METRICS}


@pytest.mark.parametrize("panel", PANELS, ids=lambda panel: panel["title"])
def test_every_panel_says_what_it_shows_and_why_it_is_empty(panel):
    assert panel["description"]
    assert panel["fieldConfig"]["defaults"]["noValue"]
    assert panel["datasource"]["uid"] in ("${prom}", "${loki}")      # imports into a hosted Grafana unchanged


@pytest.mark.parametrize("panel", [panel for panel in PANELS if panel["type"] == "table"], ids=lambda panel: panel["title"])
def test_tables_name_their_columns(panel):
    organize = next(step for step in panel["transformations"] if step["id"] == "organize")["options"]

    assert organize["excludeByName"]["Time"]
    assert {"Value #A", "Value #B"} <= set(organize["renameByName"])


def test_the_local_stack_loads_the_dashboard():
    compose = (REPO / "observability" / "docker-compose.yml").read_text(encoding="utf-8")

    assert "./grafana/evals.json:/otel-lgtm/grafana/conf/provisioning/dashboards/custom/evals.json:ro" in compose
