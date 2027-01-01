"""check-writes.py: the Phase 6 duplicate searches and tracker writes."""
import json

import pytest
from helpers import replaced, run_script

SCRIPT = "check-writes.py"
BUG_3_ROW = "| BUG-3 | Long name breaks the list | human: PROJ-131 |"
BUG_1_WRITE = "| 2026-12-11T19:00Z | bug | PROJ | BUG-1 | PROJ-130 |\n"


def check(root, feature="PROJ-12"):
    return run_script(SCRIPT, ["--feature", feature], cwd=root)


def test_good_file_passes_and_counts(writes_project, writes_sample):
    code, out, err = check(writes_project(writes_sample))
    result = json.loads(out)

    assert code == 0, err
    assert (result["findings"], result["searched"], result["not_searched"], result["new_bugs"], result["filed"],
            result["filed_by_human"], result["summary_comment"]) == (3, 2, 1, 2, 1, 1, 1)


@pytest.mark.parametrize(("old", "new", "message"), [
    (" AND created >= -180d ORDER BY", " ORDER BY", "BUG-1 query has no window `created >= -180d`"),
    ('project = PROJ AND issuetype = Bug AND text ~ "viewer', 'issuetype = Bug AND text ~ "viewer',
     "BUG-2 query does not name the project PROJ"),
    ("| 4 | PROJ-88, PROJ-91 |", "| many | PROJ-88, PROJ-91, PROJ-92, PROJ-93 |",
     "opened 4 candidates > tracker.dedup_open = 3"),
    ("| 4 | PROJ-88, PROJ-91 |", "| many | PROJ-88, PROJ-91, PROJ-92, PROJ-93 |", "Results `many` is not a number"),
    (BUG_3_ROW + "\n", "", "BUG-3 is a new-bug with no row"),
    ("| 2026-12-11T19:00Z | link |", "| 2026-12-11T19:30Z | bug | PROJ | BUG-1 | PROJ-140 |\n| 2026-12-11T19:00Z | link |",
     "BUG-1 was created twice (PROJ-130, PROJ-140)"),
    (BUG_1_WRITE, "", "BUG-1 → PROJ-130 has no `bug` write"),
    ("| BUG-1 | PROJ-130 |", "| BUG-1 | failed: 400 Bad Request |",
     "only failed writes, but Bugs says it was created as PROJ-130"),
    (BUG_3_ROW, BUG_3_ROW + "\n| BUG-2 | Viewer rename | human: PROJ-132 |",
     "BUG-2 is filed, but its duplicate-search decision is `duplicate of PROJ-77`"),
    ("| PROJ-77 | duplicate of PROJ-77 |", "| PROJ-77 | maybe |", "decision `maybe`"),
], ids=["no-window", "no-project", "too-many-opened", "results-not-a-number", "new-bug-unaccounted", "created-twice",
        "missing-bug-write", "failed-write-claims-a-ticket", "filed-duplicate", "unknown-decision"])
def test_violations(writes_project, writes_sample, old, new, message):
    code, _, err = check(writes_project(replaced(writes_sample, (old, new))))

    assert code == 2
    assert message in err


def test_a_new_bug_may_be_left_unfiled_with_a_reason(writes_project, writes_sample):
    ok = replaced(writes_sample, ("human: PROJ-131", "not-filed: the PM asked to wait for the redesign"))

    assert check(writes_project(ok))[0] == 0


def test_summary_comment_once(writes_project, writes_sample):
    code, _, err = check(writes_project(writes_sample + "| 2026-12-11T19:06Z | comment | PROJ-12 | summary | https://x/2 |\n"))

    assert code == 2
    assert "summary comment was posted 2 times" in err


def test_window_none(writes_project, writes_sample):
    root = writes_project(replaced(writes_sample, (" AND created >= -180d", "")), '\ndedup_window = "none"\n')

    assert check(root)[0] == 0


def test_missing_file_and_usage(writes_project, writes_sample):
    root = writes_project(writes_sample)

    assert check(root, "NOPE-1")[0] == 4
    assert run_script(SCRIPT, [], cwd=root)[0] == 64


DRAFTS = "## BUG-1 · Rename\ntext\n\n## Summary comment\ntext\n"


@pytest.mark.parametrize(("drafts", "code", "message"), [
    (DRAFTS, 0, ""),
    ("", 2, "BUG-1 bug was written with no draft"),
    (DRAFTS.replace("BUG-1 ·", "BUG-10 ·"), 2, "BUG-1 bug was written with no draft"),
    (DRAFTS.replace("## Summary comment", "## Notes"), 2, "summary comment was written with no draft"),
], ids=["all-drafted", "no-drafts-file", "another-bug-drafted", "comment-not-drafted"])
def test_a_drafted_run_writes_only_what_was_drafted(writes_project, writes_sample, drafts, code, message):
    root = writes_project(writes_sample)
    log = next(path for path in root.rglob("*.md") if "## Duplicate search" in path.read_text(encoding="utf-8"))
    if drafts:
        log.with_name(log.stem + ".drafts.md").write_text(drafts, encoding="utf-8")

    got, _, err = run_script(SCRIPT, ["--feature", "PROJ-12", "--drafted"], cwd=root)

    assert got == code, err
    assert message in err


@pytest.mark.parametrize(("drafts", "code", "message"), [
    ("## BUG-1 · a\n## BUG-3 · b\n## Summary comment\n", 0, ""),
    ("## BUG-1 · a\n## Summary comment\n", 2, "BUG-3 is a new-bug with no draft"),
], ids=["all-drafted", "one-missing"])
def test_at_the_closing_question_a_new_bug_needs_a_draft_not_a_ticket(writes_project, writes_sample, drafts, code,
                                                                      message):
    root = writes_project(replaced(writes_sample, (BUG_3_ROW + "\n", "")))
    log = next(path for path in root.rglob("*.md") if "## Duplicate search" in path.read_text(encoding="utf-8"))
    log.with_name(log.stem + ".drafts.md").write_text(drafts, encoding="utf-8")

    got, _, err = run_script(SCRIPT, ["--feature", "PROJ-12", "--drafted", "--gate"], cwd=root)

    assert got == code, err
    assert message in err
