import json
import unittest

from helpers import TempProject, run_script, write

SCRIPT = "check-module-matrix.py"


def run_md(status="closed", modules="[orders]", platform="web"):
    return f"---\nstatus: {status}\nmodules: {modules}\nplatform: {platform}\n---\nbody\n"


class CheckModuleMatrix(unittest.TestCase):
    def test_help(self):
        code, out, _ = run_script(SCRIPT, ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)

    def test_pass(self):
        with TempProject() as transcript_path:
            write(transcript_path.root / "qa-work/quality-runner/runs/r1.md", run_md())
            write(transcript_path.root / "qa-work/test-cases/orders/coverage-matrix.md", "# m\n")
            code, out, err = run_script(SCRIPT, [], cwd=transcript_path.root)
            self.assertEqual(code, 0, err)

    def test_missing_matrix_is_violation(self):
        with TempProject() as transcript_path:
            write(transcript_path.root / "qa-work/quality-runner/runs/r1.md", run_md())
            code, out, err = run_script(SCRIPT, [], cwd=transcript_path.root)
            self.assertEqual(code, 2)
            self.assertIn("orders", err)

    def test_mobile_matrix_lives_in_mobile_subdir(self):
        with TempProject() as transcript_path:
            write(transcript_path.root / "qa-work/quality-runner/runs/r1.md", run_md(platform="mobile"))
            write(transcript_path.root / "qa-work/test-cases/orders/coverage-matrix.md", "# web matrix only\n")
            code, _, err = run_script(SCRIPT, [], cwd=transcript_path.root)
            self.assertEqual(code, 2)
            self.assertIn("mobile/orders/coverage-matrix.md", err)
            write(transcript_path.root / "qa-work/test-cases/mobile/orders/coverage-matrix.md", "# m\n")
            code, _, err = run_script(SCRIPT, [], cwd=transcript_path.root)
            self.assertEqual(code, 0, err)

    def test_debt_does_not_block(self):
        toml = '\n[guards]\nmatrix_debt_modules = ["orders"]\n'
        with TempProject(toml) as transcript_path:
            write(transcript_path.root / "qa-work/quality-runner/runs/r1.md", run_md())
            code, out, err = run_script(SCRIPT, [], cwd=transcript_path.root)
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out)["debt"], ["orders"])

    def test_open_runs_are_ignored(self):
        with TempProject() as transcript_path:
            write(transcript_path.root / "qa-work/quality-runner/runs/r1.md", run_md(status="in-progress"))
            code, _, _ = run_script(SCRIPT, [], cwd=transcript_path.root)
            self.assertEqual(code, 0)

    def test_missing_runs_dir_is_input_error(self):
        with TempProject() as transcript_path:
            code, _, err = run_script(SCRIPT, [], cwd=transcript_path.root)
            self.assertEqual(code, 4)


if __name__ == "__main__":
    unittest.main()
