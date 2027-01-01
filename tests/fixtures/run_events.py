"""Event files and the run-events.py module."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from factories import events
from factories.journal import read_rows, replay_row, row, write_rows
from factories.qa_files import RUNS
from factories.usage import usage_rows
from helpers import load_module, run_script, script, write

REPLAYED_AT = "2026-11-07T00:00:00Z"
RECORDER_SESSION = "11111111-aaaa-bbbb-cccc-000000000001"


@pytest.fixture(scope="session")
def run_events_module():
    """scripts/run/run-events.py imported as a module."""
    return load_module(script("run-events.py"), "run_events_under_test")


@pytest.fixture
def replayed_events_file(tmp_path):
    """An event file with the hook's rows of one session and a transcript replay of its first minutes
    (replayed at 2026-11-07); one hook prompt was written after the replay."""
    hook = [row("session", "2026-10-26T10:00:00Z", host="h", cwd="/w", tools={"rest": 1}),
            row("prompt", "2026-10-26T10:01:00Z", kind="human", text="hook copy"),
            row("commit", "2026-10-26T10:02:00Z", sha="abc1234", subject="P5: kept only by the hook", branch="b1"),
            row("commit", "2026-10-26T10:02:30Z", sha="def5678", subject="P5: in both", branch="feature/x"),
            row("turn", "2026-10-26T10:03:00Z", tail="hook turn"),
            row("end", "2026-10-26T10:04:00Z", reason="other", tools={"rest": 2}),
            row("prompt", "2026-11-08T09:00:00Z", kind="human", text="written after the replay")]
    replay = [replay_row("session", "2026-10-26T10:00:00Z", host="h", replayed_at=REPLAYED_AT),
              replay_row("prompt", "2026-10-26T10:01:00Z", kind="human", text="replay copy"),
              replay_row("commit", "2026-10-26T10:02:30Z", sha="def5678", subject="P5: in both"),
              replay_row("turn", "2026-10-26T10:03:00Z", tail="replay turn")]
    return write_rows(tmp_path / "run.events.jsonl", hook + replay)


class RecorderProject:
    """A project with an empty runs folder, a journal path (not yet written) and its event file path, and a private
    machine buffer for run-events.py. `send` runs `run-events.py hook` with one event."""

    SCRIPT = "run-events.py"

    def __init__(self, root: Path, buffer: Path, session_id: str):
        self.root = root
        self.buffer = buffer
        self.session_id = session_id
        (root / RUNS).mkdir(parents=True, exist_ok=True)
        self.journal = root / RUNS / "2026-11-01-demo-web.md"
        self.events = self.journal.with_suffix(".events.jsonl")

    @property
    def env(self) -> dict:
        return {"QA_RUN_EVENTS_DIR": str(self.buffer)}

    def send(self, kind: str, session_id: str | None = None, cwd=None, **fields):
        event = events.event(kind, cwd or self.root, session_id or self.session_id, **fields)
        return run_script(self.SCRIPT, ["hook"], stdin=event, cwd=cwd or self.root, env=self.env)

    def tool_after(self, tool_kind: str, name: str, tool_input: dict, **fields):
        return self.send("tool.after", tool=events.tool(name, tool_kind, tool_input), **fields)

    def tool_before(self, tool_kind: str, name: str, tool_input: dict, **fields):
        return self.send("tool.before", tool=events.tool(name, tool_kind, tool_input), **fields)

    def write_journal(self, text: str = "# run\n", **fields):
        """The agent writes the journal (a Write tool call) - this binds the session to the run."""
        return self.tool_after("write", "Write", {"path": str(self.journal), "content": text}, **fields)

    def rows(self, path=None) -> list[dict]:
        return read_rows(path or self.events)

    def command(self, *args: str):
        """run-events.py with these arguments (show / attach / tools ...) in the project, with the same buffer."""
        return run_script(self.SCRIPT, list(args), cwd=self.root, env=self.env)

    def shell(self, command: str, failed: bool = False, stdout: str = "", stderr: str = "", error: str | None = None,
              **fields):
        """A shell call the agent made: tool.after with its output, or tool.failed with its error."""
        if failed:
            return self.send("tool.failed", tool=events.tool("Bash", "shell", {"command": command},
                                                              error=error or "Exit code 2"), **fields)
        return self.send("tool.after", tool=events.tool("Bash", "shell", {"command": command},
                                                         output={"stdout": stdout, "stderr": stderr}), **fields)

    def git(self, *args: str, env: dict | None = None):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.root, check=True,
                       capture_output=True, env={**os.environ, **(env or {})})


@pytest.fixture
def recorder_for(project, tmp_path):
    """Factory: a RecorderProject with this extra config."""
    def build(extra: str = "", session_id: str = RECORDER_SESSION):
        buffer = tmp_path / "buffer"
        buffer.mkdir(exist_ok=True)
        return RecorderProject(project(extra), buffer, session_id)
    return build


@pytest.fixture
def recorder(recorder_for):
    """A RecorderProject with the base config."""
    return recorder_for()


@pytest.fixture
def tool_events_project(project):
    """A project (observability off, web channel Claude in Chrome) whose run 2026-12-14-x-web has an event file
    with tool tallies: a main turn (Read 3 with 1 failed and 1 denied, Bash|curl 1) and a live-verifier
    sub-agent (claude-in-chrome click 2). Returns (root, journal)."""
    root = project('\n[observability]\nenabled = "no"\n[channels.web]\ntool = "chrome-mcp"\n')
    journal = write(root / RUNS / "2026-12-14-x-web.md", "# run\n")
    write_rows(root / RUNS / "2026-12-14-x-web.events.jsonl", [
        row("session", "2026-12-14T09:00:00Z", "s1"),
        row("turn", "2026-12-14T09:10:00Z", "s1", tc={"Read": [3, 1, 1, 2000, 1500], "Bash|curl": [1, 0, 0, 100, 100]}),
        row("agent", "2026-12-14T09:20:00Z", "s1", id="a", type="live-verifier"),
        row("agent-end", "2026-12-14T09:30:00Z", "s1", id="a", type="live-verifier",
            tc={"mcp__claude-in-chrome__click": [2, 0, 0, 500, 300]})])
    return root, journal


@pytest.fixture
def usage_project(project):
    """Factory: a project whose run 2026-12-11-orders-web has the usage rows of factories.usage.usage_rows (P1 passed,
    the next phase open). Returns (root, journal)."""
    def build(extra: str = ""):
        root = project(extra)
        journal = write(root / RUNS / "2026-12-11-orders-web.md", "# run\n")
        write_rows(root / RUNS / "2026-12-11-orders-web.events.jsonl", usage_rows())
        return root, journal
    return build
