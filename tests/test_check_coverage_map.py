import json
import unittest

from helpers import FIXTURES, TempProject, run_script, write

FX = FIXTURES / "check-coverage-map"
S = "check-coverage-map.py"


def project(tp, names):
    for n in names:
        write(tp.root / "qa-work/test-cases/orders" / n, (FX / n).read_text())
    write(tp.root / "qa-work/feature-notes/orders/orders.md", (FX / "note.md").read_text())
    return tp.root / "qa-work/test-cases/orders"


class CheckCoverageMap(unittest.TestCase):
    def test_help(self):
        code, out, _ = run_script(S, ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)

    def test_pass_with_note_and_summary(self):
        with TempProject() as tp:
            d = project(tp, ["ok.md"])
            code, out, err = run_script(S, [str(d / "ok.md"), "--summary"], cwd=tp.root)
            self.assertEqual(code, 0, err)
            self.assertIn("2 cases", json.loads(out)["summary"])

    def test_violations(self):
        with TempProject() as tp:
            d = project(tp, ["bad.md"])
            code, out, err = run_script(S, [str(d / "bad.md")], cwd=tp.root)
            self.assertEqual(code, 2)
            self.assertIn("TC-9.9", err)
            self.assertIn("empty cell", err)

    def test_note_reconciliation_finds_lost_rule(self):
        with TempProject() as tp:
            d = project(tp, ["ok.md"])
            # drop the R-ORD-02 row from the map
            p = d / "ok.md"
            p.write_text("\n".join(l for l in p.read_text().splitlines() if "R-ORD-02" not in l) + "\n")
            code, _, err = run_script(S, [str(p)], cwd=tp.root)
            self.assertEqual(code, 2)
            self.assertIn("R-ORD-02 from the note", err)

    def test_file_without_map_is_violation(self):
        with TempProject() as tp:
            d = project(tp, ["nomap.md"])
            code, _, err = run_script(S, [str(d / "nomap.md")], cwd=tp.root)
            self.assertEqual(code, 2)
            self.assertIn("no `## Coverage map`", err)

    def test_all_flags_new_file_without_map(self):
        with TempProject() as tp:
            project(tp, ["ok.md", "nomap.md"])
            code, _, err = run_script(S, ["--all"], cwd=tp.root)
            self.assertEqual(code, 2)
            self.assertIn("nomap.md", err)

    def test_missing_file_is_input_error(self):
        with TempProject() as tp:
            code, _, err = run_script(S, [str(tp.root / "nope.md")], cwd=tp.root)
            self.assertEqual(code, 4)

    def test_missing_note_is_input_error(self):
        with TempProject() as tp:
            d = project(tp, ["ok.md"])
            (tp.root / "qa-work/feature-notes/orders/orders.md").unlink()
            code, _, err = run_script(S, [str(d / "ok.md")], cwd=tp.root)
            self.assertEqual(code, 4)
            self.assertIn("note", err)


if __name__ == "__main__":
    unittest.main()
