import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, run_script

FIXTURE_DIR = FIXTURES / "insert-static-verdicts"


class InsertStaticVerdicts(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self._td.name)
        self.cases_file = self.tmp_root / "cases.md"
        shutil.copy(FIXTURE_DIR / "cases.md", self.cases_file)

    def tearDown(self):
        self._td.cleanup()

    def run_it(self, *extra, verdicts="verdicts.md"):
        import json
        code, out, err = run_script("insert-static-verdicts.py", [str(self.cases_file), str(FIXTURE_DIR / verdicts), *extra])
        return code, (json.loads(out) if out.strip() else {}), err

    def test_inserts_before_separator_and_skips_had_and_deferred(self):
        code, result, err = self.run_it()
        self.assertEqual(code, 0, err)
        self.assertEqual(result["inserted"], ["TC-1.1", "TC-1.4"])
        self.assertEqual(result["already_had"], ["TC-1.2"])
        self.assertEqual(result["deferred"], ["TC-1.3"])
        text = self.cases_file.read_text()
        sec = text.split("### TC-1.1")[1].split("### TC-1.2")[0]
        self.assertIn("**Static verdict:** 🟡 Partly", sec)
        self.assertLess(sec.index("**Static verdict:**"), sec.rindex("---"))     # before the separator
        self.assertNotIn("Should not be inserted", text)
        self.assertEqual(text.count("---\n\n---"), 0)                            # no doubled separator
        self.assertTrue(text.rstrip().endswith("guard at line 3"))

    def test_idempotent(self):
        self.run_it()
        first = self.cases_file.read_text()
        code, result, _ = self.run_it()
        self.assertEqual(code, 0)
        self.assertEqual(result["inserted"], [])
        self.assertEqual(self.cases_file.read_text(), first)

    def test_dry_run_leaves_file(self):
        before = self.cases_file.read_text()
        code, result, _ = self.run_it("--dry-run")
        self.assertEqual((code, result["inserted"]), (0, ["TC-1.1", "TC-1.4"]))
        self.assertEqual(self.cases_file.read_text(), before)

    def test_violation_orphan_and_malformed_and_missing_case(self):
        code, result, err = self.run_it(verdicts="verdicts-orphan.md")
        self.assertEqual(code, 2)
        self.assertEqual(result["status"], "violation")
        joined = " ".join(result["violations"])
        self.assertIn("TC-9.9", joined)                       # verdict without a case
        self.assertIn("TC-1.4", joined)                       # malformed block / case left without verdict
        self.assertIn("TC-1.1", joined)                       # case without a verdict

    def test_missing_inputs(self):
        code, _, err = run_script("insert-static-verdicts.py", [str(self.tmp_root / "none.md"), str(FIXTURE_DIR / "verdicts.md")])
        self.assertEqual(code, 4)
        self.assertIn("does not exist", err)
        code, _, err = run_script("insert-static-verdicts.py", [str(self.cases_file), str(self.tmp_root / "none.md")])
        self.assertEqual(code, 4)

    def test_usage_and_help(self):
        self.assertEqual(run_script("insert-static-verdicts.py", [str(self.cases_file)])[0], 64)
        code, out, _ = run_script("insert-static-verdicts.py", ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)


if __name__ == "__main__":
    unittest.main()
