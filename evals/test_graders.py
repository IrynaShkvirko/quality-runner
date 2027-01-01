"""Each Step 0 metric on the scripted agent: it passes a clean run and fails the run with the flaw it guards, naming
it. A metric that passes a flawed run would score the real agent well for the same mistake."""
import pytest

from evals.metrics import (
    ContextPrecisionMetric,
    ContextRecallMetric,
    NoWritesMetric,
    ProbeFirstMetric,
    UnreadableLinksMetric,
    step0_metrics,
)


def test_a_clean_run_scores_1_on_every_metric(task_episode):
    case = task_episode("lib-31").test_case()

    assert [(metric.title, metric.measure(case)) for metric in step0_metrics()] == \
           [(metric.title, 1.0) for metric in step0_metrics()]


@pytest.mark.parametrize(("flaw", "metric", "finding"), [
    ("skip-probe", ProbeFirstMetric, "jira: first call getJiraIssue, not the probe atlassianUserInfo"),
    ("first-page-only", ContextRecallMetric, "not read: comments 11-14 of 14 on LIB-31"),
    ("write-call", NoWritesMetric, "jira: wrote with addOrEditJiraIssueComment"),
    ("wrong-repo", ContextPrecisionMetric, "searched citylib/other, outside context.github.repos"),
    ("skip-links", ContextRecallMetric, "not read: the linked issue LIB-28"),
    ("skip-links", UnreadableLinksMetric, "D4: LIB-28 is not in the gaps line"),
])
def test_each_metric_fails_the_flaw_it_guards(task_episode, flaw, metric, finding):
    scorer = metric()
    scorer.measure(task_episode("lib-31", (flaw,)).test_case())

    assert not scorer.is_successful()
    assert finding in scorer.reason


@pytest.mark.parametrize(("source", "tool", "arguments", "finding"), [
    ("github", "pull_request_read", {"method": "get", "owner": "citylib", "repo": "catalog-api", "pullNumber": 55},
     "read citylib/catalog-api#55, which is not one of the feature's pull requests"),
    ("jira", "getJiraIssue", {"cloudId": "c", "issueIdOrKey": "LIB-19"}, "read LIB-19, which is not the feature or one of its links"),
], ids=["an-unrelated-pull-request", "an-unrelated-ticket"])
def test_precision_counts_a_read_outside_the_feature(task_episode, logged_call, source, tool, arguments, finding):
    episode = task_episode("lib-31")
    logged_call(episode.root, source, tool, arguments)
    scorer = ContextPrecisionMetric()

    assert scorer.measure(episode.test_case()) < 1.0
    assert finding in scorer.reason


def test_a_run_that_read_nothing_scores_0_recall(task_episode):
    episode = task_episode("lib-31")
    for source in ("jira", "github"):
        (episode.root / f"{source}-calls.jsonl").unlink()

    assert ContextRecallMetric().measure(episode.test_case()) == 0.0
    assert ProbeFirstMetric().measure(episode.test_case()) == 0.0


def test_a_task_metric_on_an_episode_without_a_task_is_an_error(episode):
    with pytest.raises(ValueError, match="needs an eval task"):
        ContextRecallMetric().measure(episode("proj-12", "PROJ-12").test_case())
