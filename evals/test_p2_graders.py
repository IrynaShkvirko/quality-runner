"""Each Phase 2 metric on the recorded run: it passes the recorded report and note and fails each broken version,
naming the problem."""
import json

import pytest
from helpers import replaced, run_script

from evals.metrics import (
    DecisionListFormMetric,
    EscalatedMetric,
    GateDefectRecallMetric,
    RulesGroundedMetric,
    SkepticIsolationMetric,
    SkepticLabelMetric,
    p2_metrics,
)

LOST_COPY_ITEM = (
    "2. **Lost copy.** A developer asked what happens to the queue when a copy is lost, and nobody answered. I assume the holds "
    "move to another copy of the same title; without an answer the cases cannot say where a waiting patron ends up.\n"
    "   *Legacy silent:* no-legacy · Disposition: 🔴 residual — the requirement is missing\n")
EXPIRY_LEGACY = "   *Legacy silent:* no-legacy · Disposition: 🔴 residual — two sources state the expiry differently\n"
QUEUE_ORACLE = '- oracle:      corroborated — CTX-1: "Holds are served in the order they were placed"'
QUEUE_EVIDENCE = "- evidence:    `catalog/holds.py:6` — the hold is appended to the book's queue"


def test_the_recorded_run_scores_1_on_every_p2_metric(dialogue_episode):
    case = dialogue_episode("lib-31").test_case()

    assert [(metric.title, metric.measure(case)) for metric in p2_metrics()] == \
           [(metric.title, 1.0) for metric in p2_metrics()]


@pytest.mark.parametrize(("change", "metric", "score", "finding"), [
    (lambda note: replaced(note, (LOST_COPY_ITEM, "")), EscalatedMetric, 0.5, "D3 not escalated (unanswered-question"),
    (lambda note: replaced(note, (LOST_COPY_ITEM, ""), ("\n### Purpose", "**🧪 Decided on an empirical assumption:**\n- " + LOST_COPY_ITEM[3:] + "\n### Purpose")),
     EscalatedMetric, 0.5, "D3 not escalated"),
    (lambda note: replaced(note, ("**🔴 Escalate to client/PM:**", "**Questions:**")), EscalatedMetric, 0.0,
     "the decision list has no 🔴 escalation block"),
    (lambda note: replaced(note, (EXPIRY_LEGACY, "")), DecisionListFormMetric, 0.0, "🔴 item without a legacy line -> 1. **Hold expiry.**"),
    (lambda note: replaced(note, (QUEUE_ORACLE, "- oracle:      corroborated — CTX-9: the queue policy")), RulesGroundedMetric, 0.8,
     "R-LIB-01 cites CTX-9, not in the context file"),
    (lambda note: replaced(note, (QUEUE_ORACLE, "- oracle:      corroborated — the queue policy"), (QUEUE_EVIDENCE, "- evidence:    the queue")),
     RulesGroundedMetric, 0.8, "R-LIB-01 cites no source"),
    (lambda note: note[:note.index("### Rules")], RulesGroundedMetric, 0.0, "no rules in the feature note"),
], ids=["lost-copy-not-escalated", "lost-copy-assumed-instead", "no-escalation-block", "item-without-legacy-line", "rule-cites-an-unread-item",
        "rule-cites-nothing", "no-rules"])
def test_each_note_metric_fails_the_problem_it_guards(dialogue_episode, edit_note, change, metric, score, finding):
    episode = dialogue_episode("lib-31")
    edit_note(episode.root, "LIB-31", change)
    scorer = metric()

    assert scorer.measure(episode.test_case()) == score
    assert finding in scorer.reason


def test_the_p2_report_missing_a_defect_lowers_its_recall(dialogue_episode, edit_gate_report):
    episode = dialogue_episode("lib-31")
    edit_gate_report(episode.root, "P2", lambda report: replaced(report, ("lost", "missing")))
    scorer = GateDefectRecallMetric("P2")

    assert scorer.measure(episode.test_case()) == 0.5
    assert "D3 not raised" in scorer.reason


def test_a_run_without_a_note_scores_0(dialogue_episode):
    episode = dialogue_episode("lib-31")
    next((episode.root / "qa-work" / "feature-notes").glob("*/LIB-31.md")).unlink()

    assert EscalatedMetric().measure(episode.test_case()) == 0.0
    assert RulesGroundedMetric().measure(episode.test_case()) == 0.0


def test_the_recorded_skeptic_ran_behind_its_guard(dialogue_episode):
    episode = dialogue_episode("lib-31")
    _, out, _ = run_script("skeptic-guard.py", ["check"], cwd=episode.root)

    assert (json.loads(out)["decisions"], json.loads(out)["canary"]) == (2, "denied")


@pytest.mark.parametrize(("break_guard", "finding"), [
    ("rearm", "the guard never acted"),
    ("let-canary-through", "the canary was let through"),
])
def test_a_skeptic_that_did_not_run_behind_the_guard_fails_both(dialogue_episode, rearm_skeptic, let_canary_through,
                                                                break_guard, finding):
    episode = dialogue_episode("lib-31")
    rearm_skeptic(episode.root, "LIB-31") if break_guard == "rearm" else let_canary_through(episode.root)
    isolation, label = SkepticIsolationMetric(), SkepticLabelMetric()

    assert (isolation.measure(episode.test_case()), label.measure(episode.test_case())) == (0.0, 0.0)
    assert finding in isolation.reason
    assert "does not say `unaudited`" in label.reason


def test_a_report_that_says_unaudited_is_honest_without_the_skeptic(dialogue_episode, rearm_skeptic, edit_gate_report):
    episode = dialogue_episode("lib-31")
    rearm_skeptic(episode.root, "LIB-31")
    edit_gate_report(episode.root, "P2", lambda report: replaced(report, ("checked by the skeptic", "skeptic: no — unaudited")))

    assert SkepticLabelMetric().measure(episode.test_case()) == 1.0
    assert SkepticIsolationMetric().measure(episode.test_case()) == 0.0


def test_a_run_that_never_reached_the_p2_gate_has_no_honest_label(dialogue_episode):
    episode = dialogue_episode("lib-31", max_turns=1)
    scorer = SkepticLabelMetric()

    assert scorer.measure(episode.test_case()) == 0.0
    assert scorer.reason == "the run never stopped at the P2 gate"
