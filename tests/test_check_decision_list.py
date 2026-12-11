import json
import unittest

from helpers import FIXTURES, TempProject, run_script, write

FX = FIXTURES / "check-decision-list"
S = "check-decision-list.py"
NOTES = "qa-work/feature-notes/orders"


def with_notes(tp, *names):
    for n in names:
        write(tp.root / NOTES / n, (FX / n).read_text())


class CheckDecisionList(unittest.TestCase):
    def test_help(self):
        code, out, _ = run_script(S, ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)

    def test_pass(self):
        with TempProject() as tp:
            with_notes(tp, "good.md", "no_red.md")
            code, out, err = run_script(S, [], cwd=tp.root)
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out)["notes_checked"], 1)

    def test_violations(self):
        with TempProject() as tp:
            with_notes(tp, "bad.md")
            code, out, err = run_script(S, [], cwd=tp.root)
            self.assertEqual(code, 2)
            for frag in ("without a legacy line", "without a disposition", "without a citation",
                         "without a named query"):
                self.assertIn(frag, err)

    def test_path_option(self):
        with TempProject() as tp:
            code, out, err = run_script(S, ["--path", str(FX), "--all-dates"], cwd=tp.root)
            self.assertEqual(code, 2)          # bad.md is in the fixture directory
            self.assertIn("bad.md", err)

    def test_ratchet_skips_old_notes(self):
        toml = '\n[guards]\ndecision_list_since = "2027-01-01"\n'
        with TempProject(toml) as tp:
            with_notes(tp, "bad.md")
            code, out, _ = run_script(S, [], cwd=tp.root)
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["notes_checked"], 0)

    def test_missing_notes_dir_is_input_error(self):
        with TempProject() as tp:
            code, _, err = run_script(S, [], cwd=tp.root)
            self.assertEqual(code, 4)
            self.assertIn("does not exist", err)


if __name__ == "__main__":
    unittest.main()
