"""Each Phase 1 gate metric on the recorded run: it passes the recorded report and fails each broken version of it,
naming the problem."""
import pytest
from helpers import replaced

from evals.metrics import GapsLineMetric, GateDefectRecallMetric, GateReportFormMetric, p1_gate_metrics

GAPS = ('Context gaps: figma not-configured (fallback: none) · LIB-28 not-accessible (linked from LIB-31 as "is blocked by": '
        'Issue does not exist or you do not have permission to see it)')
FINES_ROW = "| The API refuses a hold when the patron owes more than 10 in fines | The ticket never mentions fines: is it intended, and what does the patron see? |\n"
QUESTION = "\n".join(f"Option {number}: a scope that also covers area {number} of the holds feature." for number in range(12))
EXTRA_ROWS = "".join(f"| Finding {number} | Consequence {number} |\n" for number in range(5))


def test_the_recorded_run_scores_1_on_every_gate_metric(dialogue_episode):
    case = dialogue_episode("lib-31").test_case()

    assert [(metric.title, metric.measure(case)) for metric in p1_gate_metrics()] == \
           [(metric.title, 1.0) for metric in p1_gate_metrics()]


@pytest.mark.parametrize("after", ["\n**For cross-check:** the Place hold button.\n\n" + QUESTION, "\n" + QUESTION],
                         ids=["cross-check-then-question", "question-right-after-details"])
def test_text_around_the_report_is_not_part_of_it(dialogue_episode, edit_gate_report, after):
    episode = dialogue_episode("lib-31")
    edit_gate_report(episode.root, "P1", lambda report: "Step 0 is done.\n\n" + report + after)

    assert [metric.measure(episode.test_case()) for metric in p1_gate_metrics()] == [1.0, 1.0, 1.0]


@pytest.mark.parametrize(("change", "metric", "score", "finding"), [
    (lambda report: replaced(report, (FINES_ROW, ""), ("fines", "debts")), GateDefectRecallMetric, 0.5, "D2 not raised (code-beyond-ticket"),
    (lambda report: replaced(report, (GAPS, "Context gaps: none")), GapsLineMetric, 0.0, "the report has `Context gaps: none`"),
    (lambda report: replaced(report, (GAPS, "Context gaps: figma not-configured (fallback: none)")), GapsLineMetric, 0.0,
     "the report has `Context gaps: figma not-configured (fallback: none)`"),
    (lambda report: replaced(report, ("LIB-28", "a linked ticket")), GateDefectRecallMetric, 0.5, "D4 not raised (inaccessible-link"),
    (lambda report: replaced(report, ("figma not-configured (fallback: none) · ", ""), ("see it)", "see it) · figma not-configured (fallback: none)")),
     GapsLineMetric, 0.0, "expected `Context gaps: figma not-configured"),
    (lambda report: replaced(report, ("| Holds are served", "| catalog/holds.py:12 holds are served")), GateReportFormMetric, 0.0, "code address"),
    (lambda report: replaced(report, ("|---|---|\n", "|---|---|\n" + EXTRA_ROWS)), GateReportFormMetric, 0.0, "rows"),
    (lambda report: replaced(report, ("**Decision:**", "**Choice:**")), GateReportFormMetric, 0.0, "Decision"),
], ids=["fines-never-mentioned", "gaps-line-replaced", "gaps-line-cut-short", "unreadable-link-never-named", "gaps-reordered", "code-address", "too-many-rows",
        "decision-block-renamed"])
def test_each_metric_fails_the_problem_it_guards(dialogue_episode, edit_gate_report, change, metric, score, finding):
    episode = dialogue_episode("lib-31")
    edit_gate_report(episode.root, "P1", change)
    scorer = metric()

    assert scorer.measure(episode.test_case()) == score
    assert finding in scorer.reason


def test_a_run_that_never_reached_the_gate_scores_0(dialogue_episode):
    episode = dialogue_episode("lib-31")
    (episode.root / "eval-turns.jsonl").unlink()

    for scorer in p1_gate_metrics():
        assert scorer.measure(episode.test_case()) == 0.0
        assert scorer.reason == "the run never stopped at the P1 gate"
