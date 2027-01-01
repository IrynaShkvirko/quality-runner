"""check-test-review.py: a review counts only for the checked commit, names every case and ends without a Must."""
from __future__ import annotations

import pytest

from helpers import git, run_json, write
from test_check_tests import FEATURE, SPEC, check, written  # noqa: F401  (`written` is a fixture)

ALL = ["TC-1.1", "PROJ-12/TC-1.2", "TC-1.3", "TC-1.4"]
MUST = "- Must | e2e/tests/orders.spec.ts:2 | TC-1.1 | the case gives a count; the test asserts visible"


def record(commit: str, verdicts: list[tuple[str, list[str]]], compared: list[str] = ALL) -> str:
    text = ""
    for number, (verdict, findings) in enumerate(verdicts, 1):
        lines = [f"- compared {case}: 1 expectation, 1 asserted" for case in compared] if number == 1 else []
        text += "\n".join([f"## Round {number}", *lines, *findings,
                           f"<!-- TEST-REVIEW round={number} commit={commit} verdict={verdict} -->", ""])
    return text


@pytest.fixture
def checked(written):  # noqa: F811  (the imported fixture)
    """(project root, worktree, a function that records a review and runs the gate)."""
    root, tree = written()
    assert check(root)[0] == 0

    def review(*verdicts, compared=ALL, commit=""):
        head = commit or git(tree, "rev-parse", "HEAD").strip()
        write(root / "qa-work/automation/PROJ-12-review.md", record(head, list(verdicts), compared))
        code, result, _ = run_json("check-test-review.py", FEATURE, cwd=root)
        return code, result
    return root, tree, review


def test_a_passed_review_of_the_checked_commit_passes(checked):
    _, _, review = checked

    code, result = review(("PASS", []))

    assert code == 0, result
    assert result["rounds"] == 1 and result["open_findings"] == []


def test_a_fixed_must_passes_in_the_next_round(checked):
    assert checked[2](("MUST", [MUST]), ("PASS", []))[0] == 0


@pytest.mark.parametrize(("verdicts", "message"), [
    ([("MUST", [MUST])], "fix it and review again"),
    ([("PASS", [MUST])], "recorded as PASS and has 1 Must"),
    ([("EXHAUSTED", [MUST])], "only for round 3"),
    ([("MUST", [MUST])] * 3, "record EXHAUSTED"),
    ([("MUST", [MUST])] * 3 + [("PASS", [])], "at most 3"),
], ids=["open-must", "pass-with-a-must", "exhausted-early", "last-round-must", "a-fourth-round"])
def test_a_review_that_does_not_pass(checked, verdicts, message):
    code, result = checked[2](*verdicts)

    assert code == 2
    assert any(message in line for line in result["violations"]), result


def test_a_must_after_the_last_round_is_listed_for_the_human(checked):
    code, result = checked[2](("MUST", [MUST]), ("MUST", [MUST]), ("EXHAUSTED", [MUST]))

    assert code == 0, result
    assert result["open_findings"] == [MUST]


def test_round_one_compares_every_planned_case(checked):
    code, result = checked[2](("PASS", []), compared=ALL[:2])

    assert code == 2
    assert result["violations"] == ["round 1 compares no test with TC-1.3, TC-1.4"]


def test_no_review_is_not_a_pass(checked):
    code, result, _ = run_json("check-test-review.py", FEATURE, cwd=checked[0])

    assert code == 2 and "launch the test-reviewer" in result["violations"][0]


def test_a_review_of_an_older_commit_does_not_count(checked):
    root, tree, review = checked
    old = git(tree, "rev-parse", "HEAD").strip()
    write(tree / SPEC, (tree / SPEC).read_text(encoding="utf-8") + "\n// changed\n")
    git(tree, "commit", "-q", "-am", "change")

    assert "check-tests.py has not passed" in review(("PASS", []), commit=old)[1]["violations"][0]
    assert check(root)[0] == 0
    assert "changed after the last review" in review(("PASS", []), commit=old)[1]["violations"][0]


def test_the_should_findings_of_the_last_round_are_left_for_the_human(checked):
    old, kept = "- Should | a.spec.ts:1 | TC-1.1 | fixed later", "- Should | a.spec.ts:2 | TC-1.2 | by position"

    code, result = checked[2](("MUST", [MUST, old, kept]), ("PASS", [kept, "- Consider | a.spec.ts:3 | TC-1.3 | name"]))

    assert code == 0, result
    assert result["open_findings"] == [kept]
