"""Observability: check-script and guard rows in the run events, and the OTLP export (run-events.py otel)."""
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from helpers import REPO, make_project, run_script, write  # noqa: E402
from test_run_events import Base  # noqa: E402

SCRIPT = "run-events.py"
RUNS = "qa-work/quality-runner/runs"


class CheckAndGuardRows(Base):
    def shell(self, cmd, failed=False, stdout="", stderr="", error=None, **kw):
        tool = {"name": "Bash", "kind": "shell", "input": {"command": cmd}}
        if failed:
            tool["error"] = error or "Exit code 2"
            return self.send("tool.failed", tool=tool, **kw)
        tool["output"] = {"stdout": stdout, "stderr": stderr}
        return self.send("tool.after", tool=tool, **kw)

    def test_a_failed_check_is_recorded_with_exit_status_and_reason(self):
        self.write_journal()
        self.shell("python3 scripts/checks/check-gate-report.py --file /tmp/r.md", failed=True,
                   error='Exit code 2\n{"gate": "check-gate-report", "status": "violation"}\nmain part 17 lines > 15')
        self.shell("python3 scripts/checks/check-gate-report.py --file /tmp/r.md",
                   stdout='{\n "gate": "check-gate-report",\n "status": "pass",\n "violations": []\n}')
        self.shell("python3 scripts/checks/check-context.py check --feature X", actor="context-collector", actor_id="a1",
                   failed=True, error="Exit code 1\nTraceback (most recent call last):\nKeyError: 'items'")
        self.send("turn.end", text="ok")
        rows = [r for r in self.rows() if r["ev"] == "check"]
        self.assertEqual([(r["script"], r.get("exit"), r.get("status")) for r in rows],
                         [("check-gate-report.py", 2, "violation"), ("check-gate-report.py", 0, "pass"),
                          ("check-context.py", 1, "error")])
        self.assertEqual(rows[0]["reason"], "main part 17 lines > 15")
        self.assertEqual((rows[2]["sub"], rows[2]["by"], rows[2]["reason"]), ("check", "context-collector", "KeyError: 'items'"))
        code, out, _ = run_script(SCRIPT, ["show", str(self.journal), "--json"], cwd=self.root,
                                  env={"QA_RUN_EVENTS_DIR": self.buf})
        S = json.loads(out)
        self.assertEqual(S["checks"]["check-gate-report.py"], {"runs": 2, "failed": 1, "last": "pass"})
        self.assertEqual(S["checks"]["check-context.py"]["failed"], 1)

    def test_other_shell_calls_make_no_check_row(self):
        self.write_journal()
        self.shell("ls scripts/ && cat notes.py")
        self.send("turn.end", text="ok")
        self.assertFalse([r for r in self.rows() if r["ev"] == "check"])

    def test_guard_block_row(self):
        self.write_journal()
        code, _, err = self.send("guard.block", data={"gates": ["live-executor-guard.py"], "tool": "mcp__playwright__browser_click",
                                                     "reason": "the browser belongs to the card executor; password=hunter2"})
        self.assertEqual(code, 0, err)
        self.send("turn.end", text="ok")
        g = next(r for r in self.rows() if r["ev"] == "guard")
        self.assertEqual((g["gates"], g["tool"]), (["live-executor-guard.py"], "mcp__playwright__browser_click"))
        self.assertNotIn("hunter2", g["reason"])
        code, out, _ = run_script(SCRIPT, ["show", str(self.journal)], cwd=self.root, env={"QA_RUN_EVENTS_DIR": self.buf})
        self.assertIn("live-executor-guard.py: 1", out)


class AdapterRecordsGuards(unittest.TestCase):
    def test_record_guard_sends_a_guard_block_event(self):
        sys.path.insert(0, str(REPO / "adapters" / "claude-code"))
        import normalize
        sent = []
        orig = normalize.run_script
        normalize.run_script = lambda script, args, ev: sent.append((script, ev)) or (0, "", "")
        try:
            normalize.record_guard({"schema": 1, "session_id": "s", "cwd": "/x", "ts": "t", "actor": "main",
                                    "tool": {"name": "Write"}}, ["gate-wait-hook.py"], "a gate is open", "Write")
            normalize.record_guard({"session_id": "s"}, [], "nothing")          # no gate -> nothing sent
        finally:
            normalize.run_script = orig
        self.assertEqual(len(sent), 1)
        script, ev = sent[0]
        self.assertEqual((script, ev["kind"], ev["data"]["gates"], ev["data"]["tool"]),
                         ("run-events.py", "guard.block", ["gate-wait-hook.py"], "Write"))
        self.assertNotIn("tool", {k for k in ev if k != "data"})


