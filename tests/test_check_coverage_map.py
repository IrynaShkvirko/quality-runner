import json
import unittest

from helpers import FIXTURES, TempProject, run_script, write

FIXTURE_DIR = FIXTURES / "check-coverage-map"
SCRIPT = "check-coverage-map.py"


def project(transcript_path, names):
    for name in names:
        write(transcript_path.root / "qa-work/test-cases/orders" / name, (FIXTURE_DIR / name).read_text())
    write(transcript_path.root / "qa-work/feature-notes/orders/orders.md", (FIXTURE_DIR / "note.md").read_text())
    return transcript_path.root / "qa-work/test-cases/orders"


class CheckCoverageMap(unittest.TestCase):
    def test_help(self):
        code, out, _ = run_script(SCRIPT, ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)

    def test_pass_with_note_and_summary(self):
        with TempProject() as transcript_path:
            folder = project(transcript_path, ["ok.md"])
            code, out, err = run_script(SCRIPT, [str(folder / "ok.md"), "--summary"], cwd=transcript_path.root)
            self.assertEqual(code, 0, err)
            self.assertIn("2 cases", json.loads(out)["summary"])

    def test_violations(self):
        with TempProject() as transcript_path:
            folder = project(transcript_path, ["bad.md"])
            code, out, err = run_script(SCRIPT, [str(folder / "bad.md")], cwd=transcript_path.root)
            self.assertEqual(code, 2)
            self.assertIn("TC-9.9", err)
            self.assertIn("empty cell", err)

    def test_note_reconciliation_finds_lost_rule(self):
        with TempProject() as transcript_path:
            folder = project(transcript_path, ["ok.md"])
            # drop the R-ORD-02 row from the map
            path = folder / "ok.md"
            path.write_text("\n".join(line for line in path.read_text().splitlines() if "R-ORD-02" not in line) + "\n")
            code, _, err = run_script(SCRIPT, [str(path)], cwd=transcript_path.root)
            self.assertEqual(code, 2)
            self.assertIn("R-ORD-02 from the note", err)

    def test_file_without_map_is_violation(self):
        with TempProject() as transcript_path:
            folder = project(transcript_path, ["nomap.md"])
            code, _, err = run_script(SCRIPT, [str(folder / "nomap.md")], cwd=transcript_path.root)
            self.assertEqual(code, 2)
            self.assertIn("no `## Coverage map`", err)

    def test_all_flags_new_file_without_map(self):
        with TempProject() as transcript_path:
            project(transcript_path, ["ok.md", "nomap.md"])
            code, _, err = run_script(SCRIPT, ["--all"], cwd=transcript_path.root)
            self.assertEqual(code, 2)
            self.assertIn("nomap.md", err)

    def test_missing_file_is_input_error(self):
        with TempProject() as transcript_path:
            code, _, err = run_script(SCRIPT, [str(transcript_path.root / "nope.md")], cwd=transcript_path.root)
            self.assertEqual(code, 4)

    def test_missing_note_is_input_error(self):
        with TempProject() as transcript_path:
            folder = project(transcript_path, ["ok.md"])
            (transcript_path.root / "qa-work/feature-notes/orders/orders.md").unlink()
            code, _, err = run_script(SCRIPT, [str(folder / "ok.md")], cwd=transcript_path.root)
            self.assertEqual(code, 4)
            self.assertIn("note", err)


if __name__ == "__main__":
    unittest.main()
