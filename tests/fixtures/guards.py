"""Projects for the hook guards: a run journal and an event file to write, and the guard to ask."""
from __future__ import annotations

from pathlib import Path

import pytest
from factories.journal import write_rows
from factories.qa_files import RUNS, front_matter
from helpers import data_text, run_script, write


class HookProject:
    """A project plus one hook script. `decide(event)` -> exit code; `ask(event)` -> (code, out, err)."""

    def __init__(self, root: Path, script: str, journal_name: str = "r.md"):
        self.root = root
        self.script = script
        self.runs = root / RUNS
        self.journal = self.runs / journal_name
        self.events_file = self.runs / "r.events.jsonl"

    def write_journal(self, text: str) -> Path:
        return write(self.journal, text)

    def put(self, body: str, status: str = "in-progress") -> Path:
        """The journal: front matter (status, phases [P1, P5]) and this body."""
        return write(self.journal, front_matter(status=status, phases="[P1, P5]") + body)

    def write_events(self, *rows: dict) -> Path:
        return write_rows(self.events_file, list(rows))

    def ask(self, event, args: tuple = ("hook",)):
        return run_script(self.script, list(args), stdin=event, cwd=self.root)

    def decide(self, event, args: tuple = ("hook",)) -> int:
        return self.ask(event, args)[0]


@pytest.fixture
def executor_project(project, tmp_path):
    """live-executor-guard.py in a project with a web channel (Playwright MCP), device prefixes, commands and patterns;
    the journal is runs/2026-10-26-demo-web.md (empty until `put`)."""
    root = project(data_text("live-executor-guard/project.toml"))
    return HookProject(root, "live-executor-guard.py", "2026-10-26-demo-web.md")


@pytest.fixture
def gate_project(project):
    """gate-wait-hook.py in a plain project; `note` and `case_file` are paths the gate protects."""
    hook = HookProject(project(), "gate-wait-hook.py")
    hook.note = str(hook.root / "qa-work/feature-notes/orders/report.md")
    hook.case_file = str(hook.root / "qa-work/test-cases/orders/functional-v1.0.md")
    return hook
