import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from helpers import REPO, make_project, write  # noqa: E402

SCRIPT = REPO / "adapters" / "claude-code" / "output-hygiene.py"
SID = "sess-hyg-1"
EXTRA = """
[guards]
output_cap_tool_patterns = ["tracker"]
frame_tools = ["mcp__device__screenshot"]
"""
PLAN = f"---\nstatus: in-progress\n---\n<!-- P5-PLAN session={SID} cards=2 -->\n"
CARD = f"<!-- P5-CARD session={SID} n=1 -->\n"


def run(mode, payload, cwd, env=None, args=()):
    proc_env = dict(os.environ)
    proc_env.pop("QUALITY_RUNNER_CONFIG", None)
    proc_env.update(env or {})
    completed = subprocess.run([sys.executable, str(SCRIPT), mode, *args], input=json.dumps(payload) if not isinstance(payload, str)
                       else payload, capture_output=True, text=True, cwd=str(cwd), env=proc_env)
    return completed.returncode, completed.stdout, completed.stderr


class Hygiene(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self._td.name).resolve()
        (self.tmp_root / "proj").mkdir()
        self.root = make_project(self.tmp_root / "proj", EXTRA)
        self.env = {"QA_HYGIENE_STATE": str(self.tmp_root / "state")}
        big = "\n".join(f"### TC-{i // 40}.{i % 40} line {i} " + "x" * 60 for i in range(800))
        self.big = big
        write(self.root / "qa-work/test-cases/orders/big.md", big)
        write(self.root / "qa-work/test-cases/orders/small.md", "### TC-1.1 small\n")
        write(self.root / "qa-work/feature-notes/orders/note.md", big)
        self.journal = self.root / "qa-work/quality-runner/runs/2026-10-26-demo-web.md"

    def tearDown(self):
        self._td.cleanup()

    def payload_for(self, tool, tool_input, agent=None, sid=SID, aid=None):
        payload = {"session_id": sid, "cwd": str(self.root), "tool_name": tool, "tool_input": tool_input}
        if agent:
            payload["agent_type"], payload["agent_id"] = agent, aid or "a1"
        return payload

    def pre(self, payload):
        code, out, err = run("pre", payload, self.root, self.env)
        self.assertEqual(code, 0, err)
        return "deny" if '"deny"' in out else "allow"

    def journal_as(self, body):
        write(self.journal, body or "---\nstatus: done\n---\n")

    BIG_CASES, NOTE = "qa-work/test-cases/orders/big.md", "qa-work/feature-notes/orders/note.md"

    def test_read_and_cat(self):
        root = self.root
        cases = [
            ("Read", {"file_path": f"{root}/{self.BIG_CASES}"}, "deny"),
            ("Read", {"file_path": f"{root}/{self.BIG_CASES}", "offset": 100, "limit": 200}, "allow"),
            ("Read", {"file_path": f"{root}/{self.BIG_CASES}", "limit": 2000}, "deny"),
            ("Read", {"file_path": f"{root}/qa-work/test-cases/orders/small.md"}, "allow"),
            ("Read", {"file_path": self.NOTE}, "deny"),
            ("Read", {"file_path": f"{root}/skills/x/SKILL.md"}, "allow"),
            ("Bash", {"command": f"cat {self.BIG_CASES}"}, "deny"),
            ("Bash", {"command": f"cd {root} && cat {self.NOTE}"}, "deny"),
            ("Bash", {"command": f"cat -n {self.BIG_CASES}"}, "deny"),
            ("Bash", {"command": f'cat "{self.BIG_CASES}"'}, "deny"),
            ("Bash", {"command": f"cat {self.BIG_CASES} | grep TC-5"}, "allow"),
            ("Bash", {"command": f"cat {self.BIG_CASES} > /tmp/copy.md"}, "allow"),
            ("Bash", {"command": f"cat {self.BIG_CASES} | python3 -c 'import sys'"}, "allow"),
            ("Bash", {"command": f"sed -n 1,80p {self.BIG_CASES}"}, "allow"),
            ("Bash", {"command": f"python3 scripts/cases/tc.py show {self.BIG_CASES} TC-5.1"}, "allow"),
            ("Bash", {"command": f"git commit -m 'more {self.BIG_CASES}'"}, "allow"),
        ]
        for tool, tool_input, want in cases:
            self.assertEqual(self.pre(self.payload_for(tool, tool_input)), want, (tool, tool_input))

    def test_deny_names_the_part_wise_reader(self):
        code, out, _ = run("pre", self.payload_for("Read", {"file_path": f"{self.root}/{self.BIG_CASES}"}), self.root, self.env)
        reason = json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("tc.py toc", reason)
        code, out, _ = run("pre", self.payload_for("Read", {"file_path": f"{self.root}/{self.NOTE}"}), self.root, self.env)
        self.assertIn("note-section.py", json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"])

    def test_write(self):
        root = self.root
        rewrite = self.big.replace("line 5 ", "line 5 changed ")
        fresh = "\n".join(f"new content {i} " + "y" * 30 for i in range(900))
        tmpl = "\n".join(line if i % 3 else "---\n\n**Steps:**" for i, line in enumerate(fresh.split("\n")))
        cases = [
            ({"file_path": f"{root}/{self.BIG_CASES}", "content": rewrite}, "deny"),
            ({"file_path": f"{root}/{self.BIG_CASES}", "content": fresh}, "allow"),
            ({"file_path": f"{root}/{self.BIG_CASES}", "content": tmpl}, "allow"),
            ({"file_path": f"{root}/qa-work/test-cases/orders/new.md", "content": self.big}, "allow"),
            ({"file_path": f"{root}/{self.NOTE}", "content": self.big}, "deny"),
        ]
        for tool_input, want in cases:
            self.assertEqual(self.pre(self.payload_for("Write", tool_input)), want, tool_input["file_path"])

    def test_frames_in_phase_5_window(self):
        png = {"file_path": f"{self.root}/qa-work/quality-runner/runs/shots/1.png"}
        self.journal_as("")
        self.assertEqual(self.pre(self.payload_for("Read", png)), "allow")                    # outside the window
        self.journal_as(PLAN)
        self.assertEqual([self.pre(self.payload_for("Read", png)) for _ in range(3)], ["allow", "allow", "deny"])
        self.journal_as(PLAN + CARD)                                                # a new card resets the counter
        self.assertEqual(self.pre(self.payload_for("Read", png)), "allow")
        self.assertEqual([self.pre(self.payload_for("Read", png, agent="live-verifier", aid="v1")) for _ in range(3)],
                         ["allow", "allow", "deny"])
        self.assertEqual(self.pre(self.payload_for("Read", png, agent="live-verifier", aid="v2")), "allow")
        self.assertEqual(self.pre(self.payload_for("mcp__device__screenshot", {}, agent="live-verifier", aid="v1")), "deny")
        self.assertEqual(self.pre(self.payload_for("Read", png, sid="other")), "allow")         # someone else's window
        self.journal_as(PLAN + f"<!-- P5-CLOSED session={SID} -->\n" + PLAN.split("---\n", 2)[2])
        self.assertEqual(self.pre(self.payload_for("Read", png)), "allow")

    def test_frame_tool_only_when_configured(self):
        self.journal_as(PLAN)
        for _ in range(3):
            result = self.pre(self.payload_for("mcp__other__screenshot", {}))
        self.assertEqual(result, "allow")

    # -- post ---------------------------------------------------------------------------------------------
    def post(self, payload):
        payload = {"session_id": SID, "cwd": str(self.root), **payload}
        code, out, err = run("post", payload, self.root, self.env)
        self.assertEqual(code, 0, err)
        return json.loads(out)["hookSpecificOutput"]["updatedToolOutput"] if out.strip() else None

    def test_post_caps_configured_tools(self):
        long = "r" * 20000
        new = self.post({"tool_name": "mcp__x__tracker_search", "tool_response": [{"type": "text", "text": long}]})
        self.assertIsInstance(new, list)
        self.assertLess(len(new[0]["text"]), 6500)
        self.assertIn("qa-work/.tool-output/", new[0]["text"])
        new = self.post({"tool_name": "mcp__tracker__get", "tool_response": {"content": [{"type": "text", "text": long}],
                                                                              "isError": False}})
        self.assertIsInstance(new, dict)
        self.assertIn("isError", new)
        self.assertIsInstance(self.post({"tool_name": "mcp__tracker__get", "tool_response": long}), str)
        for hook_payload in ({"tool_name": "mcp__tracker__get", "tool_response": [{"type": "text", "text": "ok"}]},
                  {"tool_name": "mcp__browser__snapshot", "tool_response": [{"type": "text", "text": long}]},
                  {"tool_name": "mcp__tracker__x", "tool_response": [{"type": "text", "text": long},
                                                                     {"type": "image", "data": "x"}]}):
            self.assertIsNone(self.post(hook_payload))

    def test_post_two_outputs_two_files(self):
        import re
        paths = []
        for letter in "AB":
            new = self.post({"tool_name": "mcp__tracker__search", "tool_response": [{"type": "text", "text": letter * 20000}]})
            paths.append(re.search(r"`(qa-work/\.tool-output/[^`]+)`", new[0]["text"]).group(1))
        self.assertNotEqual(*paths)
        self.assertTrue((self.root / paths[0]).read_text().startswith("A"))
        self.assertTrue((self.root / paths[1]).read_text().startswith("B"))

    def test_post_nothing_capped_by_default(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = make_project(Path(tmp_dir).resolve())
            code, out, _ = run("post", {"cwd": str(root), "tool_name": "mcp__tracker__x",
                                     "tool_response": [{"type": "text", "text": "r" * 20000}]}, root, self.env)
            self.assertEqual((code, out.strip()), (0, ""))

    # -- contract -----------------------------------------------------------------------------------------
    def test_no_config_is_silent_zero(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_dir = Path(tmp_dir).resolve()
            write(tmp_dir / "qa-work/test-cases/orders/big.md", self.big)
            code, out, err = run("pre", {"cwd": str(tmp_dir), "tool_name": "Read",
                                      "tool_input": {"file_path": str(tmp_dir / self.BIG_CASES)}}, tmp_dir, self.env)
            self.assertEqual((code, out, err), (0, "", ""))

    def test_bad_config_is_loud(self):
        write(self.root / "quality-runner.toml", "not = = toml")
        code, _, err = run("pre", self.payload_for("Read", {"file_path": "x"}), self.root, self.env)
        self.assertEqual(code, 3)
        self.assertIn("config", err)

    def test_unreadable_payload_is_error_not_pass(self):
        code, _, err = run("pre", "{not json", self.root, self.env)
        self.assertEqual(code, 1)
        self.assertIn("not a JSON", err)

    def test_help_and_usage(self):
        code, out, _ = run("--help", "", self.root)
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)
        self.assertEqual(run("bogus", "{}", self.root)[0], 64)


if __name__ == "__main__":
    unittest.main()
