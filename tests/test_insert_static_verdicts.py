import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, run_script

FX = FIXTURES / "insert-static-verdicts"


class InsertStaticVerdicts(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.d = Path(self._td.name)
        self.tc = self.d / "cases.md"
        shutil.copy(FX / "cases.md", self.tc)

    def tearDown(self):
        self._td.cleanup()

    def run_it(self, *extra, verdicts="verdicts.md"):
        import json
        c, out, err = run_script("insert-static-verdicts.py", [str(self.tc), str(FX / verdicts), *extra])
        return c, (json.loads(out) if out.strip() else {}), err

    def test_inserts_before_separator_and_skips_had_and_deferred(self):
        c, r, err = self.run_it()
        self.assertEqual(c, 0, err)
        self.assertEqual(r["inserted"], ["TC-1.1", "TC-1.4"])
        self.assertEqual(r["already_had"], ["TC-1.2"])
        self.assertEqual(r["deferred"], ["TC-1.3"])
        text = self.tc.read_text()
        sec = text.split("### TC-1.1")[1].split("### TC-1.2")[0]
        self.assertIn("**Static verdict:** 🟡 Partly", sec)
        self.assertLess(sec.index("**Static verdict:**"), sec.rindex("---"))     # before the separator
        self.assertNotIn("Should not be inserted", text)
        self.assertEqual(text.count("---\n\n---"), 0)                            # no doubled separator
        self.assertTrue(text.rstrip().endswith("guard at line 3"))

    def test_idempotent(self):
        self.run_it()
        first = self.tc.read_text()
        c, r, _ = self.run_it()
        self.assertEqual(c, 0)
        self.assertEqual(r["inserted"], [])
        self.assertEqual(self.tc.read_text(), first)

    def test_dry_run_leaves_file(self):
        before = self.tc.read_text()
        c, r, _ = self.run_it("--dry-run")
        self.assertEqual((c, r["inserted"]), (0, ["TC-1.1", "TC-1.4"]))
        self.assertEqual(self.tc.read_text(), before)

    def test_violation_orphan_and_malformed_and_missing_case(self):
        c, r, err = self.run_it(verdicts="verdicts-orphan.md")
        self.assertEqual(c, 2)
        self.assertEqual(r["status"], "violation")
        joined = " ".join(r["violations"])
        self.assertIn("TC-9.9", joined)                       # verdict without a case
        self.assertIn("TC-1.4", joined)                       # malformed block / case left without verdict
        self.assertIn("TC-1.1", joined)                       # case without a verdict

    def test_missing_inputs(self):
        c, _, err = run_script("insert-static-verdicts.py", [str(self.d / "none.md"), str(FX / "verdicts.md")])
        self.assertEqual(c, 4)
        self.assertIn("does not exist", err)
        c, _, err = run_script("insert-static-verdicts.py", [str(self.tc), str(self.d / "none.md")])
        self.assertEqual(c, 4)

    def test_usage_and_help(self):
        self.assertEqual(run_script("insert-static-verdicts.py", [str(self.tc)])[0], 64)
        c, out, _ = run_script("insert-static-verdicts.py", ["--help"])
        self.assertEqual(c, 0)
        self.assertIn("exit codes", out)


if __name__ == "__main__":
    unittest.main()
