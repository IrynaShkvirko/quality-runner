import json
import tempfile
import unittest
from pathlib import Path

from helpers import make_project, run_script, write

SID, OTHER = "sess-aaaa-1111", "sess-bbbb-2222"
EXTRA = """
[channels.web]
tool = "playwright-mcp"

[guards]
device_tool_prefixes = ["mcp__chrome__"]
device_commands = ["stand.sh"]
device_command_patterns = ['wrapper\\.sh[^;&|\\n]*--browser']
"""
HEAD = "---\nstatus: {status}\nphases: [P1, P5]\n---\n"
PLAN = f"<!-- P5-PLAN session={SID} cards=3 -->\n"
CARD1 = f"<!-- P5-CARD session={SID} n=1 -->\nCARD-1 done\n"
CLEAN = ("CARD-2: report\nRole: admin\nInput fact: order 17 is open\nSteps: 1. open the report\n"
         "Observe: the total in the Total row.\nYou do not know the expected result — record what you see.")


def tool_event(tool_name, kind, inp=None, actor="main", sid=SID, cwd=None):
    return {"kind": "tool.before", "session_id": sid, "cwd": str(cwd), "actor": actor,
            "tool": {"name": tool_name, "kind": kind, "input": inp or {}}}


class ExecutorGuard(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self._td.name).resolve(), EXTRA)
        self.journal = self.root / "qa-work/quality-runner/runs/2026-10-26-demo-web.md"

    def tearDown(self):
        self._td.cleanup()

    def put(self, body, status="in-progress"):
        write(self.journal, HEAD.format(status=status) + body)

    def code(self, event):
        code, out, err = run_script("live-executor-guard.py", ["hook"], stdin=event, cwd=self.root)
        return code

    def test_main_session_denied_in_window(self):
        self.put(PLAN)
        playwright_event = tool_event("mcp__playwright__navigate", "mcp", {"url": "https://x.test"}, cwd=self.root)
        self.assertEqual(self.code(playwright_event), 2)

    def test_executor_allowed_other_actor_denied(self):
        self.put(PLAN)
        self.assertEqual(self.code(tool_event("mcp__playwright__navigate", "mcp", actor="live-verifier", cwd=self.root)), 0)
        self.assertEqual(self.code(tool_event("mcp__playwright__navigate", "mcp", actor="Explore", cwd=self.root)), 2)

    def test_outside_window_silent(self):
        for body, status, sid in [("CARD-1 done\n", "in-progress", SID),
                                  (PLAN + CARD1 + f"<!-- P5-CLOSED session={SID} -->\n", "in-progress", SID),
                                  (PLAN + f'<!-- P5-ABORTED session={SID} reason="pack boundary" -->\n', "in-progress", SID),
                                  (PLAN, "done", SID),
                                  (PLAN, "in-progress", OTHER)]:
            self.put(body, status)
            self.assertEqual(self.code(tool_event("mcp__playwright__x", "mcp", cwd=self.root, sid=sid if sid == OTHER else SID)),
                             0, (body, status, sid))

    def test_dispatcher_exception(self):
        dispatcher = lambda why: PLAN + f'<!-- P5-DISPATCHER session={SID} n=1 reason="{why}" -->\n'
        playwright_event = tool_event("mcp__playwright__x", "mcp", cwd=self.root)
        self.put(dispatcher("human: connect -> browser"))
        self.assertEqual(self.code(playwright_event), 0)
        self.put(dispatcher("unstable: three different results"))
        self.assertEqual(self.code(playwright_event), 0)
        self.put(dispatcher("more convenient myself"))
        self.assertEqual(self.code(playwright_event), 2)
        self.put(dispatcher("human: x") + CARD1)          # the next CARD marker closes the exception
        self.assertEqual(self.code(playwright_event), 2)

    def test_shell_device_commands(self):
        self.put(PLAN)
        for cmd, want in [("adb shell input tap 10 20", 2), ("~/.maestro/bin/maestro test x.yaml", 2),
                          ("xcrun simctl boot x", 2), ("./qa/stand.sh install", 2),
                          ("wrapper.sh admin --browser", 2), ("wrapper.sh admin", 0),
                          ("cat flows/login.yaml", 0), ("git status", 0)]:
            self.assertEqual(self.code(tool_event("Bash", "shell", {"command": cmd}, cwd=self.root)), want, cmd)
        self.assertEqual(self.code(tool_event("Bash", "shell", {"command": "adb exec-out screencap -p"},
                                      actor="live-verifier", cwd=self.root)), 0)

    def test_brief_blindness(self):
        self.put(PLAN)

        def spawn(prompt, role="live-verifier"):
            return tool_event("Agent", "spawn", {"role": role, "prompt": prompt}, cwd=self.root)

        for bad in (CLEAN + "\nCheck BUG-3.", CLEAN + "\nExpected result: 403", "Covers: TC-2.1\n" + CLEAN,
                    CLEAN + "\n**Expected outcome:** 403", CLEAN + "\n- Forecast: fails", CLEAN + "\n(static-fail in P4)",
                    CLEAN + "\nqa-work/test-cases/orders/x.md"):
            self.assertEqual(self.code(spawn(bad)), 2, bad)
        self.assertEqual(self.code(spawn(CLEAN)), 0)
        self.assertEqual(self.code(spawn("BUG-3", role="Explore")), 0)
        self.put("")
        self.assertEqual(self.code(spawn("BUG-3")), 0)         # outside the window

    def test_read_blindness(self):
        self.put(PLAN)
        read_event = lambda path, actor="live-verifier": tool_event("Read", "read", {"path": path}, actor=actor, cwd=self.root)
        self.assertEqual(self.code(read_event(f"{self.root}/qa-work/test-cases/o/f-v1.md")), 2)
        self.assertEqual(self.code(read_event(f"{self.root}/qa-work/feature-notes/o/x.md")), 2)
        self.assertEqual(self.code(read_event(str(self.journal))), 2)
        self.assertEqual(self.code(tool_event("Bash", "shell", {"command": "cd qa-work && cat test-cases/o/x.md"},
                                      actor="live-verifier", cwd=self.root)), 2)
        self.assertEqual(self.code(read_event(f"{self.root}/skills/x/references/5-executor-standard.md")), 0)
        self.assertEqual(self.code(read_event(f"{self.root}/qa-work/quality-runner/runs/evidence/x/1.png")), 0)
        self.assertEqual(self.code(read_event(f"{self.root}/qa-work/test-cases/o/x.md", actor="main")), 0)

    def test_missing_config_is_error_not_pass(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            code, out, err = run_script("live-executor-guard.py", ["hook"], cwd=tmp_dir,
                                     stdin=tool_event("Bash", "shell", {"command": "adb x"}, cwd=tmp_dir))
            self.assertEqual(code, 3)
            self.assertIn("quality-runner.toml", err)

    def test_bad_input_is_error(self):
        code, _, err = run_script("live-executor-guard.py", ["hook"], stdin="not json", cwd=self.root)
        self.assertEqual(code, 4)
        code, _, _ = run_script("live-executor-guard.py", ["hook"], stdin="", cwd=self.root)
        self.assertEqual(code, 4)
        code, _, _ = run_script("live-executor-guard.py", ["hook"], stdin={"kind": "turn.end"}, cwd=self.root)
        self.assertEqual(code, 4)

    def test_help_and_usage(self):
        code, out, _ = run_script("live-executor-guard.py", ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)
        code, _, _ = run_script("live-executor-guard.py", ["nope"])
        self.assertEqual(code, 64)

    def test_stdout_is_json(self):
        self.put(PLAN)
        code, out, _ = run_script("live-executor-guard.py", ["hook"], cwd=self.root,
                               stdin=tool_event("mcp__playwright__x", "mcp", cwd=self.root))
        result = json.loads(out)
        self.assertEqual((code, result["status"]), (2, "violation"))


if __name__ == "__main__":
    unittest.main()
