"""The test worktree: created from an approved plan, written only under the planned paths, checked before a commit."""
import json

import pytest
from factories import events
from helpers import data_text, git, replaced, run_json, run_script, write

FEATURE = ("--feature", "PROJ-12")
CONFIG = '\n[tracker]\nprefix = "PROJ"\n\n[[repos.list]]\nname = "web"\npath = "./web"\nrole = "frontend"\n'
WRITES = "## Bugs\n\n| Finding | Title | Ticket |\n|---|---|---|\n| BUG-1 | Wrong total | PROJ-51 |\n"
APPROVED = ("- Approval: pending", "- Approval: approved 2026-01-02")
SPEC = "e2e/tests/orders.spec.ts"


@pytest.fixture
def approved(project):
    """A project whose product repository `web` has one commit on main, and an approved map; `edits` change it."""
    def build(*edits: tuple[str, str]):
        root = project(CONFIG)
        write(root / "qa-work/test-cases/orders/regression-v1.0.md", data_text("select-cases/cases.md"))
        write(root / "qa-work/writes/PROJ-12.md", WRITES)
        write(root / "qa-work/automation/PROJ-12.md",
              replaced(data_text("automation-map/ok.md"), *(edits or [APPROVED])))
        write(root / "qa-work/locators/PROJ-12/orders.md", data_text("locators/orders.md"))
        write(root / "qa-work/cards/PROJ-12/card-1.md", "CARD-1 · observed\n")
        write(root / "web/src/app.ts", "export const total = 1\n")
        git(root / "web", "init", "-q", "-b", "main")
        git(root / "web", "add", "-A")
        git(root / "web", "commit", "-q", "-m", "first")
        return root
    return build


@pytest.fixture
def worktree(approved):
    """(project root, the worktree of PROJ-12)."""
    root = approved()
    code, result, err = run_json("automation-worktree.py", list(FEATURE), cwd=root)
    assert code == 0, err
    assert result["created"] is True
    assert result["writable"] == ["e2e"]
    return root, root.resolve() / ".worktrees/PROJ-12"


def owned(root) -> tuple[int, list[str]]:
    code, result, err = run_json("check-owned-paths.py", list(FEATURE), cwd=root)
    assert result, err
    return code, result["violations"]


def guard(root, path, actor: str = "main") -> tuple[int, str]:
    event = events.tool_before(root, "Write", "write", {"file_path": str(path)}, actor=actor, session_id="s")
    code, _, err = run_script("security-guard.py", ["hook"], stdin=event, cwd=root)
    return code, err


def test_the_product_working_copy_is_not_switched(worktree):
    root, tree = worktree

    assert git(tree, "branch", "--show-current").strip() == "qa/PROJ-12-tests"
    assert git(root / "web", "branch", "--show-current").strip() == "main"
    assert git(root / "web", "status", "--porcelain") == ""


def test_a_second_run_keeps_the_worktree_and_what_is_in_it(worktree):
    root, tree = worktree
    write(tree / SPEC, "test\n")

    code, result, err = run_json("automation-worktree.py", list(FEATURE), cwd=root)

    assert code == 0, err
    assert result["created"] is False
    assert (tree / SPEC).read_text() == "test\n"


def test_no_worktree_before_approval(approved):
    root = approved(("- Folder: e2e", "- Folder: e2e"))

    code, result, _ = run_json("automation-worktree.py", list(FEATURE), cwd=root)

    assert code == 2
    assert result["violations"] == ["not approved: `- Approval: pending`"]
    assert not (root / ".worktrees").exists()


def test_the_worktree_folder_stays_out_of_git_status_of_the_project(approved):
    root = approved()
    git(root, "init", "-q")

    assert run_json("automation-worktree.py", list(FEATURE), cwd=root)[0] == 0
    assert ".worktrees" not in git(root, "status", "--porcelain")


@pytest.mark.parametrize("actor", ["main", "test-writer"])
def test_product_code_in_the_worktree_is_refused(worktree, actor):
    root, tree = worktree

    code, err = guard(root, tree / "src/app.ts", actor)

    assert code == 2
    assert "outside the test paths (e2e)" in err
    assert guard(root, tree / SPEC, actor) == (0, "")


def test_the_test_writer_writes_nowhere_else(worktree):
    root, tree = worktree

    for path in (root / "web/src/app.ts", root / "qa-work/automation/PROJ-12.md", tree / "e2e/../src/app.ts"):
        assert guard(root, path, "test-writer")[0] == 2, path


