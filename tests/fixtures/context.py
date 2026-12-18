"""check-context.py: a project with the Phase 1 Step 0 context file for PROJ-12 (jira, github, figma connected)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from helpers import data_text, run_script
from support.git_repos import commit, git

SCRIPT = "check-context.py"
GOOD = data_text("check-context/PROJ-12.md")
CONFIG = data_text("check-context/project.toml")


def same_items(**changed) -> dict:
    """The current observations of every item in GOOD, as they were fetched; `changed` replaces single items."""
    items = {"CTX-1": {"digest": "sha256:0123456789abcdef", "links": 3},
             "CTX-2": {"digest": "sha256:fedcba9876543210"}, "CTX-3": {"head": "1a2b3c4"}}
    return {"checked": "2026-12-12T09:00Z", "phase": "P3", "items": {**items, **changed}}


class ContextProject:
    """`check(text)` writes the context file and runs `check`; `fresh(current, text=...)` compares it with the current
    observations (and the note citing CTX-1)."""

    def __init__(self, root: Path):
        self.root = root
        self.context = root / "qa-work" / "context" / "PROJ-12.md"
        self.context.parent.mkdir(parents=True)

    def command(self, *args: str, env: dict | None = None):
        return run_script(SCRIPT, list(args), cwd=self.root, env=env or {})

    def check(self, text: str, *extra: str):
        self.context.write_text(text, encoding="utf-8")
        return self.command("check", "--feature", "PROJ-12", *extra)

    def fresh(self, current: dict, text: str = GOOD, note: bool = True):
        self.context.write_text(text, encoding="utf-8")
        current_file = self.root / "current.json"
        current_file.write_text(json.dumps(current), encoding="utf-8")
        args = ["fresh", "--feature", "PROJ-12", "--current", str(current_file)]
        if note:
            note_file = self.root / "note.md"
            note_file.write_text(data_text("check-context/note.md"), encoding="utf-8")
            args += ["--note", str(note_file)]
        return self.command(*args)

    def digest(self, *files: Path) -> str:
        args = [arg for item in files for arg in ("--file", str(item))]
        return json.loads(self.command("digest", *args)[1])["digest"]

    def orders_repo(self) -> Path:
        """A git clone of acme/orders, configured as the project's backend repo."""
        repo = self.root / "orders"
        repo.mkdir()
        git(repo, "init", "-q")
        git(repo, "remote", "add", "origin", "https://github.com/acme/orders.git")
        config = self.root / "quality-runner.toml"
        config.write_text(config.read_text() + '\n[[repos.list]]\nname = "orders"\npath = "./orders"\nrole = "backend"\n')
        return repo


@pytest.fixture
def context_for(project):
    """A ContextProject for a config: CONFIG by default."""
    return lambda config=CONFIG: ContextProject(project(config))


@pytest.fixture
def context_project(context_for):
    return context_for()


@pytest.fixture
def orders_history(context_project):
    """acme/orders with two commits: (old, new); the second changes a.py and adds b.py."""
    repo = context_project.orders_repo()
    old = commit(repo, {"a.py": "1"}, "one")
    return old, commit(repo, {"a.py": "2", "b.py": "x"}, "two")


@pytest.fixture
def secrets_project(project):
    return ContextProject(project('\n[context]\nsecret_env = ["QR_TEST_PAT"]\n'))
