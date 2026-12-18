"""Observability: check-script and guard rows in the run events, the OTLP export (run-events.py otel), and the Grafana
dashboard against what the export sends."""
import json
import re

import normalize
import pytest
from helpers import REPO, run_script
from support.otlp import attributes, metrics, resource_spans, spans

SCRIPT = "run-events.py"
CHECK_GATE_REPORT = "python3 scripts/checks/check-gate-report.py --file /tmp/r.md"
EXPORTED_METRICS = ["qr.tokens", "qr.cost.api_equivalent", "qr.phase.duration", "qr.gates", "qr.agents", "qr.checks",
                    "qr.check.failures", "qr.guard.blocks", "qr.compactions"]
DASHBOARD = json.loads((REPO / "observability" / "grafana" / "quality-runner.json").read_text(encoding="utf-8"))
PANELS = [panel for panel in DASHBOARD["panels"] if panel.get("type") != "row"]
OTEL_SOURCE = (REPO / "skills" / "quality-runner" / "scripts" / "lib" / "_otel.py").read_text(encoding="utf-8")


def otel(root, journal, home, *args):
    return run_script(SCRIPT, ["otel", str(journal), *args], cwd=root,
                      env={"QUALITY_RUNNER_HOME": str(home), "QR_OTLP_HEADERS": "Authorization=Bearer%20t0k"})


def exprs(panel):
    return [target.get("expr") or "" for target in panel.get("targets", [])]


def panel_id(panel):
    return panel["title"]


# --- check and guard rows ------------------------------------------------------------------------------------

def test_a_failed_check_is_recorded_with_exit_status_and_reason(recorder):
    recorder.write_journal()
    recorder.shell(CHECK_GATE_REPORT, failed=True,
                   error='Exit code 2\n{"gate": "check-gate-report", "status": "violation"}\nmain part 17 lines > 15')
    recorder.shell(CHECK_GATE_REPORT, stdout='{\n "gate": "check-gate-report",\n "status": "pass",\n "violations": []\n}')
    recorder.shell("python3 scripts/checks/check-context.py check --feature X", actor="context-collector", actor_id="a1",
                   failed=True, error="Exit code 1\nTraceback (most recent call last):\nKeyError: 'items'")
    recorder.send("turn.end", text="ok")
    checks = [row for row in recorder.rows() if row["ev"] == "check"]
    summary = json.loads(recorder.command("show", str(recorder.journal), "--json")[1])

    assert [(row["script"], row.get("exit"), row.get("status")) for row in checks] == \
        [("check-gate-report.py", 2, "violation"), ("check-gate-report.py", 0, "pass"), ("check-context.py", 1, "error")]
    assert checks[0]["reason"] == "main part 17 lines > 15"
    assert (checks[2]["sub"], checks[2]["by"], checks[2]["reason"]) == ("check", "context-collector", "KeyError: 'items'")
    assert summary["checks"]["check-gate-report.py"] == {"runs": 2, "failed": 1, "last": "pass"}
    assert summary["checks"]["check-context.py"]["failed"] == 1


def test_other_shell_calls_make_no_check_row(recorder):
    recorder.write_journal()
    recorder.shell("ls scripts/ && cat notes.py")
    recorder.send("turn.end", text="ok")

    assert [row for row in recorder.rows() if row["ev"] == "check"] == []


def test_guard_block_row(recorder):
    recorder.write_journal()
    code, _, err = recorder.send("guard.block", data={
        "gates": ["live-executor-guard.py"], "tool": "mcp__playwright__browser_click",
        "reason": "the browser belongs to the card executor; password=hunter2"})
    recorder.send("turn.end", text="ok")
    guard_row = next(row for row in recorder.rows() if row["ev"] == "guard")

    assert code == 0, err
    assert (guard_row["gates"], guard_row["tool"]) == (["live-executor-guard.py"], "mcp__playwright__browser_click")
    assert "hunter2" not in guard_row["reason"]
    assert "live-executor-guard.py: 1" in recorder.command("show", str(recorder.journal))[1]


def test_record_guard_sends_a_guard_block_event(monkeypatch):
    sent = []
    monkeypatch.setattr(normalize, "run_script", lambda script, args, event: sent.append((script, event)) or (0, "", ""))
    normalize.record_guard({"schema": 1, "session_id": "s", "cwd": "/x", "ts": "t", "actor": "main", "tool": {"name": "Write"}},
                           ["gate-wait-hook.py"], "a gate is open", "Write")
    normalize.record_guard({"session_id": "s"}, [], "nothing")                 # no gate -> nothing sent

    assert len(sent) == 1
    script, event = sent[0]
    assert (script, event["kind"], event["data"]["gates"], event["data"]["tool"]) == \
        ("run-events.py", "guard.block", ["gate-wait-hook.py"], "Write")
    assert "tool" not in {key for key in event if key != "data"}


# --- the export ----------------------------------------------------------------------------------------------

def test_dry_run_builds_the_span_tree(export_project, tmp_path):
    root, journal = export_project(enabled="no")
    code, out, err = otel(root, journal, tmp_path / "home", "--phase", "P2", "--dry-run")
    payload = json.loads(out)
    by_name = {span["name"]: span for span in spans(payload)}
    gate = by_name["gate"]

    assert code == 0, err
    assert {"key": "service.name", "value": {"stringValue": "quality-runner"}} in resource_spans(payload)["resource"]["attributes"]
    assert sorted(span["name"] for span in spans(payload)) == sorted(
        ["phase P1", "sub-agent code-mapper", "check check-gate-report.py", "turn", "turn", "commit", "guard block", "gate"])
    assert by_name["sub-agent code-mapper"]["parentSpanId"] == by_name["phase P1"]["spanId"]
    assert by_name["check check-gate-report.py"]["status"]["code"] == 2
    assert len({span["traceId"] for span in spans(payload)}) == 1
    assert int(gate["endTimeUnixNano"]) - int(gate["startTimeUnixNano"]) == 5 * 60 * 10**9      # waited 5 min
    assert "/quality-runner X web" not in out                                                     # no prompt text


