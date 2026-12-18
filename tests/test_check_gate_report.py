"""check-gate-report.py: a gate report has its figures, decision, footer lines and Details line, in plain words."""
import json
import shutil
import subprocess
import sys

import pytest
from factories.reports import gate_report, p6_report
from helpers import DATA, SCRIPTS, run_script, write

SAMPLES = DATA / "check-gate-report"
SCRIPT = "check-gate-report.py"
OUTPUT = SCRIPTS.parent / "assets" / "output"
GO_ON = "**Decision:** go on. *I recommend this.*"
FRESH = "Context freshness: unchanged since 2026-12-11T17:40Z"
MATRIX_SKIPPED = "Module matrix: skipped — no module matrix (none)"


def check(path):
    return run_script(SCRIPT, ["--file", str(path)])


def test_help():
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert code == 0
    assert "exit codes" in out


def test_pass():
    code, out, err = check(SAMPLES / "ok.md")

    assert code == 0, err
    assert json.loads(out)["reports"] == 1


@pytest.mark.parametrize("fragment", ["no line of figures", "no **Decision:**", "no `Details:` line", "code address", "jargon"])
def test_violation(fragment):
    code, _, err = check(SAMPLES / "bad.md")

    assert code == 2
    assert fragment in err


@pytest.mark.parametrize(("extra", "code", "message"), [
    ([], 2, "Module matrix:"),
    ([MATRIX_SKIPPED], 2, "Security backlog:"),
    (["Security backlog: 1 — a viewer renames by a direct request", MATRIX_SKIPPED], 0, None),
], ids=["no-module-matrix-line", "no-security-backlog-line", "both-lines"])
def test_p6_report_needs_the_module_matrix_and_security_backlog_lines(tmp_path, extra, code, message):
    exit_code, _, err = check(write(tmp_path / "r.md", p6_report(extra)))

    assert exit_code == code, err
    if message:
        assert message in err


def test_other_phases_do_not_need_the_p6_lines(tmp_path):
    report = p6_report(phase="P4", heading="## P4 · By the code — x")

    assert check(write(tmp_path / "r.md", report))[0] == 0


def test_no_report_in_file_is_violation(tmp_path):
    code, _, err = check(write(tmp_path / "r.md", "# nothing\n"))

    assert code == 2
    assert "no report" in err


@pytest.mark.parametrize(("footer", "gap", "code"), [
    ([], "", 2),
    (["Context gaps: none", "Tokens: not recorded - no event file", "Security: quarantined 0"], "\n", 0),
], ids=["without", "with"])
def test_phase1_report_needs_the_context_gaps_line(tmp_path, footer, gap, code):
    report = gate_report("## P1 · As is — x", "`1 commit under the ticket · 2 roles`",
                         "**Decision:** scope as is. *I recommend this.*", footer, "Details: note §2", details_gap=gap)
    exit_code, _, err = check(write(tmp_path / "r.md", report))

    assert exit_code == code, err
    if code:
        assert "no `Context gaps:` line" in err


@pytest.mark.parametrize(("footer", "gap", "code"), [
    ([], "", 2),
    ([FRESH, "Tokens: P2 1.2M · run 3.1M", "Security: quarantined 0"], "\n", 0),
], ids=["without", "with"])
def test_phase2_to_6_report_needs_the_freshness_line(tmp_path, footer, gap, code):
    exit_code, _, err = check(write(tmp_path / "r.md", gate_report("## P2 · Rules — x", "`8 rules`", GO_ON, footer,
                                                                    details_gap=gap)))

    assert exit_code == code, err
    if code:
        assert "no `Context freshness:` line" in err


def test_every_phase_needs_the_tokens_line(tmp_path):
    report = gate_report("## P3 · Cases — x", "`8 rules`", GO_ON, [FRESH, "Security: quarantined 0"], "Details: note §4",
                         details_gap="\n")
    code, _, err = check(write(tmp_path / "r.md", report))

    assert code == 2
    assert "no `Tokens:` line" in err
    assert "--phase P3" in err


def test_the_copied_tokens_line_does_not_count_toward_the_size_limit(tmp_path):
    report = gate_report("## P3 · Cases — x", "`8 rules`", GO_ON, [FRESH, "Security: quarantined 0", "Tokens: P3 " + "x" * 1600],
                         "Details: note §4", details_gap="\n")

    assert check(write(tmp_path / "r.md", report))[0] == 0


def test_missing_file_is_input_error():
    assert check(SAMPLES / "nope.md")[0] == 4


def test_examples_mode_checks_the_shipped_templates():
    code, out, err = run_script(SCRIPT, [])

    assert OUTPUT.is_dir()
    assert code == 0, err
    assert json.loads(out)["reports"] >= 6


def test_examples_mode_without_templates_is_input_error(tmp_path):
    # A copy of the scripts in a skill folder that has no assets/output: the script must exit 4, never skip.
    scripts = tmp_path / "skill" / "scripts"
    shutil.copytree(SCRIPTS, scripts, ignore=shutil.ignore_patterns("__pycache__"))
    completed = subprocess.run([sys.executable, str(scripts / "checks" / SCRIPT)], capture_output=True, text=True, cwd=tmp_path)

    assert completed.returncode == 4, completed.stderr
    assert "template directory" in completed.stderr


def test_transcript_mode_measures_only(tmp_path):
    record = {"type": "assistant", "message": {"content": [{"type": "text", "text": "\n".join(["x"] * 12)}]}}
    code, out, _ = run_script(SCRIPT, ["--transcript", str(write(tmp_path / "t.jsonl", json.dumps(record) + "\n"))])

    assert code == 0
    assert json.loads(out)["long_messages"] == 1
