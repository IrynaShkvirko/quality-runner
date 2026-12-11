import json
import shutil
import unittest
from pathlib import Path

from helpers import FIXTURES, run_script

FX = FIXTURES / "check-tc-verdicts"
S = "check-tc-verdicts.py"


class CheckTcVerdicts(unittest.TestCase):
    def test_help(self):
        code, out, _ = run_script(S, ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)

    def test_pass(self):
        code, out, _ = run_script(S, [str(FX / "ok.md")])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["status"], "pass")

    def test_violation_names_the_case(self):
        code, out, err = run_script(S, [str(FX / "missing.md")])
        self.assertEqual(code, 2)
        self.assertIn("TC-1.2", err)
        self.assertEqual(json.loads(out)["results"][0]["missing"], ["TC-1.2"])

    def test_ios_mode_requires_second_line(self):
        code, _, _ = run_script(S, ["--ios", str(FX / "ok.md")])
        self.assertEqual(code, 2)

    def test_no_cases_is_violation(self):
        code, _, err = run_script(S, [str(FX / "empty.md")])
        self.assertEqual(code, 2)
        self.assertIn("no `### TC-", err)

    def test_missing_file_is_input_error(self):
        code, _, err = run_script(S, [str(FX / "nope.md")])
        self.assertEqual(code, 4)
        self.assertIn("does not exist", err)

    def test_no_args_is_usage_error(self):
        code, _, _ = run_script(S, [])
        self.assertEqual(code, 64)


if __name__ == "__main__":
    unittest.main()
