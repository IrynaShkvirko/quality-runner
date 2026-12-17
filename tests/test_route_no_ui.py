"""route-no-ui.py: the same no-UI observation is a bug or a security-backlog entry by `qa.no_ui_findings`."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from helpers import TempProject, run_script  # noqa: E402

SCRIPT = "route-no-ui.py"

# One observation: a viewer's direct PATCH renames an order; the docs promise 403 (oracle yes) or say nothing (no).
EXPECT = {
    "bug-with-oracle": ("new-bug", "security-backlog"),
    "ui-only-bug-in-security": ("security-backlog", "security-backlog"),
    "always-bug": ("new-bug", "new-bug"),
    "ask": ("ask", "ask"),
}


def route(extra, oracle):
    with TempProject(extra) as project:
        return run_script(SCRIPT, ["--oracle", oracle], cwd=project.root)


class RouteNoUi(unittest.TestCase):
    def test_help(self):
        code, out, _ = run_script(SCRIPT, ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)

    def test_each_value_routes_the_same_observation(self):
        for value, (with_oracle, without) in EXPECT.items():
            for oracle, want in (("yes", with_oracle), ("no", without)):
                code, out, err = route(f'no_ui_findings = "{value}"\n', oracle)
                self.assertEqual(code, 0, err)
                result = json.loads(out)
                self.assertEqual((result["setting"], result["disposition"]), (value, want), (value, oracle))

    def test_default_is_bug_with_oracle(self):
        self.assertEqual(json.loads(route("", "yes")[1])["disposition"], "new-bug")
        self.assertEqual(json.loads(route("", "no")[1])["disposition"], "security-backlog")

    def test_always_bug_without_oracle_marks_expectation_from_code(self):
        result = json.loads(route('no_ui_findings = "always-bug"\n', "no")[1])
        self.assertIn("from code, to confirm", result["expected"])

    def test_unknown_value_is_a_config_error(self):
        code, _, err = route('no_ui_findings = "bug-if-oracle"\n', "yes")
        self.assertEqual(code, 3)
        self.assertIn("expected one of", err)

    def test_show_lists_setting_risk_and_table(self):
        with TempProject('no_ui_findings = "ask"\n') as project:
            code, out, _ = run_script(SCRIPT, [], cwd=project.root)
        result = json.loads(out)
        self.assertEqual((code, result["setting"]), (0, "ask"))
        self.assertEqual(set(result["table"]), set(EXPECT))
        self.assertTrue(result["risk"])


if __name__ == "__main__":
    unittest.main()