def test_nobody_writes_the_worktree_records(worktree):
    root, _ = worktree
    records = list((root_of_state() / "automation").glob("*.json"))
    assert records
    record = next(path for path in records if json.loads(path.read_text())["worktree"].startswith(str(root.resolve())))

    code, err = guard(root, record)

    assert code == 2
    assert "written by automation-worktree.py only" in err


def root_of_state():
    import _paths

    return _paths.home()


def test_tests_in_the_test_folder_pass_the_check(worktree):
    root, tree = worktree
    write(tree / SPEC, "test\n")
    write(tree / "e2e/pages/orders.page.ts", "page\n")

    assert owned(root) == (0, [])


@pytest.mark.parametrize("state", ["untracked", "staged", "committed"])
def test_a_change_made_another_way_is_caught(worktree, state):
    root, tree = worktree
    write(tree / "src/extra.ts", "x\n")
    if state != "untracked":
        git(tree, "add", "-A")
    if state == "committed":
        git(tree, "commit", "-q", "-m", "sneak")

    code, problems = owned(root)

    assert code == 2
    assert problems == ["src/extra.ts: outside the writable paths (e2e)"]


def test_a_removed_product_file_is_caught(worktree):
    root, tree = worktree
    (tree / "src/app.ts").unlink()

    assert owned(root)[1] == ["src/app.ts: outside the writable paths (e2e)"]


def test_commits_that_reach_main_later_are_not_counted(worktree):
    root, tree = worktree
    write(root / "web/src/later.ts", "x\n")
    git(root / "web", "add", "-A")
    git(root / "web", "commit", "-q", "-m", "later")
    git(tree, "merge", "-q", "main")

    assert owned(root) == (0, [])


def test_unplanned_test_files_and_dependency_files_are_named(worktree):
    root, tree = worktree
    write(tree / "e2e/tests/other.spec.ts", "test\n")
    write(tree / "e2e/package.json", "{}\n")

    assert owned(root)[1] == ["e2e/package.json: a dependency file changed, but the plan lists no new package",
                              "e2e/tests/other.spec.ts: a test file the plan does not name"]


def test_tests_at_the_repository_root_open_only_the_planned_top_folders(approved):
    root = approved(APPROVED, ("- Folder: e2e", "- Folder: ."))

    code, result, err = run_json("automation-worktree.py", list(FEATURE), cwd=root)

    assert code == 0, err
    assert result["writable"] == ["e2e"]


def test_written_tests_are_looked_for_in_the_worktree(worktree):
    root, tree = worktree
    write(tree / SPEC, "".join(f"test('x', 'PROJ-12/TC-1.{number}')\n" for number in (1, 2, 3, 4)))

    code, result, err = run_json("check-automation-map.py", [*FEATURE, "--approved", "--written"], cwd=root)

    assert code == 0, (result, err)


def test_a_test_written_without_explored_locators_is_caught(worktree):
    root, tree = worktree
    (root / "qa-work/locators/PROJ-12/orders.md").unlink()
    write(tree / SPEC, "test\n")

    assert owned(root)[1] == [f"{SPEC}: the locators of screen orders do not pass check-locators.py"]


def test_no_worktree_is_an_input_error(approved):
    code, _, err = run_script("check-owned-paths.py", list(FEATURE), cwd=approved())

    assert code == 4
    assert "run automation-worktree.py first" in err


def test_the_tests_start_from_the_base_branch_the_plan_names(approved):
    root = approved()
    web = root / "web"
    git(web, "switch", "-q", "-c", "feat/orders")
    write(web / "orders.ts", "export {}\n")
    git(web, "add", "-A")
    git(web, "commit", "-q", "-m", "the feature, not on main yet")
    git(web, "switch", "-q", "main")
    plan = root / "qa-work/automation/PROJ-12.md"
    write(plan, replaced(plan.read_text(encoding="utf-8"), ("- Branch:", "- Base: feat/orders\n- Branch:")))

    code, result, err = run_json("automation-worktree.py", FEATURE, cwd=root)

    assert code == 0, err
    assert (root / ".worktrees/PROJ-12/orders.ts").is_file()


def test_a_base_branch_that_does_not_exist_is_not_replaced_by_another(approved):
    root = approved()
    plan = root / "qa-work/automation/PROJ-12.md"
    write(plan, replaced(plan.read_text(encoding="utf-8"), ("- Branch:", "- Base: feat/gone\n- Branch:")))

    code, _, err = run_script("automation-worktree.py", FEATURE, cwd=root)

    assert code == 4
    assert "`feat/gone` is not a branch" in err
