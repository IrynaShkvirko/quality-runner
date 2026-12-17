import json
import unittest

from helpers import FIXTURES, TempProject, run_script, write

FIXTURE_DIR = FIXTURES / "check-tc-tags"
SCRIPT = "check-tc-tags.py"


def project(transcript_path, *names):
    base = transcript_path.root / "qa-work" / "test-cases"
    write(base / "_TAGS.md", (FIXTURE_DIR / "_TAGS.md").read_text())
    for name in names:
        write(base / "orders" / name, (FIXTURE_DIR / name).read_text())
    return base


class CheckTcTags(unittest.TestCase):
    def test_help(self):
        code, out, _ = run_script(SCRIPT, ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)

    def test_pass(self):
        with TempProject() as transcript_path:
            base = project(transcript_path, "ok.md")
            code, out, err = run_script(SCRIPT, [str(base / "orders" / "ok.md")], cwd=transcript_path.root)
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out)["status"], "pass")

    def test_violation(self):
        with TempProject() as transcript_path:
            base = project(transcript_path, "bad.md")
            code, out, err = run_script(SCRIPT, [str(base / "orders" / "bad.md")], cwd=transcript_path.root)
            self.assertEqual(code, 2)
            self.assertIn("mystery", err)
            self.assertIn("role — exactly one", err)
            self.assertIn("TC-1.2: no **Tags:**", err)

    def test_all_uses_ratchet(self):
        toml = '\n[guards]\nratchet_since = "2026-10-27"\n'
        with TempProject(toml) as transcript_path:
            project(transcript_path, "ok.md", "old.md")
            code, out, err = run_script(SCRIPT, ["--all"], cwd=transcript_path.root)
            self.assertEqual(code, 0, err)
            files = json.loads(out)["files"]
            self.assertEqual(len(files), 1)
            self.assertTrue(files[0].endswith("ok.md"))

    def test_missing_dictionary_is_input_error(self):
        with TempProject() as transcript_path:
            write(transcript_path.root / "x.md", "### TC-1.1 x\n")
            code, _, err = run_script(SCRIPT, [str(transcript_path.root / "x.md")], cwd=transcript_path.root)
            self.assertEqual(code, 4)
            self.assertIn("tag dictionary", err)

    def test_missing_config_is_config_error(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp_dir:
            code, _, err = run_script(SCRIPT, ["--all"], cwd=tmp_dir)
            self.assertEqual(code, 3)
            self.assertIn("quality-runner.toml", err)

    def test_no_args_is_usage_error(self):
        with TempProject() as transcript_path:
            code, _, _ = run_script(SCRIPT, [], cwd=transcript_path.root)
            self.assertEqual(code, 64)


if __name__ == "__main__":
    unittest.main()
