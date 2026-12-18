"""check-tc-verdicts.py: every case of a test-case file carries a verdict line."""
import json

import pytest
from helpers import DATA, run_script

CASES = DATA / "check-tc-verdicts"
SCRIPT = "check-tc-verdicts.py"


def test_help():
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert code == 0
    assert "exit codes" in out


def test_pass():
    code, out, _ = run_script(SCRIPT, [str(CASES / "ok.md")])

    assert code == 0
    assert json.loads(out)["status"] == "pass"


def test_violation_names_the_case():
    code, out, err = run_script(SCRIPT, [str(CASES / "missing.md")])

    assert code == 2
    assert "TC-1.2" in err
    assert json.loads(out)["results"][0]["missing"] == ["TC-1.2"]


@pytest.mark.parametrize(("args", "code", "message"), [
    (["--ios", str(CASES / "ok.md")], 2, None),
    ([str(CASES / "empty.md")], 2, "no `### TC-"),
    ([str(CASES / "nope.md")], 4, "does not exist"),
    ([], 64, None),
], ids=["ios-mode-requires-second-line", "no-cases-is-violation", "missing-file-is-input-error", "no-args-is-usage-error"])
def test_refusals(args, code, message):
    exit_code, _, err = run_script(SCRIPT, args)

    assert exit_code == code
    if message:
        assert message in err
