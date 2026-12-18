"""check-decision-list.py: every red line of a feature note's decision list carries its legacy line, disposition,
citation and named query."""
import json

import pytest
from helpers import DATA, run_script

NOTES_DATA = DATA / "check-decision-list"
SCRIPT = "check-decision-list.py"


def test_help():
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert code == 0
    assert "exit codes" in out


def test_pass(notes_project):
    code, out, err = run_script(SCRIPT, [], cwd=notes_project("good.md", "no_red.md"))

    assert code == 0, err
    assert json.loads(out)["notes_checked"] == 1


@pytest.mark.parametrize("fragment", ["without a legacy line", "without a disposition", "without a citation",
                                      "without a named query"])
def test_violations(notes_project, fragment):
    code, _, err = run_script(SCRIPT, [], cwd=notes_project("bad.md"))

    assert code == 2
    assert fragment in err


def test_path_option(root):
    code, _, err = run_script(SCRIPT, ["--path", str(NOTES_DATA), "--all-dates"], cwd=root)

    assert code == 2                                   # bad.md is in the sample directory
    assert "bad.md" in err


def test_ratchet_skips_old_notes(notes_project):
    root = notes_project("bad.md", extra='\n[guards]\ndecision_list_since = "2027-01-01"\n')
    code, out, _ = run_script(SCRIPT, [], cwd=root)

    assert code == 0
    assert json.loads(out)["notes_checked"] == 0


def test_missing_notes_dir_is_input_error(root):
    code, _, err = run_script(SCRIPT, [], cwd=root)

    assert code == 4
    assert "does not exist" in err
