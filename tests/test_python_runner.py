"""The Python path of run-test-file.py, commit-test-file.py and check-tests.py, with a real pytest and plain tests."""
import sys

import pytest
from helpers import data_text, git, replaced, run_json, run_script, write
from test_check_test_review import record
from test_check_tests import CONFIG, FEATURE, WRITES

SPEC = "e2e/tests/test_orders.py"
ONE = ('@pytest.mark.tc("PROJ-12/TC-1.{n}")\n{mark}def test_case_{n}():\n    value = {n}\n    {body}\n\n\n')
BUG = '@pytest.mark.xfail(strict=True, raises=AssertionError, reason="PROJ-51: wrong total")\n'


def module_of(bodies: dict[int, str] | None = None, marks: dict[int, str] | None = None) -> str:
    """Four planned tests; ``bodies`` and ``marks`` change one of them."""
    out = "import pytest\n\n\n"
    for number in (1, 2, 3, 4):
        out += ONE.format(n=number, mark=(marks or {}).get(number, ""),
                          body=(bodies or {}).get(number, f"assert value == {number}"))
    return out.rstrip() + "\n"


@pytest.fixture
def written(project):
    """(project root, worktree): an approved Python plan and `spec` committed in the worktree."""
    def build(spec: str | None = None, commit: bool = True):
        root = project(CONFIG)
        write(root / "qa-work/test-cases/orders/regression-v1.0.md", data_text("select-cases/cases.md"))
        write(root / "qa-work/writes/PROJ-12.md", WRITES)
        plan = replaced(data_text("automation-map/ok.md"), ("- Approval: pending", "- Approval: approved 2026-01-02"),
                        ("- Language: typescript", "- Language: python"))
        write(root / "qa-work/automation/PROJ-12.md", plan.replace("e2e/tests/orders.spec.ts", SPEC))
        write(root / "qa-work/locators/PROJ-12/orders.md", data_text("locators/orders.md"))
        write(root / "qa-work/cards/PROJ-12/card-1.md", "CARD-1 · observed\n")
        write(root / "web/.gitignore", ".venv/\n")
        write(root / "web/e2e/pytest.ini", "[pytest]\nmarkers =\n    tc(case): the test case\n")
        git(root / "web", "init", "-q", "-b", "main")
        git(root / "web", "config", "user.email", "qa@example.com")
        git(root / "web", "config", "user.name", "QA")
        git(root / "web", "add", "-A")
        git(root / "web", "commit", "-q", "-m", "first")
        assert run_script("automation-worktree.py", FEATURE, cwd=root)[0] == 0
        tree = root.resolve() / ".worktrees/PROJ-12"
        runner = write(tree / "e2e/.venv/bin/pytest", f'#!/bin/sh\nexec "{sys.executable}" -m pytest "$@"\n')
        runner.chmod(0o755)
        write(tree / SPEC, spec or module_of())
        if commit:
            git(tree, "add", "-A")
            git(tree, "commit", "-q", "-m", "tests")
        return root, tree
    return build


def check(root) -> tuple[int, dict]:
    code, result, err = run_json("check-tests.py", FEATURE, cwd=root)
    assert result, err
    return code, result


def test_tests_that_pass_every_time_and_can_fail_pass(written):
    root, tree = written()

    code, result = check(root)

    assert code == 0, result
    assert [(row["result"], row["runs"]) for row in result["tests"]] == [("passed", 3)] * 4
    assert result["assertions_red_checked"] == 4
    assert git(tree, "status", "--porcelain") == ""               # no copy, no cache folder


def test_a_failing_test_is_named(written):
    root, _ = written(module_of({2: "assert value == 0"}))

    code, result = check(root)

    assert code == 2
    assert [row["result"] for row in result["tests"]] == ["passed", "failed", "passed", "passed"]
    assert "failed (0 of 3 runs passed)" in result["violations"][0]


def test_an_assertion_that_never_runs_is_caught(written):
    root, _ = written(module_of({1: "if value == 0:\n        assert value"}))

    code, result = check(root)

    assert code == 2
    assert result["violations"] == [f"{SPEC}:8: the test passes with this assertion made impossible: it never runs"]


def test_an_expected_failure_reports_what_it_failed_on(written):
    root, _ = written(module_of({3: "assert value == 0"}, {3: BUG}))

    code, result = check(root)

    assert code == 0, result
    assert result["tests"][2]["result"] == "passed"
    assert result["tests"][2]["failed_on"].startswith("line 20 | AssertionError")
    assert result["expected_failures_not_red_checked"] and result["assertions_red_checked"] == 3


