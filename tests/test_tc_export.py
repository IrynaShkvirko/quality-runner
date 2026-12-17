import csv
import io
import json
import unittest

from helpers import TempProject, run_script, write

SCRIPT = "tc-export.py"

CASES = """# Orders — regression

## Coverage map

| Rule | Technique | Cases |
|---|---|---|
| R-1 | — | TC-1.1 |

## Cases

### TC-1.1 Manager renames an order

**Priority:** High
**Severity:** major
**Type:** regression
**Behavior:** positive
**Role:** manager

> A template hint that must not leak into the export.

**Tags:** orders, regression, positive, manager

**Preconditions:**
- Maria (manager) is signed in
- The order `Brake service` exists

**Steps:**
1. Click **Rename** on `Brake service`
   - the dialog opens
2. Type `Van 7` and press **OK**
   - "Saved" is shown
   - the row shows "Van 7"

**Expected final result:**
- The order is stored as "Van 7"

**Notes:** Ticket DEMO-1.

**Live verdict:** ✅ live-confirmed
  • Evidence: screenshot 1

---

### TC-1.2 Viewer cannot rename

**Priority:** Medium
**Severity:** normal
**Type:** regression
**Behavior:** permission
**Role:** viewer
**TMS ID:** C1042

**Tags:** orders, regression, permission, viewer

**Preconditions:**
- Victor (viewer) is signed in

**Steps:**
1. Open the orders page
   - no **Rename** button

**Live verdict:** 🔴 live-fail — the button is visible
  • Evidence: screenshot 2

---

### TC-1.3 Deferred case

**Priority:** Low
**Severity:** minor
**Type:** regression
**Behavior:** edge-case
**Role:** manager

**Tags:** orders, regression, edge-case, manager

**Steps:**
1. Do the thing
   - it works

**Live verdict:** 🔧 grounding-failure

---

## Checklist before the run

- Environment: dev
"""


def rows(path):
    return list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8"))))


def project(transcript_path, toml_extra=""):
    path = transcript_path.root / "qa-work" / "test-cases" / "orders" / "regression-v1.0.md"
    write(path, CASES)
    return path


