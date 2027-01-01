"""run-reminder.py: after a compaction, the session's run, its last committed phase and an open gate."""
import json

import pytest
from factories.journal import SESSION_ID, row, write_rows
from helpers import data_text, run_script, write

SCRIPT = "run-reminder.py"
NAME = "2026-11-01-orders-web.md"
COMMIT = row("commit", "2026-11-01T10:00:00Z", subject="P2: rules of the orders feature")
GATE = row("gate", "2026-11-01T11:00:00Z", via="gate", ask="OK?")


@pytest.fixture
def run_of_session(project):
    """Factory: a project with one run journal and these event rows."""
    def build(*rows: dict, journal: str | None = None):
        root = project()
        path = root / "qa-work/quality-runner/runs" / NAME
        write(path, journal or data_text("run-reminder/journal.md"))
        write_rows(path.with_suffix(".events.jsonl"), list(rows))
        return root
    return build


def lines_of(root, session: str = SESSION_ID) -> list[str]:
    code, out, err = run_script(SCRIPT, ["--session", session], cwd=root)
    assert code == 0, err
    return json.loads(out)["lines"]


def test_names_the_run_its_gates_and_last_committed_phase(run_of_session):
    lines = lines_of(run_of_session(COMMIT))

    assert f"Run: {NAME} · gates: single-approval · last phase committed: P2" in lines[0]
    assert len(lines) == 2
    assert "read again" in lines[1]


def test_open_gate_adds_the_write_nothing_line(run_of_session):
    lines = lines_of(run_of_session(COMMIT, GATE))

    assert len(lines) == 3
    assert "write nothing" in lines[1]


def test_journal_without_gates_field_and_commit(run_of_session):
    journal = data_text("run-reminder/journal.md").replace("gates: single-approval\n", "")
    lines = lines_of(run_of_session(row("prompt", "2026-11-01T10:00:00Z", kind="human"), journal=journal))

    assert "gates: every-phase · last phase committed: none" in lines[0]


def test_finished_run_and_other_session_give_nothing(run_of_session):
    done = data_text("run-reminder/journal.md").replace("in-progress", "done")

    assert lines_of(run_of_session(COMMIT, journal=done)) == []
    assert lines_of(run_of_session(COMMIT), "another-session") == []
