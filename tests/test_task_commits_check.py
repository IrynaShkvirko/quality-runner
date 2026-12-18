"""task-commits-check.py: every file the task's commits touch is in the feature note, or excluded with a reason."""
import json
from pathlib import Path

import pytest
from helpers import DATA, make_project, run_json, run_script

NOTES = DATA / "task-commits-check"
SCRIPT = "task-commits-check.py"


def check(root, note, *extra):
    """`note`: a sample note name (tests/data/task-commits-check) or a Path."""
    return run_json(SCRIPT, ["--note", str(note if isinstance(note, Path) else NOTES / note), *extra], cwd=root)


def test_unmentioned_files_are_named(task_repos):
    code, result, err = check(task_repos.root, "note-covered.md", "--ticket", "PROJ-12", "--commit", f"web:{task_repos.sha}")
    missing = {violation.split(": ", 1)[1] for violation in result["violations"]}

    # only src/orders/OrderForm.tsx and api.ts are mentioned; legacy.ts and InvoiceTable.tsx are not -> violation
    assert code == 2, err
    assert missing == {"web/src/orders/legacy.ts", "web/src/invoices/InvoiceTable.tsx"}
    assert "PROJ-120" not in json.dumps(result["commits"])          # PROJ-12 does not match PROJ-120 commits
    assert result["counts"]["low_unmentioned"] == 1                 # the .test. file is a separate low-risk group
    assert any(path["repo"] == "api" for path in result["files"])   # the api commit was found by --ticket


def test_clean_when_everything_is_mentioned_or_excluded(task_repos):
    note = task_repos.root / "note.md"
    note.write_text("`src/orders/OrderForm.tsx` `src/orders/api.ts` `src/invoices/InvoiceTable.tsx`\n"
                    "`orders/service/**`\nExcluded: `src/orders/legacy.ts` — replaced next release\n")
    code, result, err = check(task_repos.root, note, "--ticket", "PROJ-12")

    assert code == 0, err
    assert result["counts"]["excluded"] == 1


def test_exclusion_without_reason_does_not_count(task_repos):
    note = task_repos.root / "note.md"
    note.write_text("`src/orders/OrderForm.tsx` `src/orders/api.ts` `src/invoices/InvoiceTable.tsx` "
                    "`orders/service/**`\nExcluded: `src/orders/legacy.ts`\n")
    code, out, _ = run_script(SCRIPT, ["--note", str(note), "--ticket", "PROJ-12"], cwd=task_repos.root)

    assert code == 2
    assert "legacy.ts" in out


def test_range_takes_the_commits_of_a_pull_request(task_repos):
    code, result, err = check(task_repos.root, "note-covered.md", "--range", f"web:{task_repos.base}..{task_repos.sha}")

    assert code == 2, err
    assert [item[1] for item in result["commits"]] == [task_repos.sha]      # base and the later commit left out
    assert "Unlisted" not in json.dumps(result["files"])


def test_a_range_of_unknown_commits_says_to_fetch(task_repos):
    code, _, err = check(task_repos.root, "note-covered.md", "--range", "web:nope..alsonope")

    assert code == 4
    assert "fetch the PR first" in err


def test_a_range_without_two_ends_is_a_usage_error(task_repos):
    assert check(task_repos.root, "note-covered.md", "--range", "web:abc")[0] == 64


def test_slice_moves_later_commits_aside(task_repos):
    _, result, _ = check(task_repos.root, "note-gap.md", "--commit", f"web:{task_repos.sha}", "--commit",
                         f"web:{task_repos.sha2}", "--slice", f"web:{task_repos.sha}")

    assert [item[1] for item in result["off_slice"]] == [task_repos.sha2]
    assert "Unlisted" not in json.dumps(result["violations"])


def test_scope_boundary_conflict(task_repos):
    code, result, _ = check(task_repos.root, "note-scope.md", "--commit", f"web:{task_repos.sha}")

    assert code == 2
    assert any(violation.startswith("scope boundary conflict") for violation in result["violations"]), result["violations"]


def test_shallow_history_is_said_in_the_output(run_folder):
    code, result, err = check(run_folder("shallow-run", "shallow"), "note-gap.md", "--ticket", "PROJ-12")

    # web's PROJ-12 commit lies beyond the cut; api still has one, so there is a verdict - with the limit said
    assert code in (0, 2), err
    assert [item[0] for item in result["commits"]] == ["api"]
    assert len(result["history_limits"]) == 1
    assert "web: shallow clone, history cut at" in result["history_limits"][0]
    assert "history: web: shallow clone" in err


def test_shallow_clone_declared_full_is_reported(run_folder):
    run_dir = run_folder("shallow-run", "full")
    _, _, err = check(run_dir, "note-gap.md", "--ticket", "PROJ-12")
    code, _, no_verdict = check(run_dir, "note-gap.md", "--ticket", "PROJ-999")

    assert "history = full in the config, but the clone is SHALLOW" in err
    assert code == 4                                     # no commits at all: the "no verdict" error names the limit too
    assert "history limits: web:" in no_verdict


def test_snapshot_repository_is_skipped_with_a_line(run_folder):
    code, result, err = check(run_folder("snap-run", "snapshot", web="snapshot"), "note-gap.md", "--ticket", "PROJ-12")

    assert code in (0, 2), err
    assert [item[0] for item in result["commits"]] == ["api"]
    assert "web: history = snapshot" in err


def test_unknown_history_value_is_a_config_error(run_folder):
    code, _, err = check(run_folder("bad-run", "partial", web="none"), "note-gap.md", "--ticket", "PROJ-12")

    assert code == 3
    assert "full, shallow, snapshot" in err


def test_no_commits_is_input_error_not_pass(task_repos):
    code, _, err = check(task_repos.root, "note-gap.md", "--ticket", "PROJ-999")

    assert code == 4
    assert "no task commits" in err


@pytest.mark.parametrize(("note", "commit"), [("none.md", "sha"), ("note-gap.md", "deadbeef00")],
                         ids=["missing-note", "unknown-commit"])
def test_missing_note_and_bad_git(task_repos, note, commit):
    sha = task_repos.sha if commit == "sha" else commit

    assert check(task_repos.root, note, "--commit", f"web:{sha}")[0] == 4


def test_no_config_is_a_config_error(bare_dir):
    assert check(bare_dir, "note-gap.md", "--ticket", "PROJ-1")[0] == 3


def test_no_repos_is_a_config_error(tmp_path):
    root = make_project(tmp_path / "plain")
    code, _, err = check(root, "note-gap.md", "--ticket", "PROJ-1")

    assert code == 3
    assert "repos.list" in err


def test_unknown_repository_is_a_config_error(task_repos):
    code, _, err = check(task_repos.root, "note-gap.md", "--commit", f"nosuch:{task_repos.sha}")

    assert code == 3
    assert "unknown repository" in err


@pytest.mark.parametrize("args", [[], ["--commit", "web"], ["--ticket", "XX-1"]],
                         ids=["no-ticket-or-commit", "commit-without-sha", "wrong-tracker-prefix"])
def test_usage_errors(task_repos, args):
    assert check(task_repos.root, "note-gap.md", *args)[0] == 64


@pytest.mark.parametrize("option", ["--commit", "--range", "--slice"])
def test_an_option_never_reaches_git(task_repos, option):
    victim = task_repos.root / "victim.txt"
    victim.write_text("precious")
    code, _, _ = check(task_repos.root, "note-gap.md", "--commit", f"web:{task_repos.sha}", option, f"web:--output={victim}")

    assert code == 64
    assert victim.read_text() == "precious"


def test_help():
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert code == 0
    assert "exit codes" in out