def test_an_expected_failure_that_now_passes_is_not_a_pass(written):
    root, _ = written(module_of(marks={3: BUG}))

    code, result = check(root)

    assert code == 2 and result["tests"][2]["result"] == "failed"


def test_an_expected_failure_that_fails_otherwise_is_not_a_pass(written):
    root, _ = written(module_of({3: "value.missing()\n    assert value"}, {3: BUG}))

    code, result = check(root)

    assert code == 2 and result["tests"][2]["result"] == "failed"


def test_a_static_violation_stops_before_anything_runs(written):
    root, _ = written(module_of({1: "breakpoint()\n    assert value"}))

    code, result = check(root)

    assert code == 2 and "debug" in result["violations"][0]
    assert "tests" not in result


def test_the_targets_own_lint_counts_when_it_is_configured(written):
    root, tree = written()
    write(tree / "e2e/.venv/bin/ruff", '#!/bin/sh\necho "test_orders.py:1:1: F401 unused"; exit 1\n').chmod(0o755)

    assert check(root)[1]["notes"]["lint"].startswith("skipped")
    write(tree / "e2e/ruff.toml", "line-length = 100\n")
    git(tree, "add", "-A")
    git(tree, "commit", "-q", "-m", "ruff")
    assert check(root)[1]["violations"] == ["lint: test_orders.py:1:1: F401 unused"]


def test_without_pytest_in_the_folder_the_check_says_so(written):
    root, tree = written()
    (tree / "e2e/.venv/bin/pytest").unlink()

    code, _, err = run_script("check-tests.py", FEATURE, cwd=root)

    assert code == 4 and "create .venv there" in err


def test_a_written_file_is_run_and_then_committed(written):
    root, tree = written(commit=False)
    arguments = [*FEATURE, "--file", SPEC]

    code, result, _ = run_json("run-test-file.py", arguments, cwd=root)
    assert code == 0, result
    code, result, _ = run_json("commit-test-file.py", arguments, cwd=root)

    assert code == 0, result
    assert result["committed"] == [SPEC]
    assert git(tree, "status", "--porcelain") == ""


def test_a_failed_run_is_counted(written):
    root, _ = written(module_of({2: "assert value == 0"}), commit=False)

    code, result, _ = run_json("run-test-file.py", [*FEATURE, "--file", SPEC], cwd=root)

    assert code == 2 and result["attempts"] == 1
    assert any("assert" in line for line in result["output"])


def test_the_pull_request_description_names_pytest(written, tmp_path):
    root, tree = written()
    remote = tmp_path / "remote.git"
    remote.mkdir()
    git(remote, "init", "-q", "--bare", "-b", "main")
    git(root / "web", "remote", "add", "origin", str(remote))
    git(root / "web", "push", "-q", "origin", "main")
    assert check(root)[0] == 0
    head = git(tree, "rev-parse", "HEAD").strip()
    write(root / "qa-work/automation/PROJ-12-review.md", record(head, [("PASS", [])]))

    code, result, _ = run_json("open-pr.py", FEATURE, cwd=root)

    assert code == 0, result
    assert "`pytest`" in (root / "qa-work/automation/PROJ-12-pr.md").read_text(encoding="utf-8")


BROKEN_SETUP = """

@pytest.fixture
def signed_in():
    assert False, "the sign-in failed"
"""


def test_a_failed_assert_in_the_setup_is_not_the_filed_bug(written):
    spec = module_of(marks={3: BUG}).replace("def test_case_3():", "def test_case_3(signed_in):") + BROKEN_SETUP
    root, _ = written(spec, commit=False)

    code, result, _ = run_json("run-test-file.py", [*FEATURE, "--file", SPEC], cwd=root)

    assert code == 2 and result["attempts"] == 1, result
    assert any("in the setup, not in the test: AssertionError: the sign-in failed" in line for line in result["output"])


def test_the_check_refuses_an_expected_failure_of_the_setup(written):
    spec = module_of(marks={3: BUG}).replace("def test_case_3():", "def test_case_3(signed_in):") + BROKEN_SETUP
    root, _ = written(spec)

    code, result = check(root)

    assert code == 2 and result["tests"][2]["result"] == "failed", result
    assert "in the setup, not in the test: AssertionError" in result["tests"][2]["failed_on"]


def test_a_run_says_where_an_expected_failure_failed(written):
    root, _ = written(module_of({3: "assert value == 0"}, {3: BUG}), commit=False)

    code, result, _ = run_json("run-test-file.py", [*FEATURE, "--file", SPEC], cwd=root)

    assert code == 0, result
    assert any(line.startswith("expected failure at line 20: AssertionError") for line in result["output"])