ROWS = [
    {"ts": "2026-12-11T09:00:00Z", "sid": "s1", "ev": "session", "host": "h"},
    {"ts": "2026-12-11T09:01:00Z", "sid": "s1", "ev": "prompt", "kind": "human", "text": "/quality-runner X web"},
    {"ts": "2026-12-11T09:05:00Z", "sid": "s1", "ev": "agent", "id": "a1", "type": "code-mapper", "model": "claude-sonnet-5-5"},
    {"ts": "2026-12-11T09:20:00Z", "sid": "s1", "ev": "agent-end", "id": "a1", "type": "code-mapper", "usage_sum": 1500,
     "usage": {"claude-sonnet-5-5": {"in": 500, "out": 1000, "cw": 0, "cr": 0}}},
    {"ts": "2026-12-11T09:30:00Z", "sid": "s1", "ev": "check", "script": "check-gate-report.py", "exit": 2,
     "status": "violation", "reason": "main part 17 lines > 15"},
    {"ts": "2026-12-11T09:40:00Z", "sid": "s1", "ev": "turn", "q": True, "gate_form": True,
     "usage": {"claude-opus-5-5": {"in": 100, "out": 2000, "cw": 10000, "cr": 50000}}},
    {"ts": "2026-12-11T09:45:00Z", "sid": "s1", "ev": "prompt", "kind": "human", "text": "ok, scope as is"},
    {"ts": "2026-12-11T09:50:00Z", "sid": "s1", "ev": "commit", "sha": "abc1234", "subject": "P1: gate passed"},
    {"ts": "2026-12-11T10:10:00Z", "sid": "s2", "ev": "guard", "gates": ["gate-wait-hook.py"], "tool": "Write",
     "reason": "a gate is open"},
    {"ts": "2026-12-11T10:20:00Z", "sid": "s2", "ev": "turn",
     "usage": {"claude-opus-5-5": {"in": 50, "out": 900, "cw": 0, "cr": 20000}}},
    {"ts": "2026-12-11T10:21:00Z", "sid": "s2", "ev": "agent", "id": "a2", "type": "rules-skeptic"},   # still running
]


class Receiver:
    def __init__(self):
        got = self.got = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                got.append((self.path, json.loads(body), self.headers.get("Authorization")))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *a):
                pass

        self.srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()


class Export(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "home")
        self.rx = Receiver()
        self.addCleanup(self.rx.close)

    def project(self, enabled="yes", endpoint=None):
        root = make_project(os.path.join(self.tmp.name, "p"),
                            f'\n[observability]\nenabled = "{enabled}"\nendpoint = "{endpoint or self.rx.url}"\n'
                            'headers_env = "QR_OTLP_HEADERS"\ntimeout_s = 2\n[pricing]\nas_of = "2026-12-01"\n'
                            '[pricing.models.opus]\ninput = 5\noutput = 25\ncache_write = 6.25\ncache_read = 0.5\n')
        j = write(root / RUNS / "2026-12-11-orders-web.md", "# run\n")
        write(root / RUNS / "2026-12-11-orders-web.events.jsonl", "".join(json.dumps(r) + "\n" for r in ROWS))
        return root, j

    def otel(self, root, j, *extra):
        return run_script(SCRIPT, ["otel", str(j), *extra], cwd=root,
                          env={"QUALITY_RUNNER_HOME": self.home, "QR_OTLP_HEADERS": "Authorization=Bearer%20t0k"})

    def test_dry_run_builds_the_span_tree_and_metrics(self):
        os.makedirs(os.path.join(self.tmp.name, "p"))
        root, j = self.project(enabled="no")
        code, out, err = self.otel(root, j, "--phase", "P2", "--dry-run")
        self.assertEqual(code, 0, err)
        d = json.loads(out)
        rs = d["traces"]["resourceSpans"][0]
        self.assertIn({"key": "service.name", "value": {"stringValue": "quality-runner"}}, rs["resource"]["attributes"])
        spans = rs["scopeSpans"][0]["spans"]
        names = sorted(s["name"] for s in spans)
        self.assertEqual(names, sorted(["phase P1", "sub-agent code-mapper", "check check-gate-report.py",
                                        "turn", "turn", "commit", "guard block", "gate"]))
        by = {s["name"]: s for s in spans}
        p1 = by["phase P1"]
        self.assertEqual(by["sub-agent code-mapper"]["parentSpanId"], p1["spanId"])
        final = json.loads(self.otel(root, j, "--phase", "P2", "--dry-run", "--final")[1])
        p2 = [s for s in final["traces"]["resourceSpans"][0]["scopeSpans"][0]["spans"] if s["name"] == "phase P2"]
        self.assertEqual(by["guard block"]["parentSpanId"], p2[0]["spanId"])    # the open phase is sent with --final
        self.assertEqual(by["check check-gate-report.py"]["status"]["code"], 2)
        self.assertEqual(len({s["traceId"] for s in spans}), 1)
        gate = by["gate"]
        self.assertEqual(int(gate["endTimeUnixNano"]) - int(gate["startTimeUnixNano"]), 5 * 60 * 10**9)  # waited 5 min
        self.assertNotIn("run 2026-12-11-orders-web", names)                                           # only --final
        mets = {m["name"]: m for m in d["metrics"]["resourceMetrics"][0]["scopeMetrics"][0]["metrics"]}
        for name in ("qr.tokens", "qr.cost.api_equivalent", "qr.phase.duration", "qr.gates", "qr.agents",
                     "qr.checks", "qr.check.failures", "qr.guard.blocks", "qr.compactions"):
            self.assertIn(name, mets)
        phases = {a["value"]["stringValue"] for dp in mets["qr.tokens"]["gauge"]["dataPoints"]
                  for a in dp["attributes"] if a["key"] == "qr.phase"}
        self.assertEqual(phases, {"P1", "P2"})
        self.assertNotIn("/quality-runner X web", out)                              # no prompt text

    def test_send_then_only_new_spans_and_never_fail(self):
        os.makedirs(os.path.join(self.tmp.name, "p"))
        root, j = self.project()
        code, out, err = self.otel(root, j, "--phase", "P2")
        self.assertEqual(code, 0, err)
        r = json.loads(out)
        self.assertEqual((r["status"], r["spans"]), ("sent", 8))          # not the open phase P2
        paths = [p for p, _, _ in self.rx.got]
        self.assertEqual(paths, ["/v1/traces", "/v1/metrics"])
        self.assertEqual(self.rx.got[0][2], "Bearer t0k")
        code, out, _ = self.otel(root, j, "--phase", "P2", "--final")
        r = json.loads(out)
        self.assertEqual(r["spans"], 2)                                   # the closed phase P2 and the run span
        root_span = self.rx.got[2][1]["resourceSpans"][0]["scopeSpans"][0]["spans"][-1]
        self.assertTrue(root_span["name"].startswith("run "))
        self.assertNotIn("parentSpanId", root_span)

    def test_disabled_and_unreachable_are_statuses(self):
        os.makedirs(os.path.join(self.tmp.name, "p"))
        root, j = self.project(enabled="no")
        code, out, _ = self.otel(root, j, "--phase", "P1")
        self.assertEqual((code, json.loads(out)["status"]), (0, "disabled"))
        self.assertEqual(self.rx.got, [])
        os.makedirs(os.path.join(self.tmp.name, "q"))
        root2 = make_project(os.path.join(self.tmp.name, "q"), '\n[observability]\nenabled = "yes"\n'
                             'endpoint = "http://127.0.0.1:9"\ntimeout_s = 1\n')
        j2 = write(root2 / RUNS / "r.md", "# run\n")
        write(root2 / RUNS / "r.events.jsonl", "".join(json.dumps(r) + "\n" for r in ROWS))
        code, out, err = self.otel(root2, j2, "--phase", "P1")
        self.assertEqual((code, json.loads(out)["status"]), (0, "failed"))
        self.assertIn("the run goes on", err)
        code, out, _ = self.otel(root2, j2, "--phase", "P1")              # nothing was remembered as sent
        self.assertEqual(json.loads(out)["status"], "failed")


