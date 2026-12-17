import json
import unittest
from pathlib import Path

from helpers import FIXTURES, SCRIPTS, run_script, write

FIXTURE_DIR = FIXTURES / "check-gate-report"
SCRIPT = "check-gate-report.py"
OUTPUT = SCRIPTS.parent / "assets" / "output"


class CheckGateReport(unittest.TestCase):
    def test_help(self):
        code, out, _ = run_script(SCRIPT, ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)

    def test_pass(self):
        code, out, err = run_script(SCRIPT, ["--file", str(FIXTURE_DIR / "ok.md")])
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["reports"], 1)

    def test_violation(self):
        code, out, err = run_script(SCRIPT, ["--file", str(FIXTURE_DIR / "bad.md")])
        self.assertEqual(code, 2)
        for frag in ("no line of figures", "no **Decision:**", "no `Details:` line", "code address", "jargon"):
            self.assertIn(frag, err)

    def test_p6_report_needs_the_module_matrix_line(self):
        import tempfile
        import os
        body = ("`2 bugs → 2 tickets`\n\n**Conclusion:** ok.\n\n| What we found | Why it matters |\n|---|---|\n"
                "| a | b |\n\n**Decision:**\n1. File a? *I recommend yes.*\n\nContext freshness: unchanged since 2026-12-11T17:40Z\nTokens: P6 0.96M · run 12.10M\nSecurity: quarantined 0 · code suspects 0\n{mm}Details: note §6\n")
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = write(os.path.join(tmp_dir, "r.md"), "## P6 · Report — x\n\n" + body.format(mm=""))
            code, _, err = run_script(SCRIPT, ["--file", str(path)])
            self.assertEqual(code, 2)
            self.assertIn("Module matrix:", err)
            path = write(os.path.join(tmp_dir, "r.md"), "## P6 · Report — x\n\n"
                      + body.format(mm="Module matrix: skipped — no module matrix (none)\n"))
            code, _, err = run_script(SCRIPT, ["--file", str(path)])
            self.assertEqual(code, 2)
            self.assertIn("Security backlog:", err)
            path = write(os.path.join(tmp_dir, "r.md"), "## P6 · Report — x\n\n"
                      + body.format(mm="Security backlog: 1 — a viewer renames by a direct request\n"
                                       "Module matrix: skipped — no module matrix (none)\n"))
            self.assertEqual(run_script(SCRIPT, ["--file", str(path)])[0], 0)
            # other phases do not need it (negative control)
            path = write(os.path.join(tmp_dir, "r.md"), "## P4 · By the code — x\n\n" + body.format(mm="").replace("P6 0.96M", "P4 0.96M"))
            self.assertEqual(run_script(SCRIPT, ["--file", str(path)])[0], 0)

    def test_no_report_in_file_is_violation(self):
        import tempfile
        import os
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = write(os.path.join(tmp_dir, "r.md"), "# nothing\n")
            code, _, err = run_script(SCRIPT, ["--file", str(path)])
            self.assertEqual(code, 2)
            self.assertIn("no report", err)

    def test_phase1_report_needs_the_context_gaps_line(self):
        import tempfile
        import os
        body = ("`1 commit under the ticket · 2 roles`\n\n**Conclusion:** ok.\n\n| What we found | Why it matters |\n"
                "|---|---|\n| a | b |\n\n**Decision:** scope as is. *I recommend this.*\n\n")
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = write(os.path.join(tmp_dir, "r.md"), "## P1 · As is — x\n" + body + "Details: note §2\n")
            code, _, err = run_script(SCRIPT, ["--file", str(path)])
            self.assertEqual(code, 2)
            self.assertIn("no `Context gaps:` line", err)
            path = write(os.path.join(tmp_dir, "r.md"), "## P1 · As is — x\n" + body + "Context gaps: none\nTokens: not recorded - no event file\nSecurity: quarantined 0\n\nDetails: note §2\n")
            code, _, err = run_script(SCRIPT, ["--file", str(path)])
            self.assertEqual(code, 0, err)

    def test_phase2_to_6_report_needs_the_freshness_line(self):
        import tempfile
        import os
        body = ("`8 rules`\n\n**Conclusion:** ok.\n\n| What we found | Why it matters |\n|---|---|\n| a | b |\n\n"
                "**Decision:** go on. *I recommend this.*\n\n")
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = write(os.path.join(tmp_dir, "r.md"), "## P2 · Rules — x\n" + body + "Details: note §3\n")
            code, _, err = run_script(SCRIPT, ["--file", str(path)])
            self.assertEqual(code, 2)
            self.assertIn("no `Context freshness:` line", err)
            path = write(os.path.join(tmp_dir, "r.md"), "## P2 · Rules — x\n" + body +
                      "Context freshness: unchanged since 2026-12-11T17:40Z\nTokens: P2 1.2M · run 3.1M\nSecurity: quarantined 0\n\nDetails: note §3\n")
            self.assertEqual(run_script(SCRIPT, ["--file", str(path)])[0], 0)

    def test_every_phase_needs_the_tokens_line(self):
        import tempfile
        import os
        body = ("`8 rules`\n\n**Conclusion:** ok.\n\n| What we found | Why it matters |\n|---|---|\n| a | b |\n\n"
                "**Decision:** go on. *I recommend this.*\n\nContext freshness: unchanged since 2026-12-11T17:40Z\n"
                "Security: quarantined 0\n")
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = write(os.path.join(tmp_dir, "r.md"), "## P3 · Cases — x\n" + body + "\nDetails: note §4\n")
            code, _, err = run_script(SCRIPT, ["--file", str(path)])
            self.assertEqual(code, 2)
            self.assertIn("no `Tokens:` line", err)
            self.assertIn("--phase P3", err)
            long = "Tokens: P3 " + "x" * 1600       # the copied line does not count toward the size limit
            path = write(os.path.join(tmp_dir, "r.md"), "## P3 · Cases — x\n" + body + long + "\n\nDetails: note §4\n")
            self.assertEqual(run_script(SCRIPT, ["--file", str(path)])[0], 0)

    def test_missing_file_is_input_error(self):
        code, _, err = run_script(SCRIPT, ["--file", str(FIXTURE_DIR / "nope.md")])
        self.assertEqual(code, 4)

    def test_examples_mode_checks_the_shipped_templates(self):
        self.assertTrue(OUTPUT.is_dir())
        code, out, err = run_script(SCRIPT, [])
        self.assertEqual(code, 0, err)
        self.assertGreaterEqual(json.loads(out)["reports"], 6)

    def test_examples_mode_without_templates_is_input_error(self):
        # A copy of the scripts in a skill folder that has no assets/output: the script must exit 4, never skip.
        import shutil
        import subprocess
        import sys
        import tempfile
        with tempfile.TemporaryDirectory() as tmp_dir:
            scripts = Path(tmp_dir) / "skill" / "scripts"
            shutil.copytree(SCRIPTS, scripts, ignore=shutil.ignore_patterns("__pycache__"))
            completed = subprocess.run([sys.executable, str(scripts / "checks" / SCRIPT)], capture_output=True, text=True, cwd=tmp_dir)
            self.assertEqual(completed.returncode, 4, completed.stderr)
            self.assertIn("template directory", completed.stderr)

    def test_transcript_mode_measures_only(self):
        import tempfile
        import os
        line = json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "\n".join(["x"] * 12)}]}})
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = write(os.path.join(tmp_dir, "t.jsonl"), line + "\n")
            code, out, _ = run_script(SCRIPT, ["--transcript", str(path)])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["long_messages"], 1)


if __name__ == "__main__":
    unittest.main()
