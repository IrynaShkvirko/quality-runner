"""normalize.py: payload -> event mapping, and the run/answer round trip against the real gate scripts."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from helpers import REPO, make_project, write  # noqa: E402

NORMALIZE = REPO / "adapters" / "claude-code" / "normalize.py"
sys.path.insert(0, str(NORMALIZE.parent))
import normalize  # noqa: E402

SID = "sess-1"


def run_normalize(args, payload, cwd, env=None, plugin_root=None):
    e = dict(os.environ)
    for k in ("QUALITY_RUNNER_CONFIG", "CLAUDE_PLUGIN_ROOT"):
        e.pop(k, None)
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    if plugin_root:
        e["CLAUDE_PLUGIN_ROOT"] = str(plugin_root)
    e.update(env or {})
    p = subprocess.run([sys.executable, str(NORMALIZE), *args], input=json.dumps(payload) if not isinstance(payload, str)
                       else payload, capture_output=True, text=True, cwd=str(cwd), env=e, timeout=120)
    return p.returncode, p.stdout, p.stderr


class Mapping(unittest.TestCase):
    def ev(self, payload, **kw):
        return normalize.to_event({"session_id": SID, "cwd": "/w", "_branch": "main", "_host": "h", **payload},
                                  ts="2026-10-26T10:00:00Z", **kw)

    def test_session_and_prompt(self):
        e = self.ev({"hook_event_name": "SessionStart", "source": "resume"})
        self.assertEqual((e["kind"], e["actor"], e["data"]), ("session.start", "main",
                                                              {"source": "resume", "host": "h", "branch": "main"}))
        e = self.ev({"hook_event_name": "UserPromptSubmit", "prompt": "hello"})
        self.assertEqual((e["kind"], e["text"]), ("prompt", "hello"))
        e = self.ev({"hook_event_name": "SessionEnd", "reason": "clear"})
        self.assertEqual((e["kind"], e["data"]["reason"]), ("session.end", "clear"))

    def test_stop_maps_continuation_and_text(self):
        e = self.ev({"hook_event_name": "Stop", "last_assistant_message": "done", "stop_hook_active": True,
                     "transcript_path": "/t.jsonl"})
        self.assertEqual((e["kind"], e["text"], e["continuation"], e["transcript_path"]),
                         ("turn.end", "done", True, "/t.jsonl"))
        self.assertFalse(self.ev({"hook_event_name": "Stop"})["continuation"])

    def test_subagents(self):
        e = self.ev({"hook_event_name": "SubagentStart", "agent_id": "a1", "agent_type": "quality-runner:live-verifier"})
        self.assertEqual((e["kind"], e["actor"], e["actor_id"]), ("actor.start", "live-verifier", "a1"))
        self.assertIsNone(self.ev({"hook_event_name": "SubagentStart", "agent_id": "a1"}))
        self.assertIsNone(self.ev({"hook_event_name": "SubagentStop", "agent_id": "a1"}))   # compaction agent
        e = self.ev({"hook_event_name": "SubagentStop", "agent_id": "a1", "agent_type": "Explore"})
        self.assertEqual((e["kind"], e["actor"]), ("actor.end", "Explore"))

    def test_tool_kinds(self):
        def tool(name, inp, **extra):
            return self.ev({"hook_event_name": "PreToolUse", "tool_name": name, "tool_input": inp, **extra})["tool"]

        self.assertEqual(tool("Read", {"file_path": "/a"})["input"], {"path": "/a"})
        self.assertEqual(tool("Read", {"file_path": "/a", "limit": 5})["input"], {"path": "/a", "limit": 5})
        w = tool("Write", {"file_path": "/a", "content": "x"})
        self.assertEqual((w["kind"], w["input"]), ("write", {"path": "/a", "content": "x"}))
        e = tool("Edit", {"file_path": "/a", "old_string": "o", "new_string": "n"})
        self.assertEqual((e["kind"], e["input"]["content"], e["input"]["old"]), ("edit", "n", "o"))
        m = tool("MultiEdit", {"file_path": "/a", "edits": [{"old_string": "a", "new_string": "1"},
                                                            {"old_string": "b", "new_string": "2"}]})
        self.assertEqual((m["kind"], m["input"]["content"]), ("edit", "12"))
        self.assertEqual(tool("Bash", {"command": "ls"})["kind"], "shell")
        g = tool("Grep", {"pattern": "p", "path": "d"})
        self.assertEqual((g["kind"], g["input"]["content"]), ("search", True))
        self.assertFalse(tool("Glob", {"pattern": "*.md"})["input"]["content"])
        a = tool("Agent", {"subagent_type": "quality-runner:live-verifier", "prompt": "p", "description": "d", "model": "sonnet"})
        self.assertEqual((a["kind"], a["input"]["role"], a["input"]["model"]), ("spawn", "quality-runner:live-verifier", "sonnet"))
        self.assertEqual(tool("Task", {"prompt": "p"})["input"]["role"], "general-purpose")
        q = tool("AskUserQuestion", {"questions": [{"question": "Q1?", "options": [{"label": "a"}, {"label": "b"}]}]})
        self.assertEqual((q["kind"], q["input"]["question"], q["input"]["options"]), ("ask_human", "Q1?", ["a", "b"]))
        gate = tool("mcp__app__wrap_up", {"ask": "OK?", "actions": [{"label": "Yes"}]})
        self.assertEqual((gate["kind"], gate["input"]["ask"]), ("gate", "OK?"))
        self.assertEqual(tool("mcp__app__wrap_up", {"recap": "x"})["kind"], "mcp")      # no ask -> not a gate
        self.assertEqual(tool("WebFetch", {"url": "https://x"})["input"], {"url": "https://x"})
        self.assertEqual(tool("mcp__srv__do", {"a": 1})["kind"], "mcp")
        self.assertEqual(tool("Skill", {"skill": "s"})["kind"], "other")

    def test_post_events(self):
        resp = {"agentId": "a9", "resolvedModel": "m", "isAsync": False, "totalTokens": 10, "totalToolUseCount": 3,
                "totalDurationMs": 50}
        e = self.ev({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_input": {"subagent_type": "x"},
                     "tool_response": resp, "duration_ms": 7})
        self.assertEqual(e["kind"], "tool.after")
        self.assertEqual(e["tool"]["output"], {"agent_id": "a9", "model": "m", "background": False, "tokens": 10,
                                               "calls": 3, "ms": 50})
        self.assertEqual(e["data"], {"duration_ms": 7})
        e = self.ev({"hook_event_name": "PostToolUse", "tool_name": "AskUserQuestion",
                     "tool_input": {"questions": [{"question": "Q?"}]}, "tool_response": {"answers": {"Q?": "yes"}}})
        self.assertEqual(e["tool"]["input"]["answers"], {"Q?": "yes"})
        e = self.ev({"hook_event_name": "PostToolUseFailure", "tool_name": "Bash", "tool_input": {"command": "false"},
                     "error": "exit 1"})
        self.assertEqual((e["kind"], e["tool"]["error"]), ("tool.failed", "exit 1"))

    def test_actor_inside_subagent(self):
        e = self.ev({"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": "/a"},
                     "agent_id": "a1", "agent_type": "rules-skeptic"})
        self.assertEqual((e["actor"], e["actor_id"]), ("rules-skeptic", "a1"))
        e = self.ev({"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {}, "agent_id": "a1"})
        self.assertEqual(e["actor"], "subagent")

    def test_compact_and_unknown(self):
        e = self.ev({"hook_event_name": "PostCompact", "_compact": {"trigger": "auto", "preTokens": 9, "postTokens": 3}})
        self.assertEqual((e["kind"], e["data"]), ("compact", {"trigger": "auto", "pre": 9, "post": 3}))
        self.assertIsNone(self.ev({"hook_event_name": "Notification"}))


class RoundTrip(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name).resolve()
        (self.tmp / "proj").mkdir()
        self.root = make_project(self.tmp / "proj", "")
        self.env = {"QUALITY_RUNNER_HOME": str(self.tmp / "home"), "QA_RUN_EVENTS_DIR": str(self.tmp / "buf"),
                    "QA_STOP_GATE_STATE": str(self.tmp / "stop")}
        (self.root / "qa-work/quality-runner/runs").mkdir(parents=True)

    def tearDown(self):
        self._td.cleanup()

    def journal(self, body):
        write(self.root / "qa-work/quality-runner/runs/r.md", "---\nstatus: in-progress\nphases: [P5]\n---\n" + body)

    def pre(self, tool, inp, **extra):
        return {"hook_event_name": "PreToolUse", "session_id": SID, "cwd": str(self.root), "tool_name": tool,
                "tool_input": inp, **extra}

    def test_no_config_is_silent_zero_and_does_not_run_the_script(self):
        with tempfile.TemporaryDirectory() as d:
            payload = {**self.pre("Bash", {"command": "ls"}), "cwd": d}
            c, out, err = run_normalize(["run", "no-such-script.py", "hook"], payload, d, self.env)
            self.assertEqual((c, out, err), (0, "", ""))

    def test_config_present_script_missing_is_loud(self):
        c, out, err = run_normalize(["run", "no-such-script.py", "hook"], self.pre("Bash", {"command": "ls"}), self.root,
                                    self.env)
        self.assertEqual(c, 1)
        self.assertIn("no-such-script.py", err)
        self.assertIn("does not exist", err)

    def test_explicit_env_config_that_is_missing_is_loud(self):
        with tempfile.TemporaryDirectory() as d:
            c, out, err = run_normalize(["run", "live-executor-guard.py", "hook"],
                                        {**self.pre("Bash", {"command": "ls"}), "cwd": d}, d,
                                        {**self.env, "QUALITY_RUNNER_CONFIG": str(Path(d) / "gone.toml")})
            self.assertEqual(c, 1)
            self.assertIn("config", err.lower())

    def test_pretooluse_deny_and_allow(self):
        self.journal(f"<!-- P5-PLAN session={SID} cards=2 -->\n")
        tool = self.pre("Bash", {"command": "adb shell input tap 1 2"})
        c, out, err = run_normalize(["run", "live-executor-guard.py", "hook"], tool, self.root, self.env)
        self.assertEqual(c, 0)
        d = json.loads(out)["hookSpecificOutput"]
        self.assertEqual((d["hookEventName"], d["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertIn("live-verifier", d["permissionDecisionReason"])
        # the executor itself is allowed: no stdout, exit 0
        inside = self.pre("Bash", {"command": "adb shell input tap 1 2"}, agent_id="a1",
                          agent_type="quality-runner:live-verifier")
        self.assertEqual(run_normalize(["run", "live-executor-guard.py", "hook"], inside, self.root, self.env)[:2], (0, ""))
        self.assertEqual(run_normalize(["run", "live-executor-guard.py", "hook"], self.pre("Bash", {"command": "ls"}),
                                       self.root, self.env)[:2], (0, ""))

    def test_stop_gate_blocks_with_exit_2_and_reason_on_stderr(self):
        self.journal(f"<!-- P5-PLAN session={SID} cards=2 -->\n")
        stop = {"hook_event_name": "Stop", "session_id": SID, "cwd": str(self.root), "last_assistant_message": "report"}
        c, out, err = run_normalize(["run", "live-stop-gate.py"], stop, self.root, self.env)
        self.assertEqual(c, 2)
        self.assertIn("P5", err)
        self.journal(f"<!-- P5-PLAN session={SID} cards=2 -->\n<!-- P5-CLOSED session={SID} -->\n")
        self.assertEqual(run_normalize(["run", "live-stop-gate.py"], stop, self.root, self.env)[:2], (0, ""))

    def test_released_stop_becomes_system_message(self):
        self.journal(f"<!-- P5-PLAN session={SID} cards=2 -->\n")
        stop = {"hook_event_name": "Stop", "session_id": SID, "cwd": str(self.root), "stop_hook_active": True}
        codes = [run_normalize(["run", "live-stop-gate.py"], stop, self.root, self.env) for _ in range(4)]
        self.assertEqual([c[0] for c in codes[:3]], [2, 2, 2])
        c, out, err = codes[3]
        self.assertEqual(c, 0)
        self.assertIn("systemMessage", json.loads(out))

    def test_script_errors_are_loud_not_blocking(self):
        bad = self.pre("Bash", {"command": "ls"})
        c, out, err = run_normalize(["run", "blocked-claim-gate.py", "--check-last-message", str(self.tmp / "none")], bad,
                                    self.root, self.env)
        self.assertEqual(c, 1)
        self.assertIn("exit code 4", err)

    def test_subagent_only_skips_main_session(self):
        # skeptic-guard would answer exit 4 (no event of its kind) if it ran; skipped -> silent 0
        self.assertEqual(run_normalize(["run", "--subagent-only", "skeptic-guard.py", "hook"],
                                       self.pre("Read", {"file_path": "x"}), self.root, self.env)[:2], (0, ""))

    def test_run_events_records_through_the_adapter(self):
        payload = {"hook_event_name": "SessionStart", "session_id": SID, "cwd": str(self.root), "source": "startup"}
        c, out, err = run_normalize(["run", "run-events.py", "hook"], payload, self.root, self.env)
        self.assertEqual((c, out), (0, ""), err)
        rows = [json.loads(l) for l in (self.tmp / "buf" / f"{SID}.jsonl").read_text().splitlines()]
        self.assertEqual((rows[0]["ev"], rows[0]["source"]), ("session", "startup"))
        # a write of the event file by the model is denied through the PreToolUse answer
        w = self.pre("Write", {"file_path": str(self.root / "qa-work/quality-runner/runs/r.events.jsonl"), "content": "x"})
        c, out, err = run_normalize(["run", "run-events.py", "hook"], w, self.root, self.env)
        self.assertEqual(c, 0)
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_scan_adds_peak_context_and_compaction_events(self):
        t = self.tmp / "t.jsonl"
        t.write_text("\n".join(json.dumps(r) for r in [
            {"type": "assistant", "message": {"usage": {"input_tokens": 100, "cache_read_input_tokens": 900}}},
            {"type": "system", "subtype": "compact_boundary", "uuid": "u1", "timestamp": "2026-10-26T10:00:00Z",
             "compactMetadata": {"trigger": "auto", "preTokens": 5000, "postTokens": 800}},
            {"type": "assistant", "message": {"usage": {"input_tokens": 50, "cache_read_input_tokens": 200}}},
        ]) + "\n")
        stop = {"hook_event_name": "Stop", "session_id": SID, "cwd": str(self.root), "last_assistant_message": "ok",
                "transcript_path": str(t)}
        c, out, err = run_normalize(["run", "--scan", "run-events.py", "hook"], stop, self.root, self.env)
        self.assertEqual(c, 0, err)
        rows = [json.loads(l) for l in (self.tmp / "buf" / f"{SID}.jsonl").read_text().splitlines()]
        self.assertEqual([r["ev"] for r in rows], ["compact", "turn"])
        self.assertEqual((rows[0]["pre"], rows[0]["post"]), (5000, 800))
        self.assertEqual(rows[1]["ctx"], 1000)
        # second Stop: the offset advanced, nothing is counted twice
        run_normalize(["run", "--scan", "run-events.py", "hook"], stop, self.root, self.env)
        rows = [json.loads(l) for l in (self.tmp / "buf" / f"{SID}.jsonl").read_text().splitlines()]
        self.assertEqual([r["ev"] for r in rows], ["compact", "turn", "turn"])

    def test_bad_stdin_and_usage(self):
        self.assertEqual(run_normalize(["run", "x.py"], "not json", self.root, self.env)[0], 1)
        self.assertEqual(run_normalize(["run"], {}, self.root, self.env)[0], 64)
        self.assertEqual(run_normalize(["bogus"], {}, self.root, self.env)[0], 64)
        c, out, _ = run_normalize(["--help"], "", self.root, self.env)
        self.assertEqual(c, 0)
        self.assertIn("Exit codes", out)

    def test_session_id_is_printed_into_context(self):
        start = {"hook_event_name": "SessionStart", "session_id": SID, "cwd": str(self.root), "source": "startup"}
        c, out, err = run_normalize(["session-id"], start, self.root, self.env)
        self.assertEqual(c, 0, err)
        self.assertIn(f"session id: {SID}", out)
        self.assertIn("P5-PLAN", out)
        # after a compaction the id is repeated (the context lost it)
        c, out, _ = run_normalize(["session-id"], {**start, "source": "compact"}, self.root, self.env)
        self.assertIn(SID, out)
        # sub-agent payloads and folders without quality-runner.toml stay silent
        c, out, _ = run_normalize(["session-id"], {**start, "agent_id": "a1"}, self.root, self.env)
        self.assertEqual((c, out), (0, ""))
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        c, out, _ = run_normalize(["session-id"], {**start, "cwd": str(elsewhere)}, elsewhere, self.env)
        self.assertEqual((c, out), (0, ""))
        self.assertEqual(run_normalize(["session-id"], "not json", self.root, self.env)[0], 1)

    def test_pre_outside_project_is_silent(self):
        with tempfile.TemporaryDirectory() as d:
            payload = {**self.pre("Bash", {"command": "ls"}), "cwd": d}
            self.assertEqual(run_normalize(["pre"], payload, d, self.env), (0, "", ""))

    def test_pre_allows_a_plain_call_with_every_gate_quiet(self):
        for tool, inp in (("Bash", {"command": "ls"}), ("Read", {"file_path": str(self.root / "quality-runner.toml")}),
                          ("Write", {"file_path": str(self.root / "x.md"), "content": "x"}), ("Glob", {"pattern": "*"})):
            with self.subTest(tool=tool):
                self.assertEqual(run_normalize(["pre"], self.pre(tool, inp), self.root, self.env), (0, "", ""))

    def test_pre_denies_when_the_security_guard_breaks(self):
        toml = self.root / "quality-runner.toml"
        toml.write_text(toml.read_text() + '\n[security]\ncommand_allow = ["("]\n')      # a regex that does not compile
        c, out, _ = run_normalize(["pre"], self.pre("Bash", {"command": "ls"}), self.root, self.env)
        self.assertEqual(c, 0)
        d = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(d["permissionDecision"], "deny")
        self.assertIn("security guard could not check", d["permissionDecisionReason"])

    def test_pre_runs_every_gate_and_joins_the_denials(self):
        self.journal(f"<!-- P5-PLAN session={SID} cards=2 -->\n")
        cmd = "adb shell input tap 1 2 && echo x >> qa-work/quality-runner/runs/r.events.jsonl"
        c, out, err = run_normalize(["pre"], self.pre("Bash", {"command": cmd}), self.root, self.env)
        self.assertEqual((c, err), (0, ""))
        d = json.loads(out)["hookSpecificOutput"]
        self.assertEqual((d["hookEventName"], d["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertIn("live-verifier", d["permissionDecisionReason"])        # live-executor-guard.py
        self.assertIn("run event file", d["permissionDecisionReason"])       # run-events.py
        self.assertIn("\n\n", d["permissionDecisionReason"])

    def test_pre_matches_tools_like_the_old_hook_entries(self):
        def gates(tool, **extra):
            return [g[1] for g in normalize.pre_gates_for({"tool_name": tool, **extra})]

        self.assertEqual(gates("Bash"), ["run-events.py", "security-guard.py", "gate-wait-hook.py",
                                         "live-executor-guard.py", "output-hygiene.py"])
        self.assertEqual(gates("Read"), ["security-guard.py", "live-executor-guard.py", "output-hygiene.py"])
        self.assertEqual(gates("Read", agent_id="a1"), ["security-guard.py", "skeptic-guard.py", "live-executor-guard.py",
                                                        "output-hygiene.py"])
        self.assertEqual(gates("NotebookEdit"), ["run-events.py", "security-guard.py"])
        self.assertEqual(gates("Agent"), ["security-guard.py", "live-executor-guard.py", "agent-model-guard.py"])
        self.assertEqual(gates("mcp__x__y"), ["security-guard.py", "live-executor-guard.py", "output-hygiene.py"])
        self.assertEqual(gates("Glob"), ["security-guard.py"])           # the security guard sees every tool
        self.assertEqual(gates("ReadMe"), ["security-guard.py"])                                 # full match, not a prefix

    def test_pretooluse_is_one_hook_entry(self):
        pre = json.loads((REPO / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"]
        self.assertEqual(len(pre), 1)
        self.assertNotIn("matcher", pre[0])
        self.assertEqual([h["args"][1:] for h in pre[0]["hooks"]], [["pre"]])

    def test_session_start_hook_prints_the_id_first(self):
        hooks = json.loads((REPO / "hooks" / "hooks.json").read_text())["hooks"]["SessionStart"][0]["hooks"]
        self.assertEqual(hooks[0]["args"][1:], ["session-id"])

    def test_event_command_prints_the_normalized_event(self):
        c, out, _ = run_normalize(["event"], {"hook_event_name": "UserPromptSubmit", "session_id": SID, "cwd": "/w",
                                              "prompt": "hi"}, self.root, self.env)
        self.assertEqual(json.loads(out)["kind"], "prompt")


if __name__ == "__main__":
    unittest.main()
