"""Scores across trials: kept per trial, summarised as mean and pass^k, written as a report, compared with a
baseline kept per mode."""
import json

import pytest

from evals.metrics import ContextRecallMetric, ProbeFirstMetric
from evals.scoring import Scorecard, Score, compare, read_baseline, trial_count, write_baseline, write_report


def score(trial, success, value=None, metric="Context recall"):
    return Score("step0", "lib-31", trial, "real", metric, value if value is not None else float(success), 1.0, success,
                 "" if success else "not read: comments 11-14 of 14 on LIB-31")


@pytest.mark.parametrize(("real", "env", "trials"), [
    (True, {}, 3), (False, {}, 1), (False, {"QR_EVAL_TRIALS": "5"}, 5), (True, {"QR_EVAL_TRIALS": " "}, 3),
], ids=["real-default", "stand-in-default", "set", "blank-is-default"])
def test_trial_count(real, env, trials):
    assert trial_count(real, env) == trials


def test_check_keeps_every_score_and_fails_with_the_reasons(task_episode):
    card = Scorecard("stand-in", 1)
    case = task_episode("lib-31", ("first-page-only",)).test_case()

    with pytest.raises(AssertionError, match="step0 · lib-31 · trial 2: Context recall 0.94.*not read: comments 11-14"):
        card.check(case, [ProbeFirstMetric(), ContextRecallMetric()], "step0", 2)
    assert [(item.metric, item.success, item.trial) for item in card.scores] == [("Probe first", True, 2), ("Context recall", False, 2)]


def test_check_passes_quietly_when_every_metric_passes(task_episode):
    card = Scorecard("stand-in", 1)
    card.check(task_episode("lib-31").test_case(), [ContextRecallMetric()], "step0")

    assert [(item.metric, item.score) for item in card.scores] == [("Context recall", 1.0)]


def test_summary_gives_mean_pass_rate_and_pass_k():
    card = Scorecard("real", 3, [score(1, True), score(2, False, 0.9), score(3, True), score(1, True, metric="Probe first")])

    assert card.summary() == {
        "step0/lib-31/Context recall": {"mean": 0.9667, "pass_rate": 0.6667, "pass_k": False, "trials": 3},
        "step0/lib-31/Probe first": {"mean": 1.0, "pass_rate": 1.0, "pass_k": True, "trials": 1}}


@pytest.mark.parametrize(("before", "now", "kind"), [
    ({"mean": 1.0, "pass_k": True}, {"mean": 0.97, "pass_k": False}, "regressions"),
    ({"mean": 0.9, "pass_k": False}, {"mean": 0.8, "pass_k": False}, "regressions"),
    ({"mean": 0.8, "pass_k": False}, {"mean": 0.9, "pass_k": False}, "improvements"),
    ({"mean": 0.97, "pass_k": False}, {"mean": 1.0, "pass_k": True}, "improvements"),
    (None, {"mean": 1.0, "pass_k": True}, "new"),
], ids=["pass-k-lost", "mean-dropped", "mean-rose", "pass-k-gained", "not-in-the-baseline"])
def test_compare_sorts_each_change(before, now, kind):
    changes = compare({"step0/lib-31/Context recall": now}, {} if before is None else {"step0/lib-31/Context recall": before})

    assert [name for name, found in changes.items() if found] == [kind]


def test_a_small_change_in_the_mean_is_no_change():
    assert compare({"k": {"mean": 0.97, "pass_k": False}}, {"k": {"mean": 1.0 - 0.01, "pass_k": False}}) == \
           {"regressions": [], "improvements": [], "new": []}


def test_the_report_holds_every_score_the_summary_and_the_changes(tmp_path):
    card = Scorecard("real", 3, [score(1, True), score(2, False, 0.9), score(3, True)])
    folder = write_report(card, tmp_path, {"step0/lib-31/Context recall": {"mean": 1.0, "pass_k": True}})
    results = json.loads((folder / "results.json").read_text())
    report = (folder / "report.md").read_text()

    assert (results["mode"], results["trials"], len(results["scores"])) == ("real", 3, 3)
    assert results["changes"]["regressions"] == ["step0/lib-31/Context recall: pass^k was true, now false (mean 1.0 → 0.9667)"]
    assert "| step0 | lib-31 | Context recall | 0.9667 | no | 3 |" in report
    assert "- step0 · lib-31 · trial 2 · Context recall 0.9: not read: comments 11-14 of 14 on LIB-31" in report
    assert "**Regressions:** step0/lib-31/Context recall: pass^k was true" in report


def test_a_report_without_a_baseline_says_how_to_make_one(tmp_path):
    folder = write_report(Scorecard("real", 1, [score(1, True)]), tmp_path, None)

    assert "no baseline for mode `real` yet (QR_EVAL_UPDATE_BASELINE=1 writes it)" in (folder / "report.md").read_text()


def test_a_baseline_is_kept_per_mode(tmp_path):
    baseline = tmp_path / "baseline.json"
    write_baseline("stand-in", {"k": {"mean": 1.0}}, baseline)
    write_baseline("real", {"k": {"mean": 0.8}}, baseline)
    write_baseline("real", {"k": {"mean": 0.9}}, baseline)

    assert (read_baseline("stand-in", baseline), read_baseline("real", baseline)) == ({"k": {"mean": 1.0}}, {"k": {"mean": 0.9}})
    assert read_baseline("real", tmp_path / "none.json") is None
