"""Projects with a run journal in place: Phase 5 started, envs configured."""
from __future__ import annotations

import pytest
from factories.qa_files import RUNS, live_journal
from helpers import data_text, write


@pytest.fixture
def live_project(project):
    """A project whose run journal (runs/r.md) has Phase 5 started for session sess-1 (3 cards)."""
    root = project()
    write(root / RUNS / "r.md", live_journal())
    return root


@pytest.fixture
def envs_project(project):
    """A project with a Jira tracker and three environments: dev (default), stage (no writes), prod (no live)."""
    return project(data_text("run-args/project.toml"))
