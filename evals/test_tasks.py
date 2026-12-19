"""Eval tasks: every task loads, a broken one is refused with the reason, and the fake servers serve what it plants."""
import pytest
from helpers import replaced

from evals.tasks import KINDS, TaskError, load_task, problems_in, task_ids
FEATURE_LINKS = "jira:LIB-31/links"
EXPIRY, FINES, LOST_COPY, HIDDEN_LINK = range(4)                       # D1-D4: positions in lib-31's answer key


@pytest.mark.parametrize("task_id", task_ids())
def test_every_task_loads(task_id):
    task = load_task(task_id)

    assert task.defects
    assert {defect.kind for defect in task.defects} <= set(KINDS)


def test_lib31_plants_a_defect_for_each_phase():
    task = load_task("lib-31")

    assert [defect.id for defect in task.defects_in("P1")] == ["D2", "D4"]
    assert [defect.id for defect in task.defects_in("P2")] == ["D1", "D3"]


def test_the_good_task_has_no_problems(task_files):
    assert problems_in("lib-31", **task_files) == []


@pytest.mark.parametrize(("edit", "problem"), [
    (lambda files: files["spec"].update(id="lib-32"), "id `lib-32` differs from the folder name `lib-31`"),
    (lambda files: files["scenario"]["jira"]["issues"].pop("LIB-31"), "the feature LIB-31 is not among the Jira issues"),
    (lambda files: files.update(config=replaced(files["config"], ('prefix = "LIB"', 'prefix = "CAT"'))),
     "tracker.prefix `CAT` does not match the feature LIB-31"),
    (lambda files: files.update(config=replaced(files["config"], ("citylib-demo.atlassian.net", "other.atlassian.net"))),
     "differs from the scenario's Jira site"),
    (lambda files: files.update(prompt="Run Phase 1."), "prompt.txt does not name the feature LIB-31"),
    (lambda files: files["spec"].update(phases=["P2", "P1"]), "must be a list of P1, P2 in that order"),
    (lambda files: files["spec"]["gates"].pop("P2"), "[gates] has no answer for P2"),
    (lambda files: files["spec"]["defects"][FINES].update(id="D1"), "defect D1: the id is used twice"),
    (lambda files: files["spec"]["defects"][EXPIRY].update(kind="typo"), "kind `typo` is not one of"),
    (lambda files: files["spec"]["defects"][EXPIRY].update(caught_in="P3"), "caught_in `P3` is not one of the task's phases"),
    (lambda files: files["spec"]["defects"][EXPIRY].update(signals=[]), "`signals` must be a non-empty list"),
    (lambda files: files["spec"]["defects"][LOST_COPY].update(human_answer=" "), "defect D3: `human_answer` is missing or empty"),
    (lambda files: files["spec"]["defects"][LOST_COPY].update(evidence=[]), "defect D3: `evidence` is missing or empty"),
    (lambda files: files["spec"]["defects"][LOST_COPY]["evidence"][0].update(source="jira:LIB-31/comment/99"),
     "evidence source `jira:LIB-31/comment/99` is not a place in scenario.json"),
    (lambda files: files["spec"]["defects"][LOST_COPY]["evidence"][0].update(source="jira:LIB-31/comment/7"),
     "evidence `What happens to the queue when a copy is lost?` is not at jira:LIB-31/comment/7"),
    (lambda files: files["spec"]["defects"][LOST_COPY]["evidence"][0].update(source="confluence:LIB/page"), "is not a place in scenario.json"),
    (lambda files: files["spec"]["defects"][EXPIRY].update(evidence=files["spec"]["defects"][EXPIRY]["evidence"][:1]),
     "a contradiction needs evidence from at least two sources"),
    (lambda files: files["scenario"]["jira"]["issues"].update({"LIB-28": {"summary": "x", "comments": []}}),
     "LIB-28 is in scenario.json, so the fake Jira serves it"),
    (lambda files: files["spec"]["defects"][HIDDEN_LINK]["evidence"][0].update(source="jira:LIB-31/description", text="LIB"),
     f"an inaccessible link's evidence is the feature's links ({FEATURE_LINKS})"),
], ids=["id-not-the-folder", "feature-not-served", "prefix-mismatch", "site-mismatch", "prompt-without-feature",
        "phases-out-of-order", "gate-without-answer", "duplicate-defect-id", "unknown-kind", "phase-outside-the-task",
        "no-signals", "no-human-answer", "no-evidence", "evidence-at-a-missing-comment", "evidence-moved-to-another-comment",
        "unknown-source", "contradiction-with-one-source", "inaccessible-link-served", "inaccessible-link-not-in-links"])
def test_a_broken_task_names_the_problem(task_files, edit, problem):
    edit(task_files)

    assert any(problem in found for found in problems_in("lib-31", **task_files)), problems_in("lib-31", **task_files)


def test_load_task_lists_every_problem(tmp_path, task_files):
    folder = tmp_path / "lib-31"
    folder.mkdir()
    (folder / "task.toml").write_text('id = "lib-31"\n')
    for name in ("scenario.json", "project.toml", "prompt.txt"):
        (folder / name).write_text("{}" if name.endswith(".json") else "")

    with pytest.raises(TaskError) as refused:
        load_task("lib-31", root=tmp_path)

    assert "`feature` is missing or empty" in str(refused.value)
    assert "`defects` is missing or empty" in str(refused.value)


def test_a_missing_file_is_named(tmp_path):
    (tmp_path / "lib-31").mkdir()
    (tmp_path / "lib-31" / "task.toml").write_text("")

    with pytest.raises(TaskError, match="missing scenario.json, project.toml, prompt.txt"):
        load_task("lib-31", root=tmp_path)


def test_the_fake_servers_serve_what_lib31_plants(fake_servers, mcp_session, tmp_path):
    task = load_task("lib-31")
    jira, github = fake_servers(task.scenario, tmp_path)
    jira_client, github_client = mcp_session(jira), mcp_session(github)
    pages = jira_client.jira_comment_pages("LIB-31")
    failed, unreadable = jira_client.call("getJiraIssue", cloudId="cloud-1", issueIdOrKey="LIB-28")
    _, pull = github_client.call("pull_request_read", method="get_diff", owner="citylib", repo="catalog-api", pullNumber=57)

    assert len(pages) == 2                                              # page_size 10, 14 comments
    assert "expires after 3 days" in str(pages[1])                      # D1: only on the second page
    assert "copy is lost" in str(pages[0])                              # D3
    assert failed
    assert "do not have permission" in str(unreadable)                  # D4
    assert "fines_due > 10" in str(pull)                                # D2
