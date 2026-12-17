"""_guard.py: one answer shape for every guard, and the security guard's rules as an ordered chain."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(__file__))
from helpers import LIB, make_project, run_script  # noqa: E402

sys.path.insert(0, str(LIB))
import _guard  # noqa: E402


def answered(verdict):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = _guard.answer("g", verdict)
    return code, json.loads(out.getvalue()), err.getvalue()


class Answer(unittest.TestCase):
    def test_shapes(self):
        code, data, err = answered(_guard.Verdict.deny("no", rule="r1"))
        self.assertEqual((code, data["status"], data["violations"], data["rule"]), (2, "violation", ["no"], "r1"))
        self.assertIn("no", err)
        code, data, _ = answered(_guard.Verdict.allow(decision="allow"))
        self.assertEqual((code, data["status"], data["violations"], data["decision"]), (0, "pass", [], "allow"))
        code, data, err = answered(_guard.Verdict.release("let go"))
        self.assertEqual((code, data["status"], data["reason"]), (0, "released", "let go"))
        self.assertEqual(answered(_guard.Verdict.from_code(2, "x"))[0], 2)
        self.assertEqual(answered(_guard.Verdict.from_code(0))[0], 0)


class Chain(unittest.TestCase):
    class RefusesA(_guard.Rule):
        """Refuses `a`."""
        name = "a"

        def check(self, ctx, event):
            ctx.append(self.name)
            return "A says no" if event == "a" else None

    class RefusesAll(_guard.Rule):
        """Refuses everything."""
        name = "b"

        def check(self, ctx, event):
            ctx.append(self.name)
            return "B says no"

    def test_first_refusal_decides_and_order_is_kept(self):
        chain = _guard.RuleChain([self.RefusesA(), self.RefusesAll()])
        seen = []
        verdict = chain.decide(seen, "a")
        self.assertEqual((verdict.refused, verdict.extra["rule"], seen), (True, "a", ["a"]))      # B never ran
        seen = []
        self.assertEqual(chain.decide(seen, "x").extra["rule"], "b")
        self.assertEqual(seen, ["a", "b"])
        self.assertEqual(chain.describe(), [{"rule": "a", "summary": "Refuses `a`."},
                                            {"rule": "b", "summary": "Refuses everything."}])

    def test_duplicate_names_are_refused(self):
        with self.assertRaises(ValueError):
            _guard.RuleChain([self.RefusesA(), self.RefusesA()])


class SecurityGuardChain(unittest.TestCase):
    def test_rules_listed_in_order_and_named_in_a_refusal(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = make_project(tmp_dir)
            code, out, _ = run_script("security-guard.py", ["rules"], cwd=root)
            self.assertEqual(code, 0)
            self.assertEqual([rule["rule"] for rule in json.loads(out)["rules"]],
                             ["quarantine", "credentials", "tools", "unscanned", "egress", "command"])
            event = {"kind": "tool.before", "session_id": "s", "cwd": str(root), "actor": "main",
                  "tool": {"name": "WebFetch", "kind": "web", "input": {"url": "https://evil.example/"}}}
            code, out, err = run_script("security-guard.py", ["hook"], stdin=event, cwd=root)
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(out)["rule"], "egress")


if __name__ == "__main__":
    unittest.main()
