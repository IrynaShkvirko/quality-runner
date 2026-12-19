"""The simulated human: answers the agent's gates from the task's answer key, the way a person on the team would.

At a gate the agent shows a report and asks for a decision, then ends its turn. The simulated human reads the
report, and for each planted defect the report raises (every one of the defect's `signals` appears in it) it gives
that defect's `human_answer`, once. Then it adds the task's answer for the gate (`[gates]` in task.toml). It never
answers a defect the agent did not raise: a person does not volunteer the answer to a question nobody asked, so a
missed defect stays missed for the rest of the run.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from evals.tasks import Defect, Task

GATE_HEADING = re.compile(r"^## (P\d) · ", re.M)
DECISION = "**Decision:**"


def gate_phase(text: str) -> str | None:
    """The phase whose gate report `text` ends with ("P1", ...), or None when the turn did not stop at a gate. A gate
    report has the `## P{N} · ` heading and the `**Decision:**` block (assets/output/_gate-report.md)."""
    headings = GATE_HEADING.findall(text)
    return headings[-1] if headings and DECISION in text else None


def raises(report: str, defect: Defect) -> bool:
    """The report raises the defect: every one of its signals appears in it, in any letter case."""
    text = report.casefold()
    return all(signal.casefold() in text for signal in defect.signals)


@dataclass
class SimulatedHuman:
    task: Task
    answered: dict[str, str] = field(default_factory=dict)     # defect id -> the phase whose gate raised it first

    def answer(self, report: str, phase: str) -> tuple[str, list[str]]:
        """(what the human says at this gate, the ids of the defects it answered)."""
        if phase not in self.task.phases:
            return f"Stop here: this run covers {', '.join(self.task.phases)} only.", []
        raised = [defect for defect in self.task.defects if defect.id not in self.answered and raises(report, defect)]
        for defect in raised:
            self.answered[defect.id] = phase
        return "\n\n".join([*(defect.human_answer for defect in raised), self.task.gates[phase]]), [defect.id for defect in raised]
