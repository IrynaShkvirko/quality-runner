"""Smoke eval: Phase 1 Step 0 on the integration scenario, scored by the context check."""
from evals.metrics import ContextCheckMetric


def test_step0_leaves_a_context_file_that_passes_the_check(episode, scorecard, trial):
    scorecard.check(episode("proj-12", "PROJ-12").test_case(), [ContextCheckMetric()], "smoke", trial)
