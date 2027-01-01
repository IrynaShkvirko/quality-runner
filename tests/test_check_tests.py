"""check-tests.py with a fake runner: pass, fail, flaky, and a test that stays green after the red check."""
import json

import _redcheck
import pytest
from helpers import data_text, git, replaced, run_json, run_script, write

SPEC = "e2e/tests/orders.spec.ts"
FEATURE = ["--feature", "PROJ-12"]
CONFIG = ('\n[tracker]\nprefix = "PROJ"\n\n[[repos.list]]\nname = "web"\npath = "./web"\nrole = "frontend"\n'
          '\n[envs]\ndefault = "dev"\n[[envs.list]]\nname = "dev"\nwrite_allowed = "yes"\n')
WRITES = "## Bugs\n\n| Finding | Title | Ticket |\n|---|---|---|\n| BUG-1 | Wrong total | PROJ-51 |\n"
ONE = "test('case {n}', {{ annotation: 'PROJ-12/TC-1.{n}' }}, async () => {{\n  expect(1).toBe(1);{extra}\n}});\n"
GOOD = "".join(ONE.format(n=number, extra="") for number in (1, 2, 3, 4))
# Stands in for Playwright. plan.json beside it: {"statuses": {line: [...]}, "never_runs": ["qr marker"]}.
RUNNER = '''#!/usr/bin/env python3
import json, pathlib, re, sys
here = pathlib.Path(__file__).parent
plan = json.loads((here / "plan.json").read_text())
target, _, line = sys.argv[2].partition(":")
repeat = int(next(a.split("=")[1] for a in sys.argv if a.startswith("--repeat-each=")))
text = pathlib.Path(target).read_text().split("\\n")
specs = []
for number, content in enumerate(text, 1):
    if not content.startswith("test(") or (line and int(line) != number):
        continue
    body = "\\n".join(text[number - 1:number + 2])
    if ".qr-red." in target:
        statuses = ["expected" if "NEVER" in body else "unexpected"]
    else:
        statuses = plan.get(str(number), ["expected"] * repeat)
    error = "locator.click: Timeout" if "BROKEN" in body else "Error: expect(received).toBe(expected)"
    if "LIMITED" in body:
        error, statuses = "Error: expect(received).toBe(expected) Received: 429", ["unexpected"] * repeat
    moved = re.search(r"AT ([a-z.]+):([0-9]+)", body)
    where = {"location": {"file": str(here.parent.parent / "tests" / moved[1]), "line": int(moved[2])}} if moved else {}
    specs.append({"title": "t", "file": target.split("/", 1)[1], "line": number,
                  "tests": [{"status": status, "results": [{"errorLocation": {"line": 3}, "error": {"message": error}, "errors": [
                      {"message": error + "\\n> 3 | expect(1).toBe(1);", **where}]}]} for status in statuses]})
with open(here / "calls", "a") as log:
    log.write(" ".join(sys.argv[1:]) + "\\n")
print(json.dumps({"suites": [{"title": target.split("/", 1)[1], "file": target.split("/", 1)[1], "specs": specs}]}))
sys.exit(1 if "LIMITED" in "\\n".join(text) else 0)
'''


@pytest.fixture
def written(project):
    """(project root, worktree): an approved plan and `spec` committed in the worktree, with the fake runner."""
    def build(spec: str = GOOD, statuses: dict | None = None):
        root = project(CONFIG)
        write(root / "qa-work/test-cases/orders/regression-v1.0.md", data_text("select-cases/cases.md"))
        write(root / "qa-work/writes/PROJ-12.md", WRITES)
        write(root / "qa-work/automation/PROJ-12.md",
              replaced(data_text("automation-map/ok.md"), ("- Approval: pending", "- Approval: approved 2026-01-02")))
        write(root / "qa-work/locators/PROJ-12/orders.md", data_text("locators/orders.md"))
        write(root / "qa-work/cards/PROJ-12/card-1.md", "CARD-1 · observed\n")
        write(root / "web/.gitignore", "node_modules/\n")
        git(root / "web", "init", "-q", "-b", "main")
        git(root / "web", "config", "user.email", "qa@example.com")
        git(root / "web", "config", "user.name", "QA")
        git(root / "web", "add", "-A")
        git(root / "web", "commit", "-q", "-m", "first")
        assert run_script("automation-worktree.py", FEATURE, cwd=root)[0] == 0
        tree = root.resolve() / ".worktrees/PROJ-12"
        runner = write(tree / "e2e/node_modules/.bin/playwright", RUNNER)
        runner.chmod(0o755)
        write(runner.parent / "plan.json", json.dumps(statuses or {}))
        write(tree / SPEC, spec)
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
    assert [row["result"] for row in result["tests"]] == ["passed"] * 4
    assert result["assertions_red_checked"] == 4
    assert git(tree, "status", "--porcelain") == ""                        # the copy of the red check is gone
    calls = (tree / "e2e/node_modules/.bin/calls").read_text()
    assert "--retries=0 --repeat-each=3" in calls


