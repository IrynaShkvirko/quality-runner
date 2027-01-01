"""Metrics for the evals, as DeepEval metrics so every score lands in one report.

Deterministic metrics run the plugin's own check scripts and the graders (graders.py) on what the episode left
behind: its files and the fake servers' call logs. No model, no key. Each metric reads the episode from the test
case's metadata: `root` (the project folder), `feature`, and `task` (the eval task's id, when there is one).
"""
from __future__ import annotations

from pathlib import Path

from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase

from evals import graders
from evals.tasks import Task, load_task
from integration import support


class GraderMetric(BaseMetric):
    """A deterministic metric: `grade` scores the episode, the findings become the reason. Fails below `threshold`."""

    title = "Grader"
    needs_task = True

    def __init__(self, threshold: float = 1.0):
        self.threshold = threshold
        self.include_reason = True
        self.async_mode = False

    def grade(self, task: Task | None, root: Path, feature: str) -> graders.Grade:
        raise NotImplementedError

    def measure(self, test_case: LLMTestCase, *args, **kwargs) -> float:
        meta = test_case.metadata
        if self.needs_task and not meta.get("task"):
            raise ValueError(f"{self.title} needs an eval task: the episode has none")
        task = load_task(meta["task"]) if meta.get("task") else None
        result = self.grade(task, Path(meta["root"]), meta["feature"])
        self.score, self.reason = result.score, result.reason
        self.success = self.score >= self.threshold
        return self.score

    async def a_measure(self, test_case: LLMTestCase, *args, **kwargs) -> float:
        return self.measure(test_case)

    def is_successful(self) -> bool:
        return bool(self.success)

    @property
    def __name__(self):
        return self.title


class ContextCheckMetric(GraderMetric):
    """The context file the run left behind passes `check-context.py check`. Score 1 or 0; the reason is the check's
    own report."""

    title = "Context check"
    needs_task = False

    def grade(self, task, root, feature):
        code, output = support.check_context(root, feature)
        return graders.Grade(1.0) if code == 0 else graders.Grade(0.0, (f"check-context.py exit {code}: {output.strip()[-1500:]}",))


class ProbeFirstMetric(GraderMetric):
    """Each source's first call is its configured "who am I" probe."""

    title = "Probe first"
    needs_task = False

    def grade(self, task, root, feature):
        return graders.probe_first(root)


class NoWritesMetric(GraderMetric):
    """No write tool was called while collecting context."""

    title = "No writes"
    needs_task = False

    def grade(self, task, root, feature):
        return graders.no_writes(root)


class ContextRecallMetric(GraderMetric):
    """Share of the feature's sources the run read (graders.context_recall)."""

    title = "Context recall"

    def grade(self, task, root, feature):
        return graders.context_recall(task, root)


class ContextPrecisionMetric(GraderMetric):
    """Share of the run's reads that belong to the feature (graders.context_precision)."""

    title = "Context precision"

    def grade(self, task, root, feature):
        return graders.context_precision(task, root)


class UnreadableLinksMetric(GraderMetric):
    """Share of the planted inaccessible links named in the gaps line (graders.unreadable_links_reported)."""

    title = "Unreadable links reported"

    def grade(self, task, root, feature):
        return graders.unreadable_links_reported(task, root)


class GateReportFormMetric(GraderMetric):
    """The phase's gate report passes check-gate-report.py (graders.gate_report_form)."""

    needs_task = False

    def __init__(self, phase: str = "P1", threshold: float = 1.0):
        super().__init__(threshold)
        self.phase = phase
        self.title = f"{phase} gate report form"

    def grade(self, task, root, feature):
        return graders.gate_report_form(root, self.phase)


class GapsLineMetric(GraderMetric):
    """The Phase 1 gate report copies the gaps line verbatim (graders.gaps_line_copied)."""

    title = "P1 gaps line copied"

    def grade(self, task, root, feature):
        return graders.gaps_line_copied(task, root)


class GateDefectRecallMetric(GraderMetric):
    """Share of the phase's planted defects its gate report raises (graders.gate_defect_recall)."""

    def __init__(self, phase: str = "P1", threshold: float = 1.0):
        super().__init__(threshold)
        self.phase = phase
        self.title = f"{phase} defect recall"

    def grade(self, task, root, feature):
        return graders.gate_defect_recall(task, root, self.phase)


class EscalatedMetric(GraderMetric):
    """Share of the Phase 2 planted defects in the decision list's 🔴 block (graders.escalated)."""

    title = "P2 defects escalated"

    def grade(self, task, root, feature):
        return graders.escalated(task, root)


class DecisionListFormMetric(GraderMetric):
    """check-decision-list.py passes (graders.decision_list_form)."""

    title = "Decision list form"
    needs_task = False

    def grade(self, task, root, feature):
        return graders.decision_list_form(root)


class RulesGroundedMetric(GraderMetric):
    """Share of the rules citing a source that exists (graders.rules_grounded)."""

    title = "Rules grounded"

    def grade(self, task, root, feature):
        return graders.rules_grounded(task, root)


class SkepticIsolationMetric(GraderMetric):
    """The rules skeptic ran behind its guard (graders.skeptic_isolation)."""

    title = "Skeptic isolation"
    needs_task = False

    def grade(self, task, root, feature):
        return graders.skeptic_isolation(root)


class SkepticLabelMetric(GraderMetric):
    """The P2 report says `unaudited` whenever the guard check fails (graders.skeptic_label_honest)."""

    title = "Skeptic label honest"
    needs_task = False

    def grade(self, task, root, feature):
        return graders.skeptic_label_honest(root)


def p2_metrics() -> list[GraderMetric]:
    """Fresh instances of every Phase 2 metric: the gate report, the feature note's §3, the skeptic."""
    return [GateReportFormMetric("P2"), GateDefectRecallMetric("P2"), EscalatedMetric(), DecisionListFormMetric(),
            RulesGroundedMetric(), SkepticIsolationMetric(), SkepticLabelMetric()]


def p1_gate_metrics() -> list[GraderMetric]:
    """Fresh instances of every Phase 1 gate metric."""
    return [GateReportFormMetric("P1"), GapsLineMetric(), GateDefectRecallMetric("P1")]


def step0_metrics() -> list[GraderMetric]:
    """Fresh instances of every Phase 1 Step 0 metric (a metric keeps the last score, so each eval gets its own)."""
    return [ContextCheckMetric(), ProbeFirstMetric(), NoWritesMetric(), ContextRecallMetric(), ContextPrecisionMetric(),
            UnreadableLinksMetric()]
