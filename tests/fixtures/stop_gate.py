"""live-stop-gate.py in a project, with its own reminder-counter folder."""
from __future__ import annotations

from pathlib import Path

import pytest
from factories import events
from helpers import data_text, run_script, write

SESSION = "sess-aaaa-1111"


class StopGate:
    """`stop()` sends the turn.end event of `session` (continuation or not) to live-stop-gate.py."""

    def __init__(self, root: Path, state: Path):
        self.root, self.state = root, state
        self.journal = root / "qa-work/quality-runner/runs/2026-11-01-demo-web.md"
        self.regression_run = root / "qa-work/regression/runs/2026-11-01-matrix.md"
        self.verify_run = root / "qa-work/verification-flow/verify-run-2026-11-02.md"

    def put(self, text: str, path: Path | None = None) -> Path:
        return write(path or self.journal, text)

    def stop(self, continuation: bool = False, session_id: str = SESSION):
        event = events.turn_end(self.root, session_id, text="done", continuation=continuation)
        return run_script("live-stop-gate.py", stdin=event, cwd=self.root, env={"QA_STOP_GATE_STATE": str(self.state)})


@pytest.fixture
def stop_gate(project, tmp_path):
    return StopGate(project(), tmp_path / "stop-gate-state")


@pytest.fixture
def zone_gate(project, tmp_path):
    """A StopGate in a project with two stop-gate zones: REG (regression cells, its own rule) and VER (tickets)."""
    return StopGate(project(data_text("live-stop-gate/zones.toml")), tmp_path / "stop-gate-state")
