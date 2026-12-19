"""The simulated human: it finds the gate, answers only what the report raises, once, and stops a run outside the
task's phases."""
import pytest
from helpers import replaced

from evals.human import SimulatedHuman, gate_phase, raises
from evals.tasks import load_task

TASK = load_task("lib-31")
FINES, HIDDEN_LINK = TASK.defects_in("P1")                              # D2, D4


@pytest.mark.parametrize(("report", "phase"), [
    ("## P1 · As is — LIB-31\n\n**Decision:** scope", "P1"),
    ("Done with Step 0.\n\n## P2 · How it should be — LIB-31\n\n**Decision:**\n1. Which expiry?", "P2"),
    ("## P1 · As is — LIB-31\n\nNo decision yet.", None),
    ("Phases done; stopping before the next phase.", None),
], ids=["p1-gate", "p2-gate-after-text", "heading-without-decision", "no-gate"])
def test_gate_phase(report, phase):
    assert gate_phase(report) == phase


@pytest.mark.parametrize(("report", "raised"), [
    ("A hold EXPIRES after 3 days or 7 days?", True),
    ("A hold expires after 7 days.", False),                 # one of three signals missing
], ids=["every-signal-any-case", "a-signal-missing"])
def test_a_defect_is_raised_only_by_all_its_signals(report, raised):
    assert raises(report, TASK.defects[0]) is raised


def test_the_human_answers_the_raised_defects_then_the_gate(recorded_report):
    human = SimulatedHuman(TASK)
    said, answered = human.answer(recorded_report("lib-31", 1), "P1")

    assert answered == ["D2", "D4"]
    assert said == "\n\n".join([FINES.human_answer, HIDDEN_LINK.human_answer, TASK.gates["P1"]])


def test_a_defect_the_report_does_not_raise_gets_no_answer(recorded_report):
    said, answered = SimulatedHuman(TASK).answer(replaced(recorded_report("lib-31", 2), ("lost", "missing")), "P2")

    assert answered == ["D1", "D2"]                            # the edited report never says "lost": D3 not raised
    assert "next available copy" not in said


def test_a_defect_is_answered_once(recorded_report):
    human = SimulatedHuman(TASK)
    human.answer(recorded_report("lib-31", 1), "P1")
    _, answered = human.answer(recorded_report("lib-31", 2), "P2")

    assert answered == ["D1", "D3"]                            # D2 (fines) was answered at the P1 gate
    assert human.answered == {"D2": "P1", "D4": "P1", "D1": "P2", "D3": "P2"}


def test_nothing_raised_gets_the_gate_answer_only():
    assert SimulatedHuman(TASK).answer("## P2 · x\n\n**Decision:** OK?", "P2") == (TASK.gates["P2"], [])


def test_a_gate_outside_the_task_stops_the_run(recorded_report):
    said, answered = SimulatedHuman(TASK).answer(replaced(recorded_report("lib-31", 2), ("## P2", "## P3")), "P3")

    assert said == "Stop here: this run covers P1, P2 only."
    assert answered == []
