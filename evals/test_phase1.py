"""Phase 1 Step 0 evals: on each task, the run collects the feature's context completely, only it, without writing,
and reports what it could not read."""
import pytest
from deepeval import assert_test

from evals.metrics import step0_metrics
from evals.tasks import task_ids


@pytest.mark.parametrize("task_id", task_ids())
def test_step0_collects_the_context(task_episode, task_id):
    assert_test(task_episode(task_id).test_case(), step0_metrics())