@pytest.mark.parametrize(("statuses", "result_name"), [
    (["unexpected"] * 3, "failed"),
    (["expected", "unexpected", "expected"], "flaky"),
    (["skipped"] * 3, "skipped"),
    ([], "did not run"),
])
def test_a_test_that_does_not_pass_every_time_is_named(written, statuses, result_name):
    root, _ = written(statuses={"4": statuses})

    code, result = check(root)

    assert code == 2
    assert [row["result"] for row in result["tests"]] == ["passed", result_name, "passed", "passed"]
    assert f"{SPEC}:4: {result_name}" in result["violations"][0]


def test_an_assertion_that_never_runs_is_caught(written):
    root, tree = written(GOOD.replace("toBe(1);\n}", "toBe(1);\n  // NEVER\n}", 1))

    code, result = check(root)

    assert code == 2
    assert result["violations"] == [f"{SPEC}:2: the test passes with this assertion made impossible: it never runs"]
    assert git(tree, "status", "--porcelain") == ""


def test_an_expected_failure_is_listed_and_not_red_checked(written):
    root, _ = written(GOOD.replace("expect(1).toBe(1);", "test.fail(true, 'PROJ-51');\n  expect(1).toBe(1);", 1))

    code, result = check(root)

    assert code == 0, result
    assert result["expected_failures_not_red_checked"] == [f"{SPEC}:1"]
    assert result["tests"][0]["failed_on"].startswith("line 3 | ")    # what the reviewer compares with the bug
    assert "expect(received)" in result["tests"][0]["failed_on"]   # what the reviewer compares with the bug
    assert result["assertions_red_checked"] == 3


def test_an_expected_failure_that_fails_before_its_assertion_is_not_a_pass(written):
    root, _ = written(GOOD.replace("expect(1).toBe(1);", "test.fail(true, 'PROJ-51');\n  // BROKEN\n  expect(1).toBe(1);", 1))

    code, result = check(root)

    assert code == 2
    assert result["violations"] == [f"{SPEC}:1: failed before its assertion (3 of 3 runs passed)"]


def expecting(note: str) -> str:
    """GOOD with the first test marked ``test.fail`` and its error placed by ``note``."""
    return GOOD.replace("expect(1).toBe(1);", f"test.fail(true, 'PROJ-51');\n  // {note}\n  expect(1).toBe(1);", 1)


@pytest.mark.parametrize("place", ["fixtures.ts:3", "orders.spec.ts:40"])
def test_an_expected_failure_thrown_outside_the_test_is_not_a_pass(written, place):
    root, _ = written(expecting(f"AT {place}"))

    code, result = check(root)

    assert code == 2
    assert result["violations"] == [f"{SPEC}:1: failed outside its own body (3 of 3 runs passed)"]
    assert result["tests"][0]["failed_on"].startswith(f"line {place.split(':')[1]} | ")


def test_an_expected_failure_thrown_in_the_test_passes(written):
    root, _ = written(expecting("AT orders.spec.ts:4"))

    code, result = check(root)

    assert code == 0, result


@pytest.mark.parametrize(("pause", "repeats"), [("0", ["--repeat-each=3"]), ("0.01", ["--repeat-each=1"] * 3)],
                         ids=["together", "one-by-one"])