class TcExport(unittest.TestCase):
    def test_help(self):
        code, out, _ = run_script(SCRIPT, ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out.lower())

    def test_case_layout_default_path(self):
        with TempProject() as transcript_path:
            path = project(transcript_path)
            code, out, err = run_script(SCRIPT, [str(path)], cwd=transcript_path.root)
            self.assertEqual(code, 0, err)
            res = json.loads(out)
            self.assertEqual((res["cases"], res["rows"]), (3, 3))
            out_csv = transcript_path.root / "qa-work" / "tms-export" / "orders-regression-v1.0.csv"
            self.assertEqual(res["out"], str(out_csv))
            rows_out = rows(out_csv)
            self.assertEqual([item["ID"] for item in rows_out], ["TC-1.1", "TC-1.2", "TC-1.3"])
            first = rows_out[0]
            self.assertEqual(first["Title"], "Manager renames an order")
            self.assertEqual(first["Section"], "orders")
            self.assertEqual(first["Priority"], "High")
            self.assertEqual(first["Role"], "manager")
            self.assertEqual(first["Preconditions"], "- Maria (manager) is signed in\n- The order `Brake service` exists")
            self.assertEqual(first["Steps"], "1. Click **Rename** on `Brake service`\n2. Type `Van 7` and press **OK**")
            self.assertEqual(first["Expected"], '1. the dialog opens\n2. "Saved" is shown; the row shows "Van 7"')
            self.assertEqual(first["Final expected"], '- The order is stored as "Van 7"')
            self.assertEqual(first["Notes"], "Ticket DEMO-1.")
            self.assertNotIn("template hint", out_csv.read_text())
            self.assertNotIn("Result", first)            # results only on request
            self.assertEqual(rows_out[1]["TMS ID"], "C1042")

    def test_step_layout(self):
        with TempProject() as transcript_path:
            path = project(transcript_path)
            out_csv = transcript_path.root / "out.csv"
            code, out, err = run_script(SCRIPT, [str(path), "--layout", "step", "--out", str(out_csv)], cwd=transcript_path.root)
            self.assertEqual(code, 0, err)
            rows_out = rows(out_csv)
            self.assertEqual(len(rows_out), 4)                  # 2 + 1 + 1 steps
            self.assertEqual([item["ID"] for item in rows_out], ["TC-1.1", "TC-1.1", "TC-1.2", "TC-1.3"])
            self.assertEqual(rows_out[1]["Title"], "")           # continuation row: case fields only on the first row
            self.assertEqual(rows_out[1]["Steps"], "Type `Van 7` and press **OK**")
            self.assertEqual(rows_out[1]["Expected"], '"Saved" is shown\nthe row shows "Van 7"')

    def test_results_and_only_new(self):
        with TempProject() as transcript_path:
            path = project(transcript_path)
            out_csv = transcript_path.root / "r.csv"
            code, out, err = run_script(SCRIPT, [str(path), "--results", "--only-new", "--out", str(out_csv)], cwd=transcript_path.root)
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out)["skipped_with_tms_id"], 1)
            by_id = {item["ID"]: item for item in rows(out_csv)}
            self.assertEqual(set(by_id), {"TC-1.1", "TC-1.3"})
            self.assertEqual(by_id["TC-1.1"]["Result"], "passed")
            self.assertIn("screenshot 1", by_id["TC-1.1"]["Result comment"])
            self.assertEqual(by_id["TC-1.3"]["Result"], "retest")   # unmapped mark

    def test_config_columns_map_and_strip(self):
        toml = ('\n[tms]\nmarkdown = "strip"\ncsv_delimiter = ";"\n'
                'columns = { Title = "Summary", Severity = "", Notes = "" }\nresult_map = { "🔧" = "skipped" }\n')
        with TempProject(toml) as transcript_path:
            path = project(transcript_path)
            out_csv = transcript_path.root / "c.csv"
            code, out, err = run_script(SCRIPT, [str(path), "--results", "--out", str(out_csv)], cwd=transcript_path.root)
            self.assertEqual(code, 0, err)
            rows_out = list(csv.DictReader(io.StringIO(out_csv.read_text()), delimiter=";"))
            self.assertIn("Summary", rows_out[0])
            self.assertNotIn("Severity", rows_out[0])
            self.assertNotIn("Notes", rows_out[0])
            self.assertEqual(rows_out[0]["Steps"], "1. Click Rename on Brake service\n2. Type Van 7 and press OK")
            self.assertEqual(rows_out[1]["Result"], "failed")
            self.assertEqual(rows_out[2]["Result"], "skipped")

    def test_unknown_column_is_config_error(self):
        with TempProject('\n[tms]\ncolumns = { Nonsense = "X" }\n') as transcript_path:
            path = project(transcript_path)
            code, _, err = run_script(SCRIPT, [str(path), "--out", str(transcript_path.root / "x.csv")], cwd=transcript_path.root)
            self.assertEqual(code, 3)
            self.assertIn("Nonsense", err)

    def test_no_cases_is_violation(self):
        with TempProject() as transcript_path:
            path = transcript_path.root / "empty.md"
            write(path, "# nothing here\n")
            code, _, err = run_script(SCRIPT, [str(path), "--out", str(transcript_path.root / "x.csv")], cwd=transcript_path.root)
            self.assertEqual(code, 2)
            self.assertFalse((transcript_path.root / "x.csv").exists())

    def test_missing_file_is_input_error(self):
        with TempProject() as transcript_path:
            code, _, _ = run_script(SCRIPT, [str(transcript_path.root / "nope.md")], cwd=transcript_path.root)
            self.assertEqual(code, 4)


if __name__ == "__main__":
    unittest.main()
