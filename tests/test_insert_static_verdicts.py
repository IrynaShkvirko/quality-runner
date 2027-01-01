"""insert-static-verdicts.py: put each Phase 4 verdict into its case, once, before the case's separator."""
import pytest
from helpers import DATA, run_json, run_script

SAMPLES = DATA / "insert-static-verdicts"
SCRIPT = "insert-static-verdicts.py"


def insert(cases_file, *extra, verdicts="verdicts.md"):
    return run_json(SCRIPT, [str(cases_file), str(SAMPLES / verdicts), *extra])


def test_inserts_before_separator_and_skips_had_and_deferred(cases_file):
    code, result, err = insert(cases_file)
    text = cases_file.read_text()
    first_case = text.split("### TC-1.1")[1].split("### TC-1.2")[0]

    assert code == 0, err
    assert (result["inserted"], result["already_had"], result["deferred"]) == (["TC-1.1", "TC-1.4"], ["TC-1.2"], ["TC-1.3"])
    assert "**Static verdict:** 🟡 Partly" in first_case
    assert first_case.index("**Static verdict:**") < first_case.rindex("---")     # before the separator
    assert "Should not be inserted" not in text
    assert text.count("---\n\n---") == 0                                          # no doubled separator
    assert text.rstrip().endswith("guard at line 3")


def test_idempotent(cases_file):
    insert(cases_file)
    first = cases_file.read_text()
    code, result, _ = insert(cases_file)

    assert code == 0
    assert result["inserted"] == []
    assert cases_file.read_text() == first


def test_dry_run_leaves_file(cases_file):
    before = cases_file.read_text()
    code, result, _ = insert(cases_file, "--dry-run")

    assert (code, result["inserted"]) == (0, ["TC-1.1", "TC-1.4"])
    assert cases_file.read_text() == before


@pytest.mark.parametrize("case", ["TC-9.9", "TC-1.4", "TC-1.1"],
                         ids=["verdict-without-a-case", "malformed-block", "case-without-a-verdict"])
def test_violation_orphan_and_malformed_and_missing_case(cases_file, case):
    code, result, _ = insert(cases_file, verdicts="verdicts-orphan.md")

    assert code == 2
    assert result["status"] == "violation"
    assert case in " ".join(result["violations"])


def test_missing_cases_file_is_input_error(tmp_path):
    code, _, err = run_script(SCRIPT, [str(tmp_path / "none.md"), str(SAMPLES / "verdicts.md")])

    assert code == 4
    assert "does not exist" in err


def test_missing_verdicts_file_is_input_error(cases_file, tmp_path):
    assert run_script(SCRIPT, [str(cases_file), str(tmp_path / "none.md")])[0] == 4


def test_usage_and_help(cases_file):
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert run_script(SCRIPT, [str(cases_file)])[0] == 64
    assert code == 0
    assert "exit codes" in out
