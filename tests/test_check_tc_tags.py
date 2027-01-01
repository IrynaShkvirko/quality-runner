"""check-tc-tags.py: every case carries tags from the project's tag dictionary."""
import json

from helpers import run_script, write

SCRIPT = "check-tc-tags.py"
ORDERS = "qa-work/test-cases/orders"


def test_help():
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert code == 0
    assert "exit codes" in out


def test_pass(tags_project):
    root = tags_project("ok.md")
    code, out, err = run_script(SCRIPT, [str(root / ORDERS / "ok.md")], cwd=root)

    assert code == 0, err
    assert json.loads(out)["status"] == "pass"


def test_violation(tags_project):
    root = tags_project("bad.md")
    code, _, err = run_script(SCRIPT, [str(root / ORDERS / "bad.md")], cwd=root)

    assert code == 2
    assert "mystery" in err
    assert "role — exactly one" in err
    assert "TC-1.2: no **Tags:**" in err


def test_all_uses_ratchet(tags_project):
    root = tags_project("ok.md", "old.md", extra='\n[guards]\nratchet_since = "2026-10-27"\n')
    code, out, err = run_script(SCRIPT, ["--all"], cwd=root)
    files = json.loads(out)["files"]

    assert code == 0, err
    assert len(files) == 1
    assert files[0].endswith("ok.md")


def test_missing_dictionary_is_input_error(root):
    case = write(root / "x.md", "### TC-1.1 x\n")
    code, _, err = run_script(SCRIPT, [str(case)], cwd=root)

    assert code == 4
    assert "tag dictionary" in err


def test_missing_config_is_config_error(tmp_path):
    code, _, err = run_script(SCRIPT, ["--all"], cwd=tmp_path)

    assert code == 3
    assert "quality-runner.toml" in err


def test_no_args_is_usage_error(root):
    assert run_script(SCRIPT, [], cwd=root)[0] == 64
