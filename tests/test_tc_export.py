"""tc-export.py: test cases to a TMS import CSV - one row per case or per step, results on request."""
import csv
import io
import json

import pytest
from helpers import run_script, write

SCRIPT = "tc-export.py"
CONFIGURED = ('\n[tms]\nmarkdown = "strip"\ncsv_delimiter = ";"\n'
              'columns = { Title = "Summary", Severity = "", Notes = "" }\nresult_map = { "🔧" = "skipped" }\n')


def csv_rows(path, delimiter=","):
    return list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8")), delimiter=delimiter))


def test_help():
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert code == 0
    assert "exit codes" in out.lower()


def test_case_layout_default_path(export_cases):
    root, path = export_cases()
    code, out, err = run_script(SCRIPT, [str(path)], cwd=root)
    result = json.loads(out)
    out_csv = root / "qa-work" / "tms-export" / "orders-regression-v1.0.csv"

    assert code == 0, err
    assert (result["cases"], result["rows"]) == (3, 3)
    assert result["out"] == str(out_csv)
    assert [item["ID"] for item in csv_rows(out_csv)] == ["TC-1.1", "TC-1.2", "TC-1.3"]


@pytest.mark.parametrize(("column", "value"), [
    ("Title", "Manager renames an order"),
    ("Section", "orders"),
    ("Priority", "High"),
    ("Role", "manager"),
    ("Preconditions", "- Maria (manager) is signed in\n- The order `Brake service` exists"),
    ("Steps", "1. Click **Rename** on `Brake service`\n2. Type `Van 7` and press **OK**"),
    ("Expected", '1. the dialog opens\n2. "Saved" is shown; the row shows "Van 7"'),
    ("Final expected", '- The order is stored as "Van 7"'),
    ("Notes", "Ticket DEMO-1."),
])
def test_case_layout_fields(export_cases, column, value):
    root, path = export_cases()
    run_script(SCRIPT, [str(path)], cwd=root)

    assert csv_rows(root / "qa-work" / "tms-export" / "orders-regression-v1.0.csv")[0][column] == value


def test_case_layout_leaves_hints_and_results_out_and_keeps_the_tms_id(export_cases):
    root, path = export_cases()
    run_script(SCRIPT, [str(path)], cwd=root)
    out_csv = root / "qa-work" / "tms-export" / "orders-regression-v1.0.csv"
    rows = csv_rows(out_csv)

    assert "template hint" not in out_csv.read_text()
    assert "Result" not in rows[0]                          # results only on request
    assert rows[1]["TMS ID"] == "C1042"


def test_step_layout(export_cases):
    root, path = export_cases()
    out_csv = root / "out.csv"
    code, _, err = run_script(SCRIPT, [str(path), "--layout", "step", "--out", str(out_csv)], cwd=root)
    rows = csv_rows(out_csv)

    assert code == 0, err
    assert [item["ID"] for item in rows] == ["TC-1.1", "TC-1.1", "TC-1.2", "TC-1.3"]      # 2 + 1 + 1 steps
    assert rows[1]["Title"] == ""                       # continuation row: case fields only on the first row
    assert rows[1]["Steps"] == "Type `Van 7` and press **OK**"
    assert rows[1]["Expected"] == '"Saved" is shown\nthe row shows "Van 7"'


def test_results_and_only_new(export_cases):
    root, path = export_cases()
    out_csv = root / "r.csv"
    code, out, err = run_script(SCRIPT, [str(path), "--results", "--only-new", "--out", str(out_csv)], cwd=root)
    by_id = {item["ID"]: item for item in csv_rows(out_csv)}

    assert code == 0, err
    assert json.loads(out)["skipped_with_tms_id"] == 1
    assert set(by_id) == {"TC-1.1", "TC-1.3"}
    assert by_id["TC-1.1"]["Result"] == "passed"
    assert "screenshot 1" in by_id["TC-1.1"]["Result comment"]
    assert by_id["TC-1.3"]["Result"] == "retest"                 # an unmapped mark


def test_config_columns_map_and_strip(export_cases):
    root, path = export_cases(CONFIGURED)
    out_csv = root / "c.csv"
    code, _, err = run_script(SCRIPT, [str(path), "--results", "--out", str(out_csv)], cwd=root)
    rows = csv_rows(out_csv, delimiter=";")

    assert code == 0, err
    assert "Summary" in rows[0]
    assert "Severity" not in rows[0]
    assert "Notes" not in rows[0]
    assert rows[0]["Steps"] == "1. Click Rename on Brake service\n2. Type Van 7 and press OK"
    assert (rows[1]["Result"], rows[2]["Result"]) == ("failed", "skipped")


def test_unknown_column_is_config_error(export_cases):
    root, path = export_cases('\n[tms]\ncolumns = { Nonsense = "X" }\n')
    code, _, err = run_script(SCRIPT, [str(path), "--out", str(root / "x.csv")], cwd=root)

    assert code == 3
    assert "Nonsense" in err


def test_no_cases_is_violation(root):
    path = write(root / "empty.md", "# nothing here\n")
    code, _, _ = run_script(SCRIPT, [str(path), "--out", str(root / "x.csv")], cwd=root)

    assert code == 2
    assert not (root / "x.csv").exists()


def test_missing_file_is_input_error(root):
    assert run_script(SCRIPT, [str(root / "nope.md")], cwd=root)[0] == 4
