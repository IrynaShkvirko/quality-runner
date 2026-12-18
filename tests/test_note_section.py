"""note-section.py: print a feature note's sections by number, title, phase or as Read ranges."""
import re

import pytest
from helpers import DATA, run_script

NOTES = DATA / "note-section"
NOTE = str(NOTES / "note.md")
SKILL_MD = {"QUALITY_RUNNER_SKILL_MD": str(NOTES / "SKILL.md")}
SCRIPT = "note-section.py"


def test_toc_ignores_headings_in_code_blocks():
    code, out, _ = run_script(SCRIPT, [NOTE, "--toc"])

    assert code == 0
    assert "1. Purpose" in out
    assert "  Entry points" in out
    assert "not a heading" not in out


def test_section_by_number_and_left_out_report():
    code, out, _ = run_script(SCRIPT, [NOTE, "3"])

    assert code == 0
    assert "rules text" in out
    assert "decision text" in out                    # an un-numbered ## belongs to §3
    assert "purpose text" not in out
    assert "not printed" in out
    assert "§1" in out


def test_section_by_title_and_unknown_names_reported():
    _, out, _ = run_script(SCRIPT, [NOTE, "decision list", "nonsense"])

    assert "decision text" in out
    assert "not in the note: nonsense" in out


def test_phase_map():
    code, out, _ = run_script(SCRIPT, [NOTE, "--phase", "P2"], env=SKILL_MD)
    _, dispatcher, _ = run_script(SCRIPT, [NOTE, "--phase", "dispatcher"], env=SKILL_MD)

    assert code == 0
    for text in ("header", "Status: draft", "rules text", "purpose text"):
        assert text in out
    assert "flows text" not in out
    assert "flows text" in dispatcher


def test_ranges():
    code, out, _ = run_script(SCRIPT, [NOTE, "4", "--ranges"])

    assert code == 0
    assert re.search(r"Read .*note\.md offset=\d+ limit=\d+", out)
    assert "flows text" not in out


def test_nothing_found_is_a_violation_not_a_pass():
    code, out, _ = run_script(SCRIPT, [NOTE, "nonsense"])

    assert code == 2
    assert "not in the note" in out


@pytest.mark.parametrize(("args", "env", "message"), [
    ([str(NOTES / "none.md"), "--toc"], None, "does not exist"),
    ([NOTE, "--phase", "P2"], {"QUALITY_RUNNER_SKILL_MD": str(NOTES / "missing-skill.md")}, None),
    ([NOTE, "--phase", "P6"], SKILL_MD, "no row"),                    # no such row in the map
], ids=["missing-note", "missing-skill-md", "phase-without-a-row"])
def test_missing_inputs(args, env, message):
    code, _, err = run_script(SCRIPT, args, env=env)

    assert code == 4
    if message:
        assert message in err


@pytest.mark.parametrize("args", [[], [NOTE, "--phase"]], ids=["no-args", "phase-without-value"])
def test_usage_errors(args):
    assert run_script(SCRIPT, args)[0] == 64


def test_help():
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert code == 0
    assert "exit codes" in out
