"""tc.py: read a test-case file by case, and write verdicts into it."""
import json

import pytest
from helpers import run_script


def run_tc(*args, stdin=None):
    return run_script("tc.py", list(args), stdin=stdin)


def section(text: str, case: str, next_case: str | None = None) -> str:
    part = text.split(f"### {case}")[1]
    return part.split(f"### {next_case}")[0] if next_case else part


def test_toc(tc_cases_file):
    code, out, _ = run_tc("toc", str(tc_cases_file))

    assert code == 0
    assert "cases total: 3 of 3" in out


def test_toc_open_cases_only(tc_cases_file):
    _, out, _ = run_tc("toc", str(tc_cases_file), "--open")

    assert "TC-1.1" in out
    assert "TC-1.3 ·" not in out


def test_show_one_case(tc_cases_file):
    _, out, _ = run_tc("show", str(tc_cases_file), "TC-1.2")

    assert "With static" in out
    assert "No verdicts" not in out


def test_show_a_group_without_verdicts(tc_cases_file):
    _, out, _ = run_tc("show", str(tc_cases_file), "1", "--no-verdicts")

    assert out.count("[") == 3
    assert "**Static verdict" not in out
    assert "**Live verdict" not in out


def test_show_a_missing_case(tc_cases_file):
    code, out, _ = run_tc("show", str(tc_cases_file), "TC-7.7")

    assert code == 2
    assert "not in the file" in out


def test_verdict_insert(tc_cases_file):
    code, out, err = run_tc("verdict", str(tc_cases_file), "TC-1.1", "--live", "--text", "🔴 Not confirmed\n• Evidence: a")
    case = section(tc_cases_file.read_text(), "TC-1.1", "TC-1.2")

    assert code == 0, err
    assert json.loads(out)["status"] == "inserted"
    assert "**Live verdict:** 🔴 Not confirmed\n  • Evidence: a" in case
    assert case.rstrip().endswith("---")


def test_verdict_existing_live_is_refused_without_replace(tc_cases_file):
    before = tc_cases_file.read_text()
    code, _, _ = run_tc("verdict", str(tc_cases_file), "TC-1.3", "--live", "--text", "🟣 New")

    assert code == 2
    assert tc_cases_file.read_text() == before


def test_verdict_replace(tc_cases_file):
    code, out, _ = run_tc("verdict", str(tc_cases_file), "TC-1.3", "--live", "--replace", "--text", "🟣 New\n  • Evidence: new")
    case = section(tc_cases_file.read_text(), "TC-1.3")

    assert (code, json.loads(out)["status"]) == (0, "replaced")
    assert "old" not in case
    assert case.count("**Live verdict:**") == 1
    assert "**Static verdict:** 🟡" in case


def test_live_verdict_goes_after_the_static_one(tc_cases_file):
    run_tc("verdict", str(tc_cases_file), "TC-1.2", "--live", "--text", "✅ Yes")
    case = section(tc_cases_file.read_text(), "TC-1.2", "TC-1.3")

    assert case.index("**Static verdict:**") < case.index("**Live verdict:** ✅ Yes")


def test_ios_verdict_from_stdin(tc_cases_file):
    code, _, _ = run_tc("verdict", str(tc_cases_file), "TC-1.3", "--ios", stdin="✅ iOS too\n")

    assert code == 0
    assert "**Live verdict (iOS):** ✅ iOS too" in tc_cases_file.read_text()


@pytest.mark.parametrize("args", [
    ["TC-1.1", "--live", "--text", "  "],
    ["TC-1.1", "--live", "--text", "✅ x\n### TC-1.9 other"],
    ["TC-1.1", "--live", "--text", "**Static verdict:** ✅ x"],
    ["TC-7.7", "--live", "--text", "✅ x"],
], ids=["blank", "case-heading-inside", "static-label-inside", "unknown-case"])
def test_rejections_leave_file_intact(tc_cases_file, args):
    before = tc_cases_file.read_text()
    code, _, _ = run_tc("verdict", str(tc_cases_file), *args)

    assert code == 2
    assert tc_cases_file.read_text() == before


@pytest.mark.parametrize("args", [["TC-1.1", "--text", "x"], ["TC-1.1", "--live", "--static", "--text", "x"]],
                         ids=["no-kind-flag", "two-kind-flags"])
def test_verdict_usage_errors(tc_cases_file, args):
    assert run_tc("verdict", str(tc_cases_file), *args)[0] == 64


def test_missing_file(tc_cases_file):
    code, _, err = run_tc("toc", str(tc_cases_file.parent / "none.md"))

    assert code == 4
    assert "does not exist" in err


def test_unknown_command_and_help():
    code, out, _ = run_tc("--help")

    assert run_tc("bogus")[0] == 64
    assert code == 0
    assert "exit codes" in out


def test_builtin_fixtures():
    code, out, _ = run_tc("fixtures")

    assert code == 0
    assert json.loads(out)["failed"] == []
