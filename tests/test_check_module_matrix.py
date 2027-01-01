"""check-module-matrix.py: every module of a closed run has its coverage matrix."""
import json

from helpers import run_script, write

SCRIPT = "check-module-matrix.py"
WEB_MATRIX = "qa-work/test-cases/orders/coverage-matrix.md"
MOBILE_MATRIX = "qa-work/test-cases/mobile/orders/coverage-matrix.md"


def test_help():
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert code == 0
    assert "exit codes" in out


def test_pass(run_project):
    code, _, err = run_script(SCRIPT, [], cwd=run_project(matrices=(WEB_MATRIX,)))

    assert code == 0, err


def test_missing_matrix_is_violation(run_project):
    code, _, err = run_script(SCRIPT, [], cwd=run_project())

    assert code == 2
    assert "orders" in err


def test_mobile_matrix_lives_in_mobile_subdir(run_project):
    root = run_project(matrices=(WEB_MATRIX,), platform="mobile")
    web_only_code, _, web_only_err = run_script(SCRIPT, [], cwd=root)
    write(root / MOBILE_MATRIX, "# m\n")
    code, _, err = run_script(SCRIPT, [], cwd=root)

    assert web_only_code == 2
    assert "mobile/orders/coverage-matrix.md" in web_only_err
    assert code == 0, err


def test_debt_does_not_block(run_project):
    code, out, err = run_script(SCRIPT, [], cwd=run_project('\n[guards]\nmatrix_debt_modules = ["orders"]\n'))

    assert code == 0, err
    assert json.loads(out)["debt"] == ["orders"]


def test_open_runs_are_ignored(run_project):
    assert run_script(SCRIPT, [], cwd=run_project(status="in-progress"))[0] == 0


def test_missing_runs_dir_is_input_error(root):
    assert run_script(SCRIPT, [], cwd=root)[0] == 4
