"""Phase 1 evals on each task: Step 0 collects the feature's context completely, only it, without writing, and reports
what it could not read; the gate report keeps its form, copies the gaps line and raises the Phase 1 defects."""
import pytest
from deepeval import assert_test

from evals.metrics import p1_gate_metrics, step0_metrics
from evals.tasks import task_ids


@pytest.mark.parametrize("task_id", task_ids())
def test_step0_collects_the_context(task_episode, task_id):
    assert_test(task_episode(task_id).test_case(), step0_metrics())


@pytest.mark.parametrize("task_id", task_ids())
def test_p1_gate_report(dialogue_episode, task_id):
    assert_test(dialogue_episode(task_id).test_case(), p1_gate_metrics())
