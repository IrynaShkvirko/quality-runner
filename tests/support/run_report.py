"""run-report.py in a prepared project: build / check / publish, and writing the human sections."""
from __future__ import annotations

import json
from pathlib import Path

from helpers import run_script

ARGS = ["--feature", "PROJ-12", "--module", "orders", "--platform", "web", "--env", "dev", "--date", "2026-12-11"]
SUMMARY = "Renaming works for managers; two orders can still get the same name."
RISKS = "The CRM sync could not be checked on dev."


class ReportProject:
    """A project with the PROJ-12 test cases (tc.md), its tracker writes file and a `store` publish target (pub.py).
    `report` is where the build writes the report (its .json sits next to it)."""

    def __init__(self, root: Path):
        self.root = root
        self.cases_file = root / "tc.md"
        self.report = root / "qa-work" / "reports" / "demo" / "orders" / "PROJ-12" / "2026-12-11-web.md"
        self.events_file = root / "qa-work" / "quality-runner" / "runs" / "2026-12-11-web.events.jsonl"

    def run(self, mode: str, *extra: str):
        cases = ["--tc", str(self.cases_file)] if mode != "publish" else []
        return run_script("run-report.py", [mode, *ARGS, *cases, *extra], cwd=self.root)

    def result(self) -> dict:
        return json.loads(self.report.with_suffix(".json").read_text(encoding="utf-8"))

    def write_sections(self) -> None:
        """Replace the two `{write ...}` placeholders of the built report with written text."""
        text = self.report.read_text(encoding="utf-8")
        for placeholder, written in (("{write the summary", SUMMARY), ("{write the risks", RISKS)):
            start = text.index(placeholder)
            text = text.replace(text[start:text.index("}", start) + 1], written)
        self.report.write_text(text, encoding="utf-8")

    def build_and_write(self) -> None:
        code, _, err = self.run("build")
        if code != 0:
            raise RuntimeError(f"run-report.py build exited {code}: {err}")
        self.write_sections()
