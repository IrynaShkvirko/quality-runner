"""Smoke eval: Phase 1 Step 0 on the integration scenario, scored by the context check."""
from deepeval import assert_test

from evals.metrics import ContextCheckMetric


def test_step0_leaves_a_context_file_that_passes_the_check(episode):
    assert_test(episode("proj-12", "PROJ-12").test_case(), [ContextCheckMetric()])
