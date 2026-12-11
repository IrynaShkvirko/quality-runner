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
    e = dict(os.environ)
    e.pop("QA_FEATURE_FLOW_CONFIG", None)
    e.update(env or {})
    p = subprocess.run([sys.executable, str(SCRIPT), mode, *args], input=json.dumps(payload) if not isinstance(payload, str)
                       else payload, capture_output=True, text=True, cwd=str(cwd), env=e)
    return p.returncode, p.stdout, p.stderr


class Hygiene(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.d = Path(self._td.name).resolve()
        (self.d / "proj").mkdir()
        self.root = make_project(self.d / "proj", EXTRA)
        self.env = {"QA_HYGIENE_STATE": str(self.d / "state")}
        big = "\n".join(f"### TC-{i // 40}.{i % 40} line {i} " + "x" * 60 for i in range(800))
        self.big = big
        write(self.root / "qa-work/test-cases/orders/big.md", big)
        write(self.root / "qa-work/test-cases/orders/small.md", "### TC-1.1 small\n")
        write(self.root / "qa-work/feature-notes/orders/note.md", big)
        self.journal = self.root / "qa-work/feature-flow/runs/2026-10-26-demo-web.md"

    def tearDown(self):
        self._td.cleanup()

    def P(self, tool, ti, agent=None, s=SID, aid=None):
        x = {"session_id": s, "cwd": str(self.root), "tool_name": tool, "tool_input": ti}
        if agent:
            x["agent_type"], x["agent_id"] = agent, aid or "a1"
        return x

    def pre(self, payload):
        c, out, err = run("pre", payload, self.root, self.env)
        self.assertEqual(c, 0, err)
        return "deny" if '"deny"' in out else "allow"

    def journal_as(self, body):
        write(self.journal, body or "---\nstatus: done\n---\n")

    T, N = "qa-work/test-cases/orders/big.md", "qa-work/feature-notes/orders/note.md"

    def test_read_and_cat(self):
        d = self.root
        cases = [
            ("Read", {"file_path": f"{d}/{self.T}"}, "deny"),
            ("Read", {"file_path": f"{d}/{self.T}", "offset": 100, "limit": 200}, "allow"),
            ("Read", {"file_path": f"{d}/{self.T}", "limit": 2000}, "deny"),
            ("Read", {"file_path": f"{d}/qa-work/test-cases/orders/small.md"}, "allow"),
            ("Read", {"file_path": self.N}, "deny"),
            ("Read", {"file_path": f"{d}/skills/x/SKILL.md"}, "allow"),
            ("Bash", {"command": f"cat {self.T}"}, "deny"),
            ("Bash", {"command": f"cd {d} && cat {self.N}"}, "deny"),
            ("Bash", {"command": f"cat -n {self.T}"}, "deny"),
            ("Bash", {"command": f'cat "{self.T}"'}, "deny"),
            ("Bash", {"command": f"cat {self.T} | grep TC-5"}, "allow"),
            ("Bash", {"command": f"cat {self.T} > /tmp/copy.md"}, "allow"),
            ("Bash", {"command": f"cat {self.T} | python3 -c 'import sys'"}, "allow"),
            ("Bash", {"command": f"sed -n 1,80p {self.T}"}, "allow"),
            ("Bash", {"command": f"python3 scripts/tc.py show {self.T} TC-5.1"}, "allow"),
            ("Bash", {"command": f"git commit -m 'more {self.T}'"}, "allow"),
        ]
        for tool, ti, want in cases:
            self.assertEqual(self.pre(self.P(tool, ti)), want, (tool, ti))

    def test_deny_names_the_part_wise_reader(self):
        c, out, _ = run("pre", self.P("Read", {"file_path": f"{self.root}/{self.T}"}), self.root, self.env)
        reason = json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("tc.py toc", reason)
        c, out, _ = run("pre", self.P("Read", {"file_path": f"{self.root}/{self.N}"}), self.root, self.env)
        self.assertIn("note-section.py", json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"])

    def test_write(self):
        d = self.root
        rewrite = self.big.replace("line 5 ", "line 5 changed ")
        fresh = "\n".join(f"new content {i} " + "y" * 30 for i in range(900))
        tmpl = "\n".join(l if i % 3 else "---\n\n**Steps:**" for i, l in enumerate(fresh.split("\n")))
        cases = [
            ({"file_path": f"{d}/{self.T}", "content": rewrite}, "deny"),
            ({"file_path": f"{d}/{self.T}", "content": fresh}, "allow"),
            ({"file_path": f"{d}/{self.T}", "content": tmpl}, "allow"),
            ({"file_path": f"{d}/qa-work/test-cases/orders/new.md", "content": self.big}, "allow"),
            ({"file_path": f"{d}/{self.N}", "content": self.big}, "deny"),
        ]
        for ti, want in cases:
            self.assertEqual(self.pre(self.P("Write", ti)), want, ti["file_path"])

    def test_frames_in_phase_5_window(self):
        png = {"file_path": f"{self.root}/qa-work/feature-flow/runs/shots/1.png"}
        self.journal_as("")
        self.assertEqual(self.pre(self.P("Read", png)), "allow")                    # outside the window
        self.journal_as(PLAN)
        self.assertEqual([self.pre(self.P("Read", png)) for _ in range(3)], ["allow", "allow", "deny"])
        self.journal_as(PLAN + CARD)                                                # a new card resets the counter
        self.assertEqual(self.pre(self.P("Read", png)), "allow")
        self.assertEqual([self.pre(self.P("Read", png, agent="live-verifier", aid="v1")) for _ in range(3)],
                         ["allow", "allow", "deny"])
        self.assertEqual(self.pre(self.P("Read", png, agent="live-verifier", aid="v2")), "allow")
        self.assertEqual(self.pre(self.P("mcp__device__screenshot", {}, agent="live-verifier", aid="v1")), "deny")
        self.assertEqual(self.pre(self.P("Read", png, s="other")), "allow")         # someone else's window
        self.journal_as(PLAN + f"<!-- P5-CLOSED session={SID} -->\n" + PLAN.split("---\n", 2)[2])
        self.assertEqual(self.pre(self.P("Read", png)), "allow")

    def test_frame_tool_only_when_configured(self):
        self.journal_as(PLAN)
        for _ in range(3):
            r = self.pre(self.P("mcp__other__screenshot", {}))
        self.assertEqual(r, "allow")

    def test_legacy_markers_count_in_the_window(self):
        png = {"file_path": f"{self.root}/shots/1.png"}
        self.journal_as(f"---\nstatus: in-progress\n---\n<!-- Ф3-ПЛАН session={SID} карток=2 -->\n")   # COMPAT
        self.assertEqual([self.pre(self.P("Read", png)) for _ in range(3)], ["allow", "allow", "deny"])

    # -- post ---------------------------------------------------------------------------------------------
    def post(self, payload):
        payload = {"session_id": SID, "cwd": str(self.root), **payload}
        c, out, err = run("post", payload, self.root, self.env)
        self.assertEqual(c, 0, err)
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
        for p in ({"tool_name": "mcp__tracker__get", "tool_response": [{"type": "text", "text": "ok"}]},
                  {"tool_name": "mcp__browser__snapshot", "tool_response": [{"type": "text", "text": long}]},
                  {"tool_name": "mcp__tracker__x", "tool_response": [{"type": "text", "text": long},
                                                                     {"type": "image", "data": "x"}]}):
            self.assertIsNone(self.post(p))

    def test_post_two_outputs_two_files(self):
        import re
        paths = []
        for ch in "AB":
            new = self.post({"tool_name": "mcp__tracker__search", "tool_response": [{"type": "text", "text": ch * 20000}]})
            paths.append(re.search(r"`(qa-work/\.tool-output/[^`]+)`", new[0]["text"]).group(1))
        self.assertNotEqual(*paths)
        self.assertTrue((self.root / paths[0]).read_text().startswith("A"))
        self.assertTrue((self.root / paths[1]).read_text().startswith("B"))

    def test_post_nothing_capped_by_default(self):
        with tempfile.TemporaryDirectory() as t:
            root = make_project(Path(t).resolve())
            c, out, _ = run("post", {"cwd": str(root), "tool_name": "mcp__tracker__x",
                                     "tool_response": [{"type": "text", "text": "r" * 20000}]}, root, self.env)
            self.assertEqual((c, out.strip()), (0, ""))

    # -- contract -----------------------------------------------------------------------------------------
    def test_no_config_is_silent_zero(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t).resolve()
            write(t / "qa-work/test-cases/orders/big.md", self.big)
            c, out, err = run("pre", {"cwd": str(t), "tool_name": "Read",
                                      "tool_input": {"file_path": str(t / self.T)}}, t, self.env)
            self.assertEqual((c, out, err), (0, "", ""))

    def test_bad_config_is_loud(self):
        write(self.root / "feature-flow.toml", "not = = toml")
        c, _, err = run("pre", self.P("Read", {"file_path": "x"}), self.root, self.env)
        self.assertEqual(c, 3)
        self.assertIn("config", err)

    def test_unreadable_payload_is_error_not_pass(self):
        c, _, err = run("pre", "{not json", self.root, self.env)
        self.assertEqual(c, 1)
        self.assertIn("not a JSON", err)

    def test_help_and_usage(self):
        c, out, _ = run("--help", "", self.root)
        self.assertEqual(c, 0)
        self.assertIn("exit codes", out)
        self.assertEqual(run("bogus", "{}", self.root)[0], 64)


if __name__ == "__main__":
    unittest.main()
