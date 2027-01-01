"""check-coverage-map.py: a case file's coverage map names every rule of the feature note, each with its cases."""
import json

import pytest

from helpers import run_script

SCRIPT = "check-coverage-map.py"
ORDERS = "qa-work/test-cases/orders"


def test_help():
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert code == 0
    assert "exit codes" in out


def test_pass_with_note_and_summary(coverage_project):
    root = coverage_project("ok.md")
    code, out, err = run_script(SCRIPT, [str(root / ORDERS / "ok.md"), "--summary"], cwd=root)

    assert code == 0, err
    assert "2 cases" in json.loads(out)["summary"]


def test_violations(coverage_project):
    root = coverage_project("bad.md")
    code, _, err = run_script(SCRIPT, [str(root / ORDERS / "bad.md")], cwd=root)

    assert code == 2
    assert "TC-9.9" in err
    assert "empty cell" in err


APPROVED = "needs the shipping stand, by: PROJ-12)"


@pytest.mark.parametrize("cell_end", ["needs the shipping stand)", "needs the shipping stand, by: )",
                                      "by: PROJ-12)", "needs the shipping stand, by: pending)"])
def test_deferral_without_approval_fails(coverage_project, cell_end):
    root = coverage_project("ok.md")
    path = root / ORDERS / "ok.md"
    path.write_text(path.read_text().replace(APPROVED, cell_end))
    code, _, err = run_script(SCRIPT, [str(path)], cwd=root)

    assert code == 2
    assert "open→closed" in err


def test_gate_accepts_and_counts_pending_deferral(coverage_project):
    root = coverage_project("ok.md")
    path = root / ORDERS / "ok.md"
    path.write_text(path.read_text().replace(APPROVED, "needs the shipping stand, by: pending)"))
    code, _, err = run_script(SCRIPT, [str(path), "--gate"], cwd=root)

    assert code == 0, err
    assert "deferrals waiting for approval: 1" in err


def test_gate_still_needs_the_source_field(coverage_project):
    root = coverage_project("ok.md")
    path = root / ORDERS / "ok.md"
    path.write_text(path.read_text().replace(APPROVED, "needs the shipping stand)"))

    assert run_script(SCRIPT, [str(path), "--gate"], cwd=root)[0] == 2


def test_gate_with_all_is_usage_error(coverage_project):
    assert run_script(SCRIPT, ["--all", "--gate"], cwd=coverage_project("ok.md"))[0] == 64


def test_note_reconciliation_finds_lost_rule(coverage_project):
    root = coverage_project("ok.md")
    path = root / ORDERS / "ok.md"
    path.write_text("\n".join(line for line in path.read_text().splitlines() if "R-ORD-02" not in line) + "\n")
    code, _, err = run_script(SCRIPT, [str(path)], cwd=root)

    assert code == 2
    assert "R-ORD-02 from the note" in err


def test_file_without_map_is_violation(coverage_project):
    root = coverage_project("nomap.md")
    code, _, err = run_script(SCRIPT, [str(root / ORDERS / "nomap.md")], cwd=root)

    assert code == 2
    assert "no `## Coverage map`" in err


def test_all_flags_new_file_without_map(coverage_project):
    code, _, err = run_script(SCRIPT, ["--all"], cwd=coverage_project("ok.md", "nomap.md"))

    assert code == 2
    assert "nomap.md" in err


def test_missing_file_is_input_error(root):
    assert run_script(SCRIPT, [str(root / "nope.md")], cwd=root)[0] == 4


def test_missing_note_is_input_error(coverage_project):
    root = coverage_project("ok.md")
    (root / "qa-work/feature-notes/orders/orders.md").unlink()
    code, _, err = run_script(SCRIPT, [str(root / ORDERS / "ok.md")], cwd=root)

    assert code == 4
    assert "note" in err
