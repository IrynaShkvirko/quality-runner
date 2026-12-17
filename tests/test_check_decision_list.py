import json
import unittest

from helpers import FIXTURES, TempProject, run_script, write

FIXTURE_DIR = FIXTURES / "check-decision-list"
SCRIPT = "check-decision-list.py"
NOTES = "qa-work/feature-notes/orders"


def with_notes(transcript_path, *names):
    for name in names:
        write(transcript_path.root / NOTES / name, (FIXTURE_DIR / name).read_text())


class CheckDecisionList(unittest.TestCase):
    def test_help(self):
        code, out, _ = run_script(SCRIPT, ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)

    def test_pass(self):
        with TempProject() as transcript_path:
            with_notes(transcript_path, "good.md", "no_red.md")
            code, out, err = run_script(SCRIPT, [], cwd=transcript_path.root)
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out)["notes_checked"], 1)

    def test_violations(self):
        with TempProject() as transcript_path:
            with_notes(transcript_path, "bad.md")
            code, out, err = run_script(SCRIPT, [], cwd=transcript_path.root)
            self.assertEqual(code, 2)
            for frag in ("without a legacy line", "without a disposition", "without a citation",
                         "without a named query"):
                self.assertIn(frag, err)

    def test_path_option(self):
        with TempProject() as transcript_path:
            code, out, err = run_script(SCRIPT, ["--path", str(FIXTURE_DIR), "--all-dates"], cwd=transcript_path.root)
            self.assertEqual(code, 2)          # bad.md is in the fixture directory
            self.assertIn("bad.md", err)

    def test_ratchet_skips_old_notes(self):
        toml = '\n[guards]\ndecision_list_since = "2027-01-01"\n'
        with TempProject(toml) as transcript_path:
            with_notes(transcript_path, "bad.md")
            code, out, _ = run_script(SCRIPT, [], cwd=transcript_path.root)
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["notes_checked"], 0)

    def test_missing_notes_dir_is_input_error(self):
        with TempProject() as transcript_path:
            code, _, err = run_script(SCRIPT, [], cwd=transcript_path.root)
            self.assertEqual(code, 4)
            self.assertIn("does not exist", err)


if __name__ == "__main__":
    unittest.main()
