import json
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, run_script

FIXTURE_DIR = FIXTURES / "tc"


class TcCommand(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.cases_file = Path(self._td.name) / "cases.md"
        shutil.copy(FIXTURE_DIR / "cases.md", self.cases_file)
        self.orig = self.cases_file.read_text()

    def tearDown(self):
        self._td.cleanup()

    def run_tc(self, *args, stdin=None):
        return run_script("tc.py", list(args), stdin=stdin)

    def test_toc_and_open(self):
        code, out, _ = self.run_tc("toc", str(self.cases_file))
        self.assertEqual(code, 0)
        self.assertIn("cases total: 3 of 3", out)
        code, out, _ = self.run_tc("toc", str(self.cases_file), "--open")
        self.assertIn("TC-1.1", out)
        self.assertNotIn("TC-1.3 ·", out)

    def test_show_one_group_and_missing(self):
        code, out, _ = self.run_tc("show", str(self.cases_file), "TC-1.2")
        self.assertIn("With static", out)
        self.assertNotIn("No verdicts", out)
        code, out, _ = self.run_tc("show", str(self.cases_file), "1", "--no-verdicts")
        self.assertEqual(out.count("["), 3)
        self.assertNotIn("**Static verdict", out)
        self.assertNotIn("**Live verdict", out)
        code, out, _ = self.run_tc("show", str(self.cases_file), "TC-7.7")
        self.assertEqual(code, 2)
        self.assertIn("not in the file", out)

    def test_verdict_insert_replace_refuse(self):
        code, out, err = self.run_tc("verdict", str(self.cases_file), "TC-1.1", "--live", "--text", "🔴 Not confirmed\n• Evidence: a")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["status"], "inserted")
        sec = self.cases_file.read_text().split("### TC-1.1")[1].split("### TC-1.2")[0]
        self.assertIn("**Live verdict:** 🔴 Not confirmed\n  • Evidence: a", sec)
        self.assertTrue(sec.rstrip().endswith("---"))
        # existing live: refused without --replace, file intact
        before = self.cases_file.read_text()
        code, _, err = self.run_tc("verdict", str(self.cases_file), "TC-1.3", "--live", "--text", "🟣 New")
        self.assertEqual(code, 2)
        self.assertEqual(self.cases_file.read_text(), before)
        code, out, _ = self.run_tc("verdict", str(self.cases_file), "TC-1.3", "--live", "--replace", "--text", "🟣 New\n  • Evidence: new")
        self.assertEqual((code, json.loads(out)["status"]), (0, "replaced"))
        sec = self.cases_file.read_text().split("### TC-1.3")[1]
        self.assertNotIn("old", sec)
        self.assertEqual(sec.count("**Live verdict:**"), 1)
        self.assertIn("**Static verdict:** 🟡", sec)

    def test_verdict_after_static_and_ios_from_stdin(self):
        self.run_tc("verdict", str(self.cases_file), "TC-1.2", "--live", "--text", "✅ Yes")
        sec = self.cases_file.read_text().split("### TC-1.2")[1].split("### TC-1.3")[0]
        self.assertLess(sec.index("**Static verdict:**"), sec.index("**Live verdict:** ✅ Yes"))
        code, out, _ = self.run_tc("verdict", str(self.cases_file), "TC-1.3", "--ios", stdin="✅ iOS too\n")
        self.assertEqual(code, 0)
        self.assertIn("**Live verdict (iOS):** ✅ iOS too", self.cases_file.read_text())

    def test_rejections_leave_file_intact(self):
        for args in (["TC-1.1", "--live", "--text", "  "], ["TC-1.1", "--live", "--text", "✅ x\n### TC-1.9 other"],
                     ["TC-1.1", "--live", "--text", "**Static verdict:** ✅ x"], ["TC-7.7", "--live", "--text", "✅ x"]):
            code, _, _ = self.run_tc("verdict", str(self.cases_file), *args)
            self.assertEqual(code, 2, args)
            self.assertEqual(self.cases_file.read_text(), self.orig)

    def test_usage_errors_and_missing_file(self):
        self.assertEqual(self.run_tc("verdict", str(self.cases_file), "TC-1.1", "--text", "x")[0], 64)      # no kind flag
        self.assertEqual(self.run_tc("verdict", str(self.cases_file), "TC-1.1", "--live", "--static", "--text", "x")[0], 64)
        code, _, err = self.run_tc("toc", str(self.cases_file.parent / "none.md"))
        self.assertEqual(code, 4)
        self.assertIn("does not exist", err)
        self.assertEqual(self.run_tc("bogus")[0], 64)
        code, out, _ = self.run_tc("--help")
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)

    def test_builtin_fixtures(self):
        code, out, _ = self.run_tc("fixtures")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["failed"], [])


if __name__ == "__main__":
    unittest.main()
