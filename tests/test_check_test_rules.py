"""check-test-rules.py: each rule has a sample it passes and one it fails; in a worktree only added lines count."""
import re

import _tsrules
import pytest
from helpers import data_text, git, run_json, run_script, write

NAMES = [rule.name for rule in _tsrules.RULES]
TICKET = re.compile(r"\bPROJ-\d+\b")
CONFIG = '\n[tracker]\nprefix = "PROJ"\n'
EXPECTED = {"fixed-wait": [1, 2], "xpath": [1, 2], "css-chain": [1, 2, 3], "hardcoded-url": [1, 2],
            "secret": [1, 2, 3, 4], "loose-schema": [1, 2, 3], "focused": [1, 2], "skipped": [1, 2], "debug": [1, 2],
            "forced": [1], "not-awaited": [1, 2, 3], "expected-failure": [1, 2], "no-assertion": [1], "fixtures-import": [1], "page-assert": [2]}


def found(rule: str, sample: str) -> list[int]:
    path = "e2e/pages/orders.page.ts" if rule == "page-assert" else "e2e/tests/orders.spec.ts"
    return [first for _, first, _, _ in _tsrules.check(data_text(f"test-rules/{rule}/{sample}.ts"), path, {rule}, TICKET)]


def test_every_rule_has_samples():
    assert set(EXPECTED) == set(NAMES)


@pytest.mark.parametrize("rule", NAMES)
def test_the_passing_sample_passes(rule):
    assert found(rule, "pass") == []


@pytest.mark.parametrize("rule", NAMES)
def test_the_failing_sample_fails_on_each_line(rule):
    assert found(rule, "fail") == EXPECTED[rule]


@pytest.mark.parametrize("text", [
    "const a = `x ${page.url()} y`; const b = a / 2; // waitForTimeout(\n",
    "/* test.only( */ const re = /['\"]/; const c = 'it\\'s //not a comment';\n",
])
def test_comments_strings_and_regular_expressions_are_not_code(text):
    assert _tsrules.check(text, "a.spec.ts", set(NAMES), TICKET) == []


def test_code_after_a_template_expression_is_still_checked():
    text = "const a = `${ {b: 1}.b } and ${c}`; await page.waitForTimeout(1);\n"

    assert [rule for rule, *_ in _tsrules.check(text, "a.ts", set(NAMES), TICKET)] == ["fixed-wait"]


def test_a_message_never_repeats_the_secret():
    out = _tsrules.check("const password = 'hunter2hunter2';\n", "a.ts", {"secret"}, TICKET)

    assert out and "hunter2" not in str(out)


def test_named_files_are_checked_whole_and_optional_rules_are_off(project):
    root = project(CONFIG)
    write(root / "pages/a.page.ts", "await expect(x).toBeVisible();\nawait page.waitForTimeout(1);\n")

    code, result, _ = run_json("check-test-rules.py", ["pages/a.page.ts"], cwd=root)

    assert code == 2
    assert result["violations"] == ["pages/a.page.ts:2: fixed-wait: a fixed wait: wait for an element, a response or "
                                    "a state"]


def test_settings_turn_rules_on_and_off(project):
    root = project(CONFIG + '\n[automation]\nextra_rules = ["page-assert"]\nrules_off = ["fixed-wait"]\n')
    write(root / "pages/a.page.ts", "await expect(x).toBeVisible();\nawait page.waitForTimeout(1);\n")

    code, result, _ = run_json("check-test-rules.py", ["pages/a.page.ts"], cwd=root)

    assert code == 2
    assert [line.split(": ")[1] for line in result["violations"]] == ["page-assert"]


def test_an_unknown_rule_name_is_a_config_error(project):
    root = project(CONFIG + '\n[automation]\nrules_off = ["xpaths"]\n')

    code, _, err = run_script("check-test-rules.py", ["--list"], cwd=root)

    assert code == 3
    assert "no such rule: xpaths" in err


def test_exactly_one_target_is_required(project):
    assert run_script("check-test-rules.py", [], cwd=project(CONFIG))[0] == 64


def test_in_a_worktree_only_added_lines_are_reported(project):
    import _testtree

    root = project(CONFIG)
    repository = root / "web"
    write(repository / "e2e/old.spec.ts", "await page.waitForTimeout(1);\nconst a = 1;\n")
    git(repository, "init", "-q", "-b", "main")
    git(repository, "add", "-A")
    git(repository, "commit", "-q", "-m", "first")
    record, _ = _testtree.create(root, "PROJ-12", repository, "qa/PROJ-12-tests", "main", ["e2e"])
    tree = root.resolve() / ".worktrees/PROJ-12"
    assert record["worktree"] == str(tree)

    write(tree / "e2e/old.spec.ts", "await page.waitForTimeout(1);\nconst a = 1;\ndebugger;\n")
    write(tree / "e2e/new.spec.ts", "page.locator('//a');\n")
    code, result, err = run_json("check-test-rules.py", ["--feature", "PROJ-12"], cwd=root)

    assert code == 2, err
    assert [": ".join(line.split(": ")[:2]) for line in result["violations"]] == ["e2e/new.spec.ts:1: xpath",
                                                                         "e2e/old.spec.ts:3: debug"]


@pytest.mark.parametrize("value", ["password", "Passw0rd!", "my-secret-password", "correct horse battery staple",
                                   "#Passw0rd", "/x7Kq-token9"])
def test_a_value_that_only_resembles_a_label_is_still_a_secret(value):
    assert _tsrules.check(f"const password = '{value}';\n", "a.ts", {"secret"}, TICKET)