def test_a_pause_makes_each_repeat_a_run_of_its_own(written, pause, repeats):
    root, tree = written()
    write(root / "quality-runner.toml",
          (root / "quality-runner.toml").read_text(encoding="utf-8") + f"\n[automation]\npause_seconds = {pause}\n")

    code, result = check(root)

    assert code == 0, result
    calls = (tree / "e2e/node_modules/.bin/calls").read_text(encoding="utf-8").splitlines()
    assert [word for call in calls if ".qr-red." not in call for word in call.split() if "repeat" in word] == repeats


def test_a_rate_limit_is_named_as_the_likely_cause(written):
    root, _ = written(GOOD.replace("toBe(1);\n}", "toBe(1);\n  // LIMITED\n}", 1))

    code, result = check(root)

    assert code == 2
    assert "rate limit (429)" in result["violations"][-1]


def test_a_static_violation_stops_before_anything_runs(written):
    root, tree = written(GOOD + "debugger;\n")

    code, result = check(root)

    assert code == 2
    assert "debug" in result["violations"][0]
    assert not (tree / "e2e/node_modules/.bin/calls").exists()


def test_uncommitted_changes_are_refused(written):
    root, tree = written()
    write(tree / SPEC, GOOD + "// more\n")

    code, _, err = run_script("check-tests.py", FEATURE, cwd=root)

    assert code == 4
    assert "not committed" in err


def tool(tree, name: str, body: str) -> None:
    write(tree / f"e2e/node_modules/.bin/{name}", f"#!/bin/sh\n{body}\n").chmod(0o755)


def commit_config(tree, name: str) -> None:
    write(tree / f"e2e/{name}", "{}\n")
    git(tree, "add", "-A")
    git(tree, "commit", "-q", "-m", name)


def test_the_targets_own_type_check_counts_changed_files(written):
    root, tree = written()
    commit_config(tree, "tsconfig.json")
    tool(tree, "tsc", 'echo "tests/orders.spec.ts(2,3): error TS2345: no"; exit 2')

    assert check(root)[1]["violations"] == [f"types: {SPEC} does not type-check"]
    tool(tree, "tsc", 'echo "../src/old.ts(1,1): error TS1: no"; exit 2')
    code, result = check(root)
    assert code == 0, result
    assert "1 in files this branch did not change" in result["notes"]["types"]


def test_lint_runs_only_with_a_configuration(written):
    root, tree = written()
    tool(tree, "eslint", 'echo "1:1 error no-undef"; exit 1')

    assert check(root)[1]["notes"]["lint"].startswith("skipped")
    commit_config(tree, ".eslintrc.json")
    assert check(root)[1]["violations"] == ["lint: 1:1 error no-undef"]


def test_broken_copies_keep_the_line_numbers():
    text = ("test('a', async ({ page }) => {\n  await expect(page.locator('a'))\n    .not.toHaveText(\n      'x',\n"
            "    );\n  await expect.poll(() => 1).toBe(1);\n});\n")

    [found] = _redcheck.tests(text, "a.spec.ts")

    assert [line for line, _ in found.assertions] == [2, 6]
    assert all(broken.count("\n") == text.count("\n") for _, broken in found.assertions)
    assert "expect(page.locator('a')).toBe('qr-red-check')" in found.assertions[0][1]


def test_a_planned_case_with_no_test_fails_while_the_written_ones_still_run(written):
    root, _ = written(GOOD.replace(ONE.format(n=4, extra=""), ""))

    code, result = check(root)

    assert code == 2
    assert result["violations"] == [f"PROJ-12/TC-1.4: no test in {SPEC} carries this id"]
    assert [row["result"] for row in result["tests"]] == ["passed"] * 3
    assert result["assertions_red_checked"] == 3


def test_what_fails_in_the_written_tests_is_named_beside_the_missing_case(written):
    root, _ = written(GOOD.replace(ONE.format(n=4, extra=""), ""), statuses={"1": ["unexpected"] * 3})

    code, result = check(root)

    assert code == 2 and len(result["violations"]) == 2
    assert "carries this id" in result["violations"][0]
    assert "failed (0 of 3 runs passed)" in result["violations"][1]
