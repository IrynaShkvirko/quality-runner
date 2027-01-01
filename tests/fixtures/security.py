"""Projects for the injection check and the security guard: a context file with injected text, a quarantine folder."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest
from factories import events
from helpers import data_text, run_script, write

CONTEXT_TEXT = data_text("security/PROJ-12.context.md")
GUARD_CONFIG = ('egress_allow = ["*.trusted.example"]\n[channels.web]\ntool = "playwright-mcp"\n'
                '[envs]\ndefault = "dev"\n[[envs.list]]\nname = "dev"\nbase_url = "https://dev.acme.test"\n'
                'pr_base_url = "https://pr-{pr}.preview.acme.test"\n')


@dataclass
class SecurityProject:
    """A project whose context file for PROJ-12 carries an injected comment and a download-and-run line;
    the quarantine folder is `quarantine` (outside the project)."""
    root: Path
    quarantine: Path
    context: Path
    security_file: Path

    @property
    def quarantined_copy(self) -> Path:
        return self.quarantine / "demo" / "PROJ-12.md"

    def injection(self, *args: str):
        return run_script("check-injection.py", list(args), cwd=self.root)

    def guard(self, tool_kind: str, name: str, tool_input: dict, actor: str = "main"):
        """(exit code, stderr) of security-guard.py for one tool call."""
        event = events.tool_before(self.root, name, tool_kind, tool_input, actor=actor, session_id="s")
        code, _, err = run_script("security-guard.py", ["hook"], stdin=event, cwd=self.root)
        return code, err


def build(project, tmp_path, extra: str = "") -> SecurityProject:
    quarantine = tmp_path / "q"
    root = project(f'\n[security]\nquarantine_dir = "{quarantine}"\n' + extra)
    context = write(root / "qa-work/context/PROJ-12.md", CONTEXT_TEXT)
    return SecurityProject(root, quarantine, context, root / "qa-work/context/PROJ-12.security.md")


@pytest.fixture
def injection_project(project, tmp_path):
    return build(project, tmp_path)


@pytest.fixture
def guarded_project(project, tmp_path):
    """A SecurityProject with an egress allowlist (*.trusted.example), Playwright for web, and env dev with a PR
    preview host pattern."""
    return build(project, tmp_path, GUARD_CONFIG)
