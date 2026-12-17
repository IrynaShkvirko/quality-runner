"""Tool calls: the _tools tally, the Claude Code transcript counter, the `tc` rows, `run-events.py tools` and the
OTLP metrics (qr.tool.calls, qr.tool.duration, qr.tool.choice)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from helpers import LIB, REPO, make_project, run_script, write  # noqa: E402
from test_run_events import RUNS, Base  # noqa: E402

sys.path.insert(0, str(LIB))
import _tools  # noqa: E402

sys.path.insert(0, str(REPO / "adapters" / "claude-code"))
import _claude  # noqa: E402
import normalize  # noqa: E402


class Program(unittest.TestCase):
    def test_names_only(self):
        cases = {
            "git status --short": "git",
            "cd /p && python3 -W ignore scripts/run/api-call.py --role admin GET /api/x": "python3 api-call.py",
            "FOO=1 sudo docker compose up -d": "docker",
            "python3 -m pytest -q tests": "python3 -m pytest",
            "curl -s -H 'Authorization: Bearer abc' http://x": "curl",
            "ls -la | head": "ls",
            "": "?",
        }
        for cmd, want in cases.items():
            self.assertEqual(_tools.program(cmd), want, cmd)
        self.assertNotIn("abc", _tools.key_of("Bash", "curl -H 'Authorization: Bearer abc' http://x"))

    def test_add_merge_split(self):
        tally = {}
        _tools.add(tally, "Read", elapsed_ms=100)
        _tools.add(tally, "Read", error=True, elapsed_ms=300)
        _tools.add(tally, "Read", denied=True)
        self.assertEqual(tally["Read"], [3, 1, 1, 400, 300])
        _tools.merge(tally, {"Read": [1, 0, 0, 50, 50], "Bash|git": [2, 0, 0, 10, 6]})
        self.assertEqual(tally["Read"], [4, 1, 1, 450, 300])
        self.assertEqual(_tools.split("mcp__playwright__browser_click"), ("mcp__playwright__browser_click", "playwright", ""))
        self.assertEqual(_tools.split("Bash|git"), ("Bash", "", "git"))

    def test_collect_main_adds_up_agents_keep_last(self):
        evs = [{"ev": "turn", "ts": "1", "tc": {"Read": [2, 0, 0, 10, 6]}},
               {"ev": "turn", "ts": "2", "tc": {"Read": [1, 1, 0, 5, 5]}},
               {"ev": "agent-end", "ts": "3", "id": "a", "type": "live-verifier", "tc": {"Bash|curl": [1, 0, 0, 1, 1]}},
               {"ev": "agent-end", "ts": "4", "id": "a", "type": "live-verifier", "tc": {"Bash|curl": [3, 0, 0, 9, 4]}}]
        rows = {(row["actor"], row["key"]): row for row in _tools.collect(evs, lambda ts: "P5")}
        self.assertEqual(rows[("main", "Read")]["calls"], 3)
        self.assertEqual(rows[("main", "Read")]["failed"], 1)
        self.assertEqual(rows[("live-verifier", "Bash|curl")]["calls"], 3)     # cumulative: the last end counts

    def test_choices(self):
        rows = [{"phase": "P5", "key": "mcp__claude-in-chrome__navigate", "calls": 4},
                {"phase": "P5", "key": "mcp__playwright__browser_click", "calls": 2},
                {"phase": "P5", "key": "Bash|python3 api-call.py", "calls": 5},
                {"phase": "P5", "key": "Bash|curl", "calls": 1},
                {"phase": "P5", "key": "Read", "calls": 9}]
        got = {(choice["job"], choice["tool"]): (choice["expected"], choice["calls"]) for choice in _tools.choices(rows, ["claude-in-chrome"])}
        self.assertEqual(got, {("browser", "mcp:claude-in-chrome"): ("yes", 4), ("browser", "mcp:playwright"): ("no", 2),
                               ("api", "api-call.py"): ("yes", 5), ("api", "curl"): ("no", 1)})
        self.assertEqual({choice["expected"] for choice in _tools.choices(rows[:1], [])}, {"unset"})


def use(i, name, inp, ts):
    return {"type": "assistant", "timestamp": ts, "requestId": f"r{i}",
            "message": {"model": "m", "content": [{"type": "tool_use", "id": f"t{i}", "name": name, "input": inp}]}}


def result(i, ts, content="ok", err=False):
    return {"type": "user", "timestamp": ts,
            "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": content, "is_error": err}]}}


class Transcript(unittest.TestCase):
    LINES = [use(1, "Read", {"file_path": "a.md"}, "2026-12-14T10:00:00.000Z"),
             result(1, "2026-12-14T10:00:00.250Z"),
             use(2, "Bash", {"command": "git push --force"}, "2026-12-14T10:00:01.000Z"),
             result(2, "2026-12-14T10:00:03.500Z", "rejected", err=True),
             use(3, "Bash", {"command": "curl http://x"}, "2026-12-14T10:00:04.000Z"),
             result(3, "2026-12-14T10:00:04.100Z", "PreToolUse:Bash hook error: security-guard: egress", err=True),
             use(4, "mcp__playwright__browser_click", {"ref": "e1"}, "2026-12-14T10:00:05.000Z")]

    def test_scan_counts_tools_and_keeps_an_open_call(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "t.jsonl"
            path.write_text("".join(json.dumps(item) + "\n" for item in self.LINES))
            state = {}
            tally = _claude.scan(str(path), state)[3]
            self.assertEqual(tally, {"Read": [1, 0, 0, 250, 250], "Bash|git": [1, 1, 0, 2500, 2500],
                                     "Bash|curl": [1, 0, 1, 0, 0]})
            self.assertIn("t4", state["tc_pending"])                       # its result comes after this scan
            with open(path, "a") as handle:
                handle.write(json.dumps(result(4, "2026-12-14T10:00:06.000Z")) + "\n")
            self.assertEqual(_claude.scan(str(path), state)[3], {"mcp__playwright__browser_click": [1, 0, 0, 1000, 1000]})

    def test_agent_transcript_and_events(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "agent-x.jsonl"
            path.write_text("".join(json.dumps(item) + "\n" for item in self.LINES[:2]))
            self.assertEqual(_claude.agent_usage(str(path))["tool_calls"], {"Read": [1, 0, 0, 250, 250]})
        event = normalize.to_event({"hook_event_name": "Stop", "session_id": "s", "_tools": {"Read": [1, 0, 0, 1, 1]}})
        self.assertEqual(event["data"]["tool_calls"], {"Read": [1, 0, 0, 1, 1]})
        self.assertNotIn("push", json.dumps(_claude.scan.__doc__))


class Rows(Base):
    def test_turn_and_agent_end_rows_carry_tc_and_tools_prints_them(self):
        self.write_journal()
        self.send("turn.end", text="done", data={"tool_calls": {"Read": [3, 1, 0, 900, 500], "Bash|git": [1, 0, 1, 0, 0]}})
        self.send("actor.end", actor="live-verifier", actor_id="ag1",
                  data={"tool_calls": {"mcp__claude-in-chrome__navigate": [2, 0, 0, 4000, 3000]}})
        rows = self.rows()
        self.assertEqual(next(row for row in rows if row["ev"] == "turn")["tc"]["Read"], [3, 1, 0, 900, 500])
        self.assertIn("tc", next(row for row in rows if row["ev"] == "agent-end"))
        code, out, err = run_script("run-events.py", ["tools", str(self.journal), "--json"], cwd=self.root)
        self.assertEqual(code, 0, err)
        result = json.loads(out)
        self.assertEqual({(row["actor"], row["key"]) for row in result["tools"]},
                         {("main", "Read"), ("main", "Bash|git"), ("live-verifier", "mcp__claude-in-chrome__navigate")})
        code, out, err = run_script("run-events.py", ["tools", str(self.journal)], cwd=self.root)
        self.assertEqual(code, 0, err)
        self.assertIn("live-verifier", out)


class Export(unittest.TestCase):
    def test_metrics_and_span_attribute(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = make_project(tmp_dir, '\n[observability]\nenabled = "no"\n[channels.web]\ntool = "chrome-mcp"\n')
            journal = write(root / RUNS / "2026-12-14-x-web.md", "# run\n")
            rows = [{"ts": "2026-12-14T09:00:00Z", "sid": "s1", "ev": "session"},
                    {"ts": "2026-12-14T09:10:00Z", "sid": "s1", "ev": "turn",
                     "tc": {"Read": [3, 1, 1, 2000, 1500], "Bash|curl": [1, 0, 0, 100, 100]}},
                    {"ts": "2026-12-14T09:20:00Z", "sid": "s1", "ev": "agent", "id": "a", "type": "live-verifier"},
                    {"ts": "2026-12-14T09:30:00Z", "sid": "s1", "ev": "agent-end", "id": "a", "type": "live-verifier",
                     "tc": {"mcp__claude-in-chrome__click": [2, 0, 0, 500, 300]}}]
            write(root / RUNS / "2026-12-14-x-web.events.jsonl", "".join(json.dumps(row) + "\n" for row in rows))
            code, out, err = run_script("run-events.py", ["otel", str(journal), "--phase", "P5", "--dry-run"], cwd=root,
                                        env={"QUALITY_RUNNER_HOME": os.path.join(tmp_dir, "h")})
            self.assertEqual(code, 0, err)
            payload = json.loads(out)
            mets = {metric["name"]: metric["gauge"]["dataPoints"] for metric in payload["metrics"]["resourceMetrics"][0]["scopeMetrics"][0]["metrics"]}
            attrs = lambda data_point: {attr["key"]: list(attr["value"].values())[0] for attr in data_point["attributes"]}
            calls = {(attrs(data_point)["qr.tool"], attrs(data_point)["qr.outcome"]): int(data_point["asInt"]) for data_point in mets["qr.tool.calls"]}
            self.assertEqual(calls[("Read", "ok")], 1)
            self.assertEqual(calls[("Read", "failed")], 1)
            self.assertEqual(calls[("Read", "denied")], 1)
            self.assertEqual({attrs(data_point)["qr.program"] for data_point in mets["qr.tool.calls"] if attrs(data_point)["qr.tool"] == "Bash"},
                             {"curl"})
            self.assertIn("qr.tool.duration", mets)
            choice = {(attrs(data_point)["qr.tool"], attrs(data_point)["qr.expected"]) for data_point in mets["qr.tool.choice"]}
            self.assertEqual(choice, {("mcp:claude-in-chrome", "yes"), ("curl", "no")})
            spans = payload["traces"]["resourceSpans"][0]["scopeSpans"][0]["spans"]
            turn = next(span for span in spans if span["name"] == "turn")
            self.assertIn("Read 3 (1 failed) (1 denied)", json.dumps(turn["attributes"]))


if __name__ == "__main__":
    unittest.main()
