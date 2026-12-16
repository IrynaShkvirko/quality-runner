import json
import shutil
import unittest

from helpers import FIXTURES, TempProject, run_script, write

FX = FIXTURES / "check-tc-tags"
S = "check-tc-tags.py"


def project(tp, *names):
    base = tp.root / "qa-work" / "test-cases"
    write(base / "_TAGS.md", (FX / "_TAGS.md").read_text())
    for n in names:
        write(base / "orders" / n, (FX / n).read_text())
    return base


class CheckTcTags(unittest.TestCase):
    def test_help(self):
        code, out, _ = run_script(S, ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)

    def test_pass(self):
        with TempProject() as tp:
            base = project(tp, "ok.md")
            code, out, err = run_script(S, [str(base / "orders" / "ok.md")], cwd=tp.root)
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out)["status"], "pass")

    def test_violation(self):
        with TempProject() as tp:
            base = project(tp, "bad.md")
            code, out, err = run_script(S, [str(base / "orders" / "bad.md")], cwd=tp.root)
            self.assertEqual(code, 2)
            self.assertIn("mystery", err)
            self.assertIn("role — exactly one", err)
            self.assertIn("TC-1.2: no **Tags:**", err)

    def test_all_uses_ratchet(self):
        toml = '\n[guards]\nratchet_since = "2026-10-27"\n'
        with TempProject(toml) as tp:
            project(tp, "ok.md", "old.md")
            code, out, err = run_script(S, ["--all"], cwd=tp.root)
            self.assertEqual(code, 0, err)
            files = json.loads(out)["files"]
            self.assertEqual(len(files), 1)
            self.assertTrue(files[0].endswith("ok.md"))

    def test_missing_dictionary_is_input_error(self):
        with TempProject() as tp:
            write(tp.root / "x.md", "### TC-1.1 x\n")
            code, _, err = run_script(S, [str(tp.root / "x.md")], cwd=tp.root)
            self.assertEqual(code, 4)
            self.assertIn("tag dictionary", err)

    def test_missing_config_is_config_error(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            code, _, err = run_script(S, ["--all"], cwd=d)
            self.assertEqual(code, 3)
            self.assertIn("quality-runner.toml", err)

    def test_no_args_is_usage_error(self):
        with TempProject() as tp:
            code, _, _ = run_script(S, [], cwd=tp.root)
            self.assertEqual(code, 64)


if __name__ == "__main__":
    unittest.main()
