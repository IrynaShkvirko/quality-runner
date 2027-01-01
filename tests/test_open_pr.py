"""open-pr.py: nothing is pushed without the approval code, and only the checked, reviewed commit is."""
from __future__ import annotations

import os

import pytest

import _testrun
import _testtree
from helpers import git, run_json, write
from test_check_test_review import record
from test_check_tests import FEATURE, SPEC, check, written  # noqa: F401  (`written` is a fixture)

BRANCH = "qa/PROJ-12-tests"


@pytest.fixture
def ready(written, tmp_path):  # noqa: F811  (the imported fixture)
    """(project root, worktree, remote, a function that runs open-pr.py): checked, reviewed, with a fake `gh`."""
    root, tree = written()
    remote = tmp_path / "remote.git"
    remote.mkdir()
    git(remote, "init", "-q", "--bare", "-b", "main")
    git(root / "web", "remote", "add", "origin", str(remote))
    git(root / "web", "push", "-q", "origin", "main")
    bin_dir = tmp_path / "bin"
    fake = write(bin_dir / "gh", '#!/bin/sh\necho "$@" >> "$(dirname "$0")/calls"\necho https://example.com/pr/1\n')
    fake.chmod(0o755)

    def review(verdicts=(("PASS", []),)):
        assert check(root)[0] == 0
        head = git(tree, "rev-parse", "HEAD").strip()
        write(root / "qa-work/automation/PROJ-12-review.md", record(head, list(verdicts)))

    def run(*args):
        code, result, _ = run_json("open-pr.py", [*FEATURE, *args], cwd=root,
                                   env={"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"})
        return code, result

    review()
    return root, tree, remote, run, review


def pushed(remote) -> str:
    return git(remote, "for-each-ref", "--format=%(objectname)", f"refs/heads/{BRANCH}").strip()


def commit(tree) -> None:
    write(tree / SPEC, (tree / SPEC).read_text(encoding="utf-8") + "\n// changed\n")
    git(tree, "commit", "-q", "-am", "change")


def test_the_first_run_pushes_nothing_and_describes_the_pull_request(ready):
    root, _, remote, run, _ = ready

    code, result = run()

    assert code == 0, result
    assert result["approval"] and result["base"] == "main" and result["branch"] == BRANCH
    assert pushed(remote) == ""
    body = (root / "qa-work/automation/PROJ-12-pr.md").read_text(encoding="utf-8")
    assert "PROJ-12/TC-1.1" in body and "PROJ-12/TC-1.5: failed, no filed bug" in body
    assert "expected failure, PROJ-51" in body and "review: PASS after 1 round(s)" in body


def test_an_approved_push_sends_that_commit_and_opens_a_draft(ready, tmp_path):
    _, tree, remote, run, _ = ready
    approval = run()[1]["approval"]

    code, result = run("--push", "--approved", approval)

    assert code == 0, result
    assert pushed(remote) == git(tree, "rev-parse", "HEAD").strip()
    assert result["pull_request"] == "https://example.com/pr/1"
    recorded = _testrun.load_pull_request(_testtree.find(ready[0], "PROJ-12"))
    assert recorded == {"commit": result["commit"], "address": "https://example.com/pr/1"}
    assert "pr create --draft --base main" in (tmp_path / "bin/calls").read_text(encoding="utf-8")


def test_a_commit_after_the_checks_stops_the_push(ready):
    _, tree, remote, run, _ = ready
    approval = run()[1]["approval"]
    commit(tree)

    code, result = run("--push", "--approved", approval)

    assert code == 2 and "check-tests.py has not passed this commit" in result["violations"][0]
    assert pushed(remote) == ""


def test_a_new_commit_needs_a_new_approval_even_when_checked_and_reviewed(ready):
    _, tree, remote, run, review = ready
    approval = run()[1]["approval"]
    commit(tree)
    review()

    code, result = run("--push", "--approved", approval)

    assert code == 2 and "changed after the approval" in result["violations"][0]
    assert pushed(remote) == ""


def test_an_edited_description_is_not_what_was_approved(ready):
    root, _, remote, run, _ = ready
    approval = run()[1]["approval"]
    write(root / "qa-work/automation/PROJ-12-pr.md", "other text\n")

    assert run("--push", "--approved", approval)[0] == 2
    assert pushed(remote) == ""


def test_an_unreviewed_commit_is_not_offered(ready):
    root, _, _, run, _ = ready
    (root / "qa-work/automation/PROJ-12-review.md").unlink()

    code, result = run()

    assert code == 2 and "launch the test-reviewer" in result["violations"][0]


def test_local_commits_of_the_base_are_not_swept_into_the_pull_request(ready):
    root, _, remote, run, _ = ready
    approval = run()[1]["approval"]
    other = remote.parent / "other"
    git(remote.parent, "clone", "-q", str(remote), str(other))
    git(other, "config", "user.email", "qa@example.com")
    git(other, "config", "user.name", "QA")
    git(other, "checkout", "-q", "--orphan", "fresh")
    git(other, "commit", "-q", "-m", "unrelated")
    git(other, "push", "-q", "--force", "origin", "fresh:main")

    code, result = run("--push", "--approved", approval)

    assert code == 2 and "push that branch first" in result["violations"][0]
    assert pushed(remote) == ""


def test_an_approval_without_push_is_a_usage_error(ready):
    assert ready[3]("--approved", "abc")[0] == 64


def test_a_product_change_that_is_not_on_the_base_is_named(ready):
    root, _, _, run, review = ready
    write(root / "web/app.js", "// not committed\n")
    review()

    code, result = run()

    assert code == 0, result
    assert result["local_changes"] == ["app.js"]
    body = (root / "qa-work/automation/PROJ-12-pr.md").read_text(encoding="utf-8")
    assert "## Not on the base branch" in body and "- `app.js`" in body


def test_a_change_pushed_to_the_base_after_the_check_is_no_longer_named(ready):
    root, _, _, run, review = ready
    write(root / "web/app.js", "// needed by the tests\n")
    review()
    git(root / "web", "add", "app.js")
    git(root / "web", "commit", "-q", "-m", "product change")
    git(root / "web", "push", "-q", "origin", "main")

    code, result = run()

    assert code == 0, result
    assert result["local_changes"] == []


def test_a_clean_product_has_no_local_changes(ready):
    assert ready[3]()[1]["local_changes"] == []


def test_a_change_in_another_repository_is_named_with_its_folder(ready):
    root, _, _, run, review = ready
    api = root / "api"
    write(api / "server.js", "// first\n")
    git(api, "init", "-q", "-b", "main")
    git(api, "add", "-A")
    git(api, "-c", "user.email=qa@example.com", "-c", "user.name=QA", "commit", "-q", "-m", "first")
    config = root / "quality-runner.toml"
    write(config, config.read_text(encoding="utf-8") + '\n[[repos.list]]\nname = "api"\npath = "./api"\n')
    write(api / "server.js", "// changed\n")
    review()

    code, result = run()

    assert code == 0, result
    assert result["local_changes"] == ["api/server.js"]


def test_an_open_should_finding_is_shown_and_described(ready):
    root, _, _, run, review = ready
    review([("PASS", ["- Should | a.spec.ts:2 | TC-1.2 | by position"])])

    code, result = run()

    assert code == 0, result
    assert result["open_findings"] == ["- Should | a.spec.ts:2 | TC-1.2 | by position"]
    body = (root / "qa-work/automation/PROJ-12-pr.md").read_text(encoding="utf-8")
    assert "- open: Should | a.spec.ts:2 | TC-1.2 | by position" in body
