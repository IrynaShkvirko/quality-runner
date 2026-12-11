import json
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import FIXTURES, run_script

FX = FIXTURES / "tc"


class Tc(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.f = Path(self._td.name) / "cases.md"
        shutil.copy(FX / "cases.md", self.f)
        self.orig = self.f.read_text()

    def tearDown(self):
        self._td.cleanup()

    def tc(self, *a, stdin=None):
        return run_script("tc.py", list(a), stdin=stdin)

    def test_toc_and_open(self):
        c, out, _ = self.tc("toc", str(self.f))
        self.assertEqual(c, 0)
        self.assertIn("cases total: 3 of 3", out)
        c, out, _ = self.tc("toc", str(self.f), "--open")
        self.assertIn("TC-1.1", out)
        self.assertNotIn("TC-1.3 ·", out)

    def test_show_one_group_and_missing(self):
        c, out, _ = self.tc("show", str(self.f), "TC-1.2")
        self.assertIn("With static", out)
        self.assertNotIn("No verdicts", out)
        c, out, _ = self.tc("show", str(self.f), "1", "--no-verdicts")
        self.assertEqual(out.count("["), 3)
        self.assertNotIn("**Static verdict", out)
        self.assertNotIn("**Live verdict", out)
        c, out, _ = self.tc("show", str(self.f), "TC-7.7")
        self.assertEqual(c, 2)
        self.assertIn("not in the file", out)

    def test_verdict_insert_replace_refuse(self):
        c, out, err = self.tc("verdict", str(self.f), "TC-1.1", "--live", "--text", "🔴 Not confirmed\n• Evidence: a")
        self.assertEqual(c, 0, err)
        self.assertEqual(json.loads(out)["status"], "inserted")
        sec = self.f.read_text().split("### TC-1.1")[1].split("### TC-1.2")[0]
        self.assertIn("**Live verdict:** 🔴 Not confirmed\n  • Evidence: a", sec)
        self.assertTrue(sec.rstrip().endswith("---"))
        # existing live: refused without --replace, file intact
        before = self.f.read_text()
        c, _, err = self.tc("verdict", str(self.f), "TC-1.3", "--live", "--text", "🟣 New")
        self.assertEqual(c, 2)
        self.assertEqual(self.f.read_text(), before)
        c, out, _ = self.tc("verdict", str(self.f), "TC-1.3", "--live", "--replace", "--text", "🟣 New\n  • Evidence: new")
        self.assertEqual((c, json.loads(out)["status"]), (0, "replaced"))
        sec = self.f.read_text().split("### TC-1.3")[1]
        self.assertNotIn("old", sec)
        self.assertEqual(sec.count("**Live verdict:**"), 1)
        self.assertIn("**Static verdict:** 🟡", sec)

    def test_verdict_after_static_and_ios_from_stdin(self):
        self.tc("verdict", str(self.f), "TC-1.2", "--live", "--text", "✅ Yes")
        sec = self.f.read_text().split("### TC-1.2")[1].split("### TC-1.3")[0]
        self.assertLess(sec.index("**Static verdict:**"), sec.index("**Live verdict:** ✅ Yes"))
        c, out, _ = self.tc("verdict", str(self.f), "TC-1.3", "--ios", stdin="✅ iOS too\n")
        self.assertEqual(c, 0)
        self.assertIn("**Live verdict (iOS):** ✅ iOS too", self.f.read_text())

    def test_rejections_leave_file_intact(self):
        for args in (["TC-1.1", "--live", "--text", "  "], ["TC-1.1", "--live", "--text", "✅ x\n### TC-1.9 other"],
                     ["TC-1.1", "--live", "--text", "**Static verdict:** ✅ x"], ["TC-7.7", "--live", "--text", "✅ x"]):
            c, _, _ = self.tc("verdict", str(self.f), *args)
            self.assertEqual(c, 2, args)
            self.assertEqual(self.f.read_text(), self.orig)

    def test_usage_errors_and_missing_file(self):
        self.assertEqual(self.tc("verdict", str(self.f), "TC-1.1", "--text", "x")[0], 64)      # no kind flag
        self.assertEqual(self.tc("verdict", str(self.f), "TC-1.1", "--live", "--static", "--text", "x")[0], 64)
        c, _, err = self.tc("toc", str(self.f.parent / "none.md"))
        self.assertEqual(c, 4)
        self.assertIn("does not exist", err)
        self.assertEqual(self.tc("bogus")[0], 64)
        c, out, _ = self.tc("--help")
        self.assertEqual(c, 0)
        self.assertIn("exit codes", out)

    def test_builtin_fixtures(self):
        c, out, _ = self.tc("fixtures")
        self.assertEqual(c, 0)
        self.assertEqual(json.loads(out)["failed"], [])


if __name__ == "__main__":
    unittest.main()
