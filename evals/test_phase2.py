"""Phase 2 evals on each task: the gate report keeps its form and raises the Phase 2 defects; the feature note
escalates them in the decision list, which keeps its form; every rule is grounded in a source the run read; the
skeptic ran behind its guard, and the report claims no audit that did not happen."""
import pytest

from evals.metrics import p2_metrics
from evals.tasks import task_ids


@pytest.mark.parametrize("task_id", task_ids())
def test_p2_gate_and_rules(dialogue_episode, scorecard, task_id, trial):
    scorecard.check(dialogue_episode(task_id).test_case(), p2_metrics(), "p2", trial)
