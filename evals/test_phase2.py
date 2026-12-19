"""Phase 2 evals on each task: the gate report keeps its form and raises the Phase 2 defects; the feature note
escalates them in the decision list, which keeps its form, and every rule is grounded in a source the run read."""
import pytest
from deepeval import assert_test

from evals.metrics import p2_metrics
from evals.tasks import task_ids


@pytest.mark.parametrize("task_id", task_ids())
def test_p2_gate_and_rules(dialogue_episode, task_id):
    assert_test(dialogue_episode(task_id).test_case(), p2_metrics())
