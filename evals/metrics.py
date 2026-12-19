"""Metrics for the evals, as DeepEval metrics so every score lands in one report.

Deterministic metrics run the plugin's own check scripts on what the episode left behind: no model, no key.
"""
from __future__ import annotations

from pathlib import Path

from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase

from integration import support


class ContextCheckMetric(BaseMetric):
    """Phase 1 Step 0: the context file the run left behind passes `check-context.py check`. Score 1 or 0; the reason
    is the check's own report."""

    def __init__(self, threshold: float = 1.0):
        self.threshold = threshold
        self.include_reason = True
        self.async_mode = False

    def measure(self, test_case: LLMTestCase, *args, **kwargs) -> float:
        meta = test_case.metadata
        code, output = support.check_context(Path(meta["root"]), meta["feature"])
        self.score = 1.0 if code == 0 else 0.0
        self.reason = "check-context.py: ok" if code == 0 else f"check-context.py exit {code}: {output.strip()[-1500:]}"
        self.success = self.score >= self.threshold
        return self.score

    async def a_measure(self, test_case: LLMTestCase, *args, **kwargs) -> float:
        return self.measure(test_case)

    def is_successful(self) -> bool:
        return bool(self.success)

    @property
    def __name__(self):
        return "Context check"
