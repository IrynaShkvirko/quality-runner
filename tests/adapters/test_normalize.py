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
    proc_env = dict(os.environ)
    for key in ("QUALITY_RUNNER_CONFIG", "CLAUDE_PLUGIN_ROOT"):
        proc_env.pop(key, None)
    proc_env["PYTHONDONTWRITEBYTECODE"] = "1"
    if plugin_root:
        proc_env["CLAUDE_PLUGIN_ROOT"] = str(plugin_root)
    proc_env.update(env or {})
    completed = subprocess.run([sys.executable, str(NORMALIZE), *args], input=json.dumps(payload) if not isinstance(payload, str)
                       else payload, capture_output=True, text=True, cwd=str(cwd), env=proc_env, timeout=120)
    return completed.returncode, completed.stdout, completed.stderr


class Mapping(unittest.TestCase):
    def event_of(self, payload, **kwargs):
        return normalize.to_event({"session_id": SID, "cwd": "/w", "_branch": "main", "_host": "h", **payload},
                                  ts="2026-10-26T10:00:00Z", **kwargs)

    def test_session_and_prompt(self):
        event = self.event_of({"hook_event_name": "SessionStart", "source": "resume"})
        self.assertEqual((event["kind"], event["actor"], event["data"]), ("session.start", "main",
                                                              {"source": "resume", "host": "h", "branch": "main"}))
        event = self.event_of({"hook_event_name": "UserPromptSubmit", "prompt": "hello"})
        self.assertEqual((event["kind"], event["text"]), ("prompt", "hello"))
        event = self.event_of({"hook_event_name": "SessionEnd", "reason": "clear"})
        self.assertEqual((event["kind"], event["data"]["reason"]), ("session.end", "clear"))

    def test_stop_maps_continuation_and_text(self):
        event = self.event_of({"hook_event_name": "Stop", "last_assistant_message": "done", "stop_hook_active": True,
                     "transcript_path": "/t.jsonl"})
        self.assertEqual((event["kind"], event["text"], event["continuation"], event["transcript_path"]),
                         ("turn.end", "done", True, "/t.jsonl"))
        self.assertFalse(self.event_of({"hook_event_name": "Stop"})["continuation"])

    def test_subagents(self):
        event = self.event_of({"hook_event_name": "SubagentStart", "agent_id": "a1", "agent_type": "quality-runner:live-verifier"})
        self.assertEqual((event["kind"], event["actor"], event["actor_id"]), ("actor.start", "live-verifier", "a1"))
        self.assertIsNone(self.event_of({"hook_event_name": "SubagentStart", "agent_id": "a1"}))
        self.assertIsNone(self.event_of({"hook_event_name": "SubagentStop", "agent_id": "a1"}))   # compaction agent
        event = self.event_of({"hook_event_name": "SubagentStop", "agent_id": "a1", "agent_type": "Explore"})
        self.assertEqual((event["kind"], event["actor"]), ("actor.end", "Explore"))

    def test_tool_kinds(self):
        def tool(name, inp, **extra):
            return self.event_of({"hook_event_name": "PreToolUse", "tool_name": name, "tool_input": inp, **extra})["tool"]

        self.assertEqual(tool("Read", {"file_path": "/a"})["input"], {"path": "/a"})
        self.assertEqual(tool("Read", {"file_path": "/a", "limit": 5})["input"], {"path": "/a", "limit": 5})
        write_tool = tool("Write", {"file_path": "/a", "content": "x"})
        self.assertEqual((write_tool["kind"], write_tool["input"]), ("write", {"path": "/a", "content": "x"}))
        edit_tool = tool("Edit", {"file_path": "/a", "old_string": "o", "new_string": "n"})
        self.assertEqual((edit_tool["kind"], edit_tool["input"]["content"], edit_tool["input"]["old"]), ("edit", "n", "o"))
        multi_edit_tool = tool("MultiEdit", {"file_path": "/a", "edits": [{"old_string": "a", "new_string": "1"},
                                                            {"old_string": "b", "new_string": "2"}]})
        self.assertEqual((multi_edit_tool["kind"], multi_edit_tool["input"]["content"]), ("edit", "12"))
        self.assertEqual(tool("Bash", {"command": "ls"})["kind"], "shell")
        grep_tool = tool("Grep", {"pattern": "p", "path": "d"})
        self.assertEqual((grep_tool["kind"], grep_tool["input"]["content"]), ("search", True))
        self.assertFalse(tool("Glob", {"pattern": "*.md"})["input"]["content"])
        agent_tool = tool("Agent", {"subagent_type": "quality-runner:live-verifier", "prompt": "p", "description": "d", "model": "sonnet"})
        self.assertEqual((agent_tool["kind"], agent_tool["input"]["role"], agent_tool["input"]["model"]), ("spawn", "quality-runner:live-verifier", "sonnet"))
        self.assertEqual(tool("Task", {"prompt": "p"})["input"]["role"], "general-purpose")
        question_tool = tool("AskUserQuestion", {"questions": [{"question": "Q1?", "options": [{"label": "a"}, {"label": "b"}]}]})
        self.assertEqual((question_tool["kind"], question_tool["input"]["question"], question_tool["input"]["options"]), ("ask_human", "Q1?", ["a", "b"]))
        gate = tool("mcp__app__wrap_up", {"ask": "OK?", "actions": [{"label": "Yes"}]})
        self.assertEqual((gate["kind"], gate["input"]["ask"]), ("gate", "OK?"))
        self.assertEqual(tool("mcp__app__wrap_up", {"recap": "x"})["kind"], "mcp")      # no ask -> not a gate
        self.assertEqual(tool("WebFetch", {"url": "https://x"})["input"], {"url": "https://x"})
        self.assertEqual(tool("mcp__srv__do", {"a": 1})["kind"], "mcp")
        self.assertEqual(tool("Skill", {"skill": "s"})["kind"], "other")

    def test_post_events(self):
        resp = {"agentId": "a9", "resolvedModel": "m", "isAsync": False, "totalTokens": 10, "totalToolUseCount": 3,
                "totalDurationMs": 50}
        event = self.event_of({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_input": {"subagent_type": "x"},
                     "tool_response": resp, "duration_ms": 7})
        self.assertEqual(event["kind"], "tool.after")
        self.assertEqual(event["tool"]["output"], {"agent_id": "a9", "model": "m", "background": False, "tokens": 10,
                                               "calls": 3, "ms": 50})
        self.assertEqual(event["data"], {"duration_ms": 7})
        event = self.event_of({"hook_event_name": "PostToolUse", "tool_name": "AskUserQuestion",
                     "tool_input": {"questions": [{"question": "Q?"}]}, "tool_response": {"answers": {"Q?": "yes"}}})
        self.assertEqual(event["tool"]["input"]["answers"], {"Q?": "yes"})
        event = self.event_of({"hook_event_name": "PostToolUseFailure", "tool_name": "Bash", "tool_input": {"command": "false"},
                     "error": "exit 1"})
        self.assertEqual((event["kind"], event["tool"]["error"]), ("tool.failed", "exit 1"))

    def test_actor_inside_subagent(self):
        event = self.event_of({"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": "/a"},
                     "agent_id": "a1", "agent_type": "rules-skeptic"})
        self.assertEqual((event["actor"], event["actor_id"]), ("rules-skeptic", "a1"))
        event = self.event_of({"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {}, "agent_id": "a1"})
        self.assertEqual(event["actor"], "subagent")

    def test_compact_and_unknown(self):
        event = self.event_of({"hook_event_name": "PostCompact", "_compact": {"trigger": "auto", "preTokens": 9, "postTokens": 3}})
        self.assertEqual((event["kind"], event["data"]), ("compact", {"trigger": "auto", "pre": 9, "post": 3}))
        self.assertIsNone(self.event_of({"hook_event_name": "Notification"}))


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
        with tempfile.TemporaryDirectory() as tmp_dir:
            payload = {**self.pre("Bash", {"command": "ls"}), "cwd": tmp_dir}
            code, out, err = run_normalize(["run", "no-such-script.py", "hook"], payload, tmp_dir, self.env)
            self.assertEqual((code, out, err), (0, "", ""))

    def test_config_present_script_missing_is_loud(self):
        code, out, err = run_normalize(["run", "no-such-script.py", "hook"], self.pre("Bash", {"command": "ls"}), self.root,
                                    self.env)
        self.assertEqual(code, 1)
        self.assertIn("no-such-script.py", err)
        self.assertIn("does not exist", err)

    def test_explicit_env_config_that_is_missing_is_loud(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            code, out, err = run_normalize(["run", "live-executor-guard.py", "hook"],
                                        {**self.pre("Bash", {"command": "ls"}), "cwd": tmp_dir}, tmp_dir,
                                        {**self.env, "QUALITY_RUNNER_CONFIG": str(Path(tmp_dir) / "gone.toml")})
            self.assertEqual(code, 1)
            self.assertIn("config", err.lower())

    def test_pretooluse_deny_and_allow(self):
        self.journal(f"<!-- P5-PLAN session={SID} cards=2 -->\n")
        tool = self.pre("Bash", {"command": "adb shell input tap 1 2"})
        code, out, err = run_normalize(["run", "live-executor-guard.py", "hook"], tool, self.root, self.env)
        self.assertEqual(code, 0)
        result = json.loads(out)["hookSpecificOutput"]
        self.assertEqual((result["hookEventName"], result["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertIn("live-verifier", result["permissionDecisionReason"])
        # the executor itself is allowed: no stdout, exit 0
        inside = self.pre("Bash", {"command": "adb shell input tap 1 2"}, agent_id="a1",
                          agent_type="quality-runner:live-verifier")
        self.assertEqual(run_normalize(["run", "live-executor-guard.py", "hook"], inside, self.root, self.env)[:2], (0, ""))
        self.assertEqual(run_normalize(["run", "live-executor-guard.py", "hook"], self.pre("Bash", {"command": "ls"}),
                                       self.root, self.env)[:2], (0, ""))

    def test_stop_gate_blocks_with_exit_2_and_reason_on_stderr(self):
        self.journal(f"<!-- P5-PLAN session={SID} cards=2 -->\n")
        stop = {"hook_event_name": "Stop", "session_id": SID, "cwd": str(self.root), "last_assistant_message": "report"}
        code, out, err = run_normalize(["run", "live-stop-gate.py"], stop, self.root, self.env)
        self.assertEqual(code, 2)
        self.assertIn("P5", err)
        self.journal(f"<!-- P5-PLAN session={SID} cards=2 -->\n<!-- P5-CLOSED session={SID} -->\n")
        self.assertEqual(run_normalize(["run", "live-stop-gate.py"], stop, self.root, self.env)[:2], (0, ""))

    def test_released_stop_becomes_system_message(self):
        self.journal(f"<!-- P5-PLAN session={SID} cards=2 -->\n")
        stop = {"hook_event_name": "Stop", "session_id": SID, "cwd": str(self.root), "stop_hook_active": True}
        codes = [run_normalize(["run", "live-stop-gate.py"], stop, self.root, self.env) for _ in range(4)]
        self.assertEqual([code[0] for code in codes[:3]], [2, 2, 2])
        code, out, err = codes[3]
        self.assertEqual(code, 0)
        self.assertIn("systemMessage", json.loads(out))

    def test_script_errors_are_loud_not_blocking(self):
        bad = self.pre("Bash", {"command": "ls"})
        code, out, err = run_normalize(["run", "blocked-claim-gate.py", "--check-last-message", str(self.tmp / "none")], bad,
                                    self.root, self.env)
        self.assertEqual(code, 1)
        self.assertIn("exit code 4", err)

    def test_subagent_only_skips_main_session(self):
        # skeptic-guard would answer exit 4 (no event of its kind) if it ran; skipped -> silent 0
        self.assertEqual(run_normalize(["run", "--subagent-only", "skeptic-guard.py", "hook"],
                                       self.pre("Read", {"file_path": "x"}), self.root, self.env)[:2], (0, ""))

    def test_run_events_records_through_the_adapter(self):
        payload = {"hook_event_name": "SessionStart", "session_id": SID, "cwd": str(self.root), "source": "startup"}
        code, out, err = run_normalize(["run", "run-events.py", "hook"], payload, self.root, self.env)
        self.assertEqual((code, out), (0, ""), err)
        rows = [json.loads(line) for line in (self.tmp / "buf" / f"{SID}.jsonl").read_text().splitlines()]
        self.assertEqual((rows[0]["ev"], rows[0]["source"]), ("session", "startup"))
        # a write of the event file by the model is denied through the PreToolUse answer
        write_result = self.pre("Write", {"file_path": str(self.root / "qa-work/quality-runner/runs/r.events.jsonl"), "content": "x"})
        code, out, err = run_normalize(["run", "run-events.py", "hook"], write_result, self.root, self.env)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_scan_adds_peak_context_and_compaction_events(self):
        transcript = self.tmp / "t.jsonl"
        transcript.write_text("\n".join(json.dumps(record) for record in [
            {"type": "assistant", "message": {"usage": {"input_tokens": 100, "cache_read_input_tokens": 900}}},
            {"type": "system", "subtype": "compact_boundary", "uuid": "u1", "timestamp": "2026-10-26T10:00:00Z",
             "compactMetadata": {"trigger": "auto", "preTokens": 5000, "postTokens": 800}},
            {"type": "assistant", "message": {"usage": {"input_tokens": 50, "cache_read_input_tokens": 200}}},
        ]) + "\n")
        stop = {"hook_event_name": "Stop", "session_id": SID, "cwd": str(self.root), "last_assistant_message": "ok",
                "transcript_path": str(transcript)}
        code, out, err = run_normalize(["run", "--scan", "run-events.py", "hook"], stop, self.root, self.env)
        self.assertEqual(code, 0, err)
        rows = [json.loads(line) for line in (self.tmp / "buf" / f"{SID}.jsonl").read_text().splitlines()]
        self.assertEqual([record["ev"] for record in rows], ["compact", "turn"])
        self.assertEqual((rows[0]["pre"], rows[0]["post"]), (5000, 800))
        self.assertEqual(rows[1]["ctx"], 1000)
        # second Stop: the offset advanced, nothing is counted twice
        run_normalize(["run", "--scan", "run-events.py", "hook"], stop, self.root, self.env)
        rows = [json.loads(line) for line in (self.tmp / "buf" / f"{SID}.jsonl").read_text().splitlines()]
        self.assertEqual([record["ev"] for record in rows], ["compact", "turn", "turn"])

    def test_bad_stdin_and_usage(self):
        self.assertEqual(run_normalize(["run", "x.py"], "not json", self.root, self.env)[0], 1)
        self.assertEqual(run_normalize(["run"], {}, self.root, self.env)[0], 64)
        self.assertEqual(run_normalize(["bogus"], {}, self.root, self.env)[0], 64)
        code, out, _ = run_normalize(["--help"], "", self.root, self.env)
        self.assertEqual(code, 0)
        self.assertIn("Exit codes", out)

    def test_session_id_is_printed_into_context(self):
        start = {"hook_event_name": "SessionStart", "session_id": SID, "cwd": str(self.root), "source": "startup"}
        code, out, err = run_normalize(["session-id"], start, self.root, self.env)
        self.assertEqual(code, 0, err)
        self.assertIn(f"session id: {SID}", out)
        self.assertIn("P5-PLAN", out)
        # after a compaction the id is repeated (the context lost it)
        code, out, _ = run_normalize(["session-id"], {**start, "source": "compact"}, self.root, self.env)
        self.assertIn(SID, out)
        # sub-agent payloads and folders without quality-runner.toml stay silent
        code, out, _ = run_normalize(["session-id"], {**start, "agent_id": "a1"}, self.root, self.env)
        self.assertEqual((code, out), (0, ""))
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        code, out, _ = run_normalize(["session-id"], {**start, "cwd": str(elsewhere)}, elsewhere, self.env)
        self.assertEqual((code, out), (0, ""))
        self.assertEqual(run_normalize(["session-id"], "not json", self.root, self.env)[0], 1)

    def test_pre_outside_project_is_silent(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            payload = {**self.pre("Bash", {"command": "ls"}), "cwd": tmp_dir}
            self.assertEqual(run_normalize(["pre"], payload, tmp_dir, self.env), (0, "", ""))

    def test_pre_allows_a_plain_call_with_every_gate_quiet(self):
        for tool, inp in (("Bash", {"command": "ls"}), ("Read", {"file_path": str(self.root / "quality-runner.toml")}),
                          ("Write", {"file_path": str(self.root / "x.md"), "content": "x"}), ("Glob", {"pattern": "*"})):
            with self.subTest(tool=tool):
                self.assertEqual(run_normalize(["pre"], self.pre(tool, inp), self.root, self.env), (0, "", ""))

    def test_pre_denies_when_the_security_guard_breaks(self):
        toml = self.root / "quality-runner.toml"
        toml.write_text(toml.read_text() + '\n[security]\ncommand_allow = ["("]\n')      # a regex that does not compile
        code, out, _ = run_normalize(["pre"], self.pre("Bash", {"command": "ls"}), self.root, self.env)
        self.assertEqual(code, 0)
        result = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(result["permissionDecision"], "deny")
        self.assertIn("security guard could not check", result["permissionDecisionReason"])

    def test_pre_runs_every_gate_and_joins_the_denials(self):
        self.journal(f"<!-- P5-PLAN session={SID} cards=2 -->\n")
        cmd = "adb shell input tap 1 2 && echo x >> qa-work/quality-runner/runs/r.events.jsonl"
        code, out, err = run_normalize(["pre"], self.pre("Bash", {"command": cmd}), self.root, self.env)
        self.assertEqual((code, err), (0, ""))
        result = json.loads(out)["hookSpecificOutput"]
        self.assertEqual((result["hookEventName"], result["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertIn("live-verifier", result["permissionDecisionReason"])        # live-executor-guard.py
        self.assertIn("run event file", result["permissionDecisionReason"])       # run-events.py
        self.assertIn("\n\n", result["permissionDecisionReason"])

    def test_pre_matches_tools_like_the_old_hook_entries(self):
        def gates(tool, **extra):
            return [gate[1] for gate in normalize.pre_gates_for({"tool_name": tool, **extra})]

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
        self.assertEqual([hook["args"][1:] for hook in pre[0]["hooks"]], [["pre"]])

    def test_session_start_hook_prints_the_id_first(self):
        hooks = json.loads((REPO / "hooks" / "hooks.json").read_text())["hooks"]["SessionStart"][0]["hooks"]
        self.assertEqual(hooks[0]["args"][1:], ["session-id"])

    def test_event_command_prints_the_normalized_event(self):
        code, out, _ = run_normalize(["event"], {"hook_event_name": "UserPromptSubmit", "session_id": SID, "cwd": "/w",
                                              "prompt": "hi"}, self.root, self.env)
        self.assertEqual(json.loads(out)["kind"], "prompt")


if __name__ == "__main__":
    unittest.main()