def test_the_open_phase_is_sent_with_final(export_project, tmp_path):
    root, journal = export_project(enabled="no")
    by_name = {span["name"]: span for span in spans(json.loads(otel(root, journal, tmp_path / "home", "--phase", "P2", "--dry-run")[1]))}
    final = json.loads(otel(root, journal, tmp_path / "home", "--phase", "P2", "--dry-run", "--final")[1])
    phase2 = [span for span in spans(final) if span["name"] == "phase P2"]

    assert "run 2026-12-11-orders-web" not in by_name                                             # only with --final
    assert by_name["guard block"]["parentSpanId"] == phase2[0]["spanId"]


@pytest.mark.parametrize("name", EXPORTED_METRICS)
def test_dry_run_exports_the_metric(export_project, tmp_path, name):
    root, journal = export_project(enabled="no")

    assert name in metrics(json.loads(otel(root, journal, tmp_path / "home", "--phase", "P2", "--dry-run")[1]))


def test_tokens_are_split_by_phase(export_project, tmp_path):
    root, journal = export_project(enabled="no")
    tokens = metrics(json.loads(otel(root, journal, tmp_path / "home", "--phase", "P2", "--dry-run")[1]))["qr.tokens"]

    assert {attributes(point).get("qr.phase") for point in tokens["gauge"]["dataPoints"]} == {"P1", "P2"}


def test_send_then_only_new_spans(export_project, otlp_receiver, tmp_path):
    root, journal = export_project()
    code, out, err = otel(root, journal, tmp_path / "home", "--phase", "P2")
    first = json.loads(out)
    paths_after_first = otlp_receiver.paths()
    final = json.loads(otel(root, journal, tmp_path / "home", "--phase", "P2", "--final")[1])
    root_span = otlp_receiver.received[2][1]["resourceSpans"][0]["scopeSpans"][0]["spans"][-1]

    assert code == 0, err
    assert (first["status"], first["spans"]) == ("sent", 8)                  # not the open phase P2
    assert paths_after_first == ["/v1/traces", "/v1/metrics"]
    assert otlp_receiver.received[0][2] == "Bearer t0k"
    assert final["spans"] == 2                                               # the closed phase P2 and the run span
    assert root_span["name"].startswith("run ")
    assert "parentSpanId" not in root_span


def test_disabled_is_a_status(export_project, otlp_receiver, tmp_path):
    root, journal = export_project(enabled="no")
    code, out, _ = otel(root, journal, tmp_path / "home", "--phase", "P1")

    assert (code, json.loads(out)["status"]) == (0, "disabled")
    assert otlp_receiver.received == []


def test_unreachable_is_a_status_and_nothing_is_remembered_as_sent(export_project, tmp_path):
    root, journal = export_project(endpoint="http://127.0.0.1:9", timeout_s=1, name="r", pricing=False)
    code, out, err = otel(root, journal, tmp_path / "home", "--phase", "P1")
    again = json.loads(otel(root, journal, tmp_path / "home", "--phase", "P1")[1])

    assert (code, json.loads(out)["status"]) == (0, "failed")
    assert "the run goes on" in err
    assert again["status"] == "failed"


# --- the dashboard -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("panel", PANELS, ids=panel_id)
def test_every_qr_metric_queried_is_exported(panel):
    sent = {name.replace(".", "_") for name in re.findall(r'point\("([\w.]+)"', OTEL_SOURCE)}
    queried = {metric for expr in exprs(panel) for metric in re.findall(r"\b(qr_[a-z_]+)\{", expr)}

    assert queried <= sent, f"{panel['title']}: {sorted(queried - sent)} not exported by _otel.py"


@pytest.mark.parametrize("panel", [panel for panel in PANELS if panel["type"] == "table" and panel["datasource"]["type"] == "prometheus"],
                         ids=panel_id)
def test_tables_name_their_columns(panel):
    organize = [step for step in panel.get("transformations", []) if step["id"] == "organize"]

    assert organize, "a table without an organize step shows Grafana's raw `Value` column"
    assert any(column.startswith("Value") for column in organize[0]["options"]["renameByName"]), "the value column needs a name"
    assert organize[0]["options"]["excludeByName"].get("Time")
    assert panel.get("description")


@pytest.mark.parametrize("panel", [panel for panel in PANELS
                                   if any("qr_cost_api_equivalent" in expr or "claude_code_" in expr for expr in exprs(panel))],
                         ids=panel_id)
def test_empty_panels_say_why(panel):
    assert panel["fieldConfig"]["defaults"].get("noValue")


@pytest.mark.parametrize("panel", [panel for panel in PANELS if any("claude_code_" in expr for expr in exprs(panel))], ids=panel_id)
def test_claude_code_counters_use_rate_interval(panel):
    assert [expr for expr in exprs(panel) if "claude_code_" in expr and "$__interval]" in expr] == []


def test_claude_code_metrics_setup_is_cumulative():
    readme = (REPO / "observability" / "README.md").read_text(encoding="utf-8")

    assert '"OTEL_EXPORTER_OTLP_METRICS_TEMPORALITY_PREFERENCE": "cumulative"' in readme