if __name__ == "__main__":
    unittest.main()


class Dashboard(unittest.TestCase):
    """observability/grafana/quality-runner.json against what run-events.py otel actually sends."""
    D = json.loads((REPO / "observability" / "grafana" / "quality-runner.json").read_text(encoding="utf-8"))
    PANELS = [p for p in D["panels"] if p.get("type") != "row"]

    def exprs(self, p):
        return [t.get("expr") or "" for t in p.get("targets", [])]

    def test_every_qr_metric_queried_is_exported(self):
        import re
        src = (REPO / "skills" / "quality-runner" / "scripts" / "lib" / "_otel.py").read_text(encoding="utf-8")
        sent = {n.replace(".", "_") for n in re.findall(r'point\("([\w.]+)"', src)}
        for p in self.PANELS:
            for e in self.exprs(p):
                for m in re.findall(r"\b(qr_[a-z_]+)\{", e):
                    self.assertIn(m, sent, f"{p['title']}: {m} is not exported by _otel.py")

    def test_tables_name_their_columns(self):
        for p in self.PANELS:
            if p["type"] != "table" or p["datasource"]["type"] != "prometheus":
                continue
            with self.subTest(panel=p["title"]):
                org = [t for t in p.get("transformations", []) if t["id"] == "organize"]
                self.assertTrue(org, "a table without an organize step shows Grafana's raw `Value` column")
                ren = org[0]["options"]["renameByName"]
                self.assertTrue(any(k.startswith("Value") for k in ren), "the value column needs a name")
                self.assertTrue(org[0]["options"]["excludeByName"].get("Time"))
                self.assertTrue(p.get("description"))

    def test_empty_panels_say_why(self):
        for p in self.PANELS:
            if any("qr_cost_api_equivalent" in e or "claude_code_" in e for e in self.exprs(p)):
                with self.subTest(panel=p["title"]):
                    self.assertTrue(p["fieldConfig"]["defaults"].get("noValue"))

    def test_claude_code_counters_use_rate_interval_and_cumulative_setup(self):
        for p in self.PANELS:
            for e in self.exprs(p):
                if "claude_code_" in e:
                    self.assertNotIn("$__interval]", e, p["title"])
        readme = (REPO / "observability" / "README.md").read_text(encoding="utf-8")
        self.assertIn('"OTEL_EXPORTER_OTLP_METRICS_TEMPORALITY_PREFERENCE": "cumulative"', readme)
