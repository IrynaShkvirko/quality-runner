"""The checks of a phase, run by the server: the session does not run them, skip them or report on them.

Each is one of the skill's own scripts, which the phase files already tell a run to use. A check that cannot run, for
a missing file or a broken config, counts as failed.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import _config
import _events
import _journal
import _panel
import _phases
import _runs

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "quality-runner" / "scripts"
TIMEOUT = 60
MAX_DETAIL = 1500


def _phase(text: str, events: list[dict], summary: dict) -> tuple[int, bool]:
    """The phase to check and whether it waits at its gate: the waiting one, else the last one done. 0 when there is
    neither."""
    found = _phases.timeline(text, events, summary["status"], summary["phases"])
    numbered = list(enumerate(found["phases"], 1))
    waiting = next((number for number, phase in numbered if phase["state"] == "waiting"), 0)
    done = max((number for number, phase in numbered if phase["state"] == "done"), default=0)
    return waiting or done, bool(waiting)


def _between_batches(text: str) -> bool:
    """Phase 5 stopped at a batch boundary or was broken off: not all of its cases have run yet."""
    markers = re.findall(r"<!--\s*P5-(PLAN|ABORTED)\b", text)
    return markers[-1:] == ["ABORTED"]


def _before_gate(commands: list) -> list:
    """While a phase waits at its gate, what the answer will settle is not yet a failure: a deferral Phase 3 proposes
    (``by: pending``), and the tickets Phase 6 asks to file."""
    asking = ("cases/check-coverage-map.py", "checks/check-writes.py")
    return [(script, [*arguments, "--gate"] if script in asking and arguments else arguments)
            for script, arguments in commands]


def _drafted(text: str, commands: list) -> list:
    """A ``single-approval`` run also has to show a draft for everything it wrote to the tracker."""
    if _journal.header_field(text, "gates") != "single-approval":
        return commands
    return [(script, [*arguments, "--drafted"] if script == "checks/check-writes.py" and arguments else arguments)
            for script, arguments in commands]


def _review(cfg: _config.Config, text: str, journal: Path, phase: int) -> list[tuple[str, list[str]]]:
    """The review check of a phase that a ``single-approval`` run has reviewed."""
    if phase not in (3, 5) or _journal.header_field(text, "gates") != "single-approval":
        return []
    return [("checks/check-review.py", ["--journal", cfg.rel(journal), "--phase", f"P{phase}"])]


def _commands(cfg: _config.Config, phase: int, feature: str, cases: list[str]) -> list[tuple[str, list[str] | None]]:
    """``(script, arguments)`` of a phase; None for arguments when the file the check is for is not there."""
    ticket = ["--feature", feature] if feature else None
    tags = [("cases/check-tc-tags.py", [path]) for path in cases] or [("cases/check-tc-tags.py", None)]
    coverage = [("cases/check-coverage-map.py", [path]) for path in cases] or [("cases/check-coverage-map.py", None)]
    return {
        1: [("checks/check-context.py", ticket and ["check", *ticket]), ("checks/check-context.py", ["secrets"])],
        2: [("checks/check-decision-list.py", []), ("checks/check-knowledge.py", [])],
        3: coverage + tags,
        4: tags,
        5: [("cases/check-tc-verdicts.py", cases or None)],
        6: [("checks/check-writes.py", ticket), ("checks/check-context.py", ["secrets"]),
            ("cases/check-module-matrix.py", [])],
    }[phase]


def _check(cfg: _config.Config, script: str, arguments: list[str] | None) -> dict:
    name = " ".join([Path(script).stem, *(arguments or [])])
    if arguments is None:
        return {"name": name, "ok": False, "detail": "the file this check reads was not found"}
    command = [sys.executable, str(SCRIPTS / script), "--config", str(cfg.file), *arguments]
    try:
        done = subprocess.run(command, cwd=cfg.root, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              errors="replace", timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"name": name, "ok": False, "detail": f"the check did not finish: {type(error).__name__}"}
    said = "" if done.returncode == 0 else (done.stderr.strip() or done.stdout.strip())[-MAX_DETAIL:]
    return {"name": name, "ok": done.returncode == 0, "detail": said}


def reached(cfg: _config.Config, run: str) -> int:
    """The last phase the run committed, 0 when it closed none."""
    for summary, journal, path in _runs.each_run(cfg) if run else []:
        if summary["id"] == run and path.is_file():
            return _phases.reached(journal.read_text(encoding="utf-8", errors="replace"), _events.read_events(str(path)))
    return 0


def batch_ended(cfg: _config.Config, session: str) -> bool:
    """The session stopped Execute at a batch boundary: the plan is approved, and the cards left need a fresh one."""
    for summary, journal, _ in _runs.each_run(cfg):
        if summary["id"] == _runs.run_of(cfg, session):
            return _phases.between_batches(journal.read_text(encoding="utf-8", errors="replace"), session)
    return False


def closed_by(cfg: _config.Config, session: str) -> int:
    """The last phase the session committed, 0 when it closed none."""
    for summary, _, path in _runs.each_run(cfg):
        if summary["id"] != _runs.run_of(cfg, session) or not path.is_file():
            continue
        own = [event for event in _events.read_events(str(path)) if event.get("sid") == session]
        return max((int(number) for _, label in _events.phase_commits(own)
                    for number in re.findall(r"P([1-6])", label.split("\u2192")[0])), default=0)
    return 0


def single_approval(cfg: _config.Config, session: str) -> bool:
    """Whether the session's run records ``single-approval``. The command alone does not say: a run keeps the gates it
    started with, and one without ``gates:`` stopped after every phase."""
    for summary, journal, _ in _runs.each_run(cfg):
        if summary["id"] == _runs.run_of(cfg, session):
            text = journal.read_text(encoding="utf-8", errors="replace")
            return _journal.header_field(text, "gates") == "single-approval"
    return False


def run(cfg: _config.Config, run_id: str) -> list[dict]:
    """``[{"name", "ok", "detail"}]`` for the run's current phase; nothing to check without a journal or a phase."""
    main, cfg = cfg, _runs.home(cfg, run_id)    # the scripts read the run's files where the run wrote them
    if cfg.root != main.root and cfg.file == main.file:
        return [{"name": "phase checks", "ok": False,
                 "detail": f"{main.file.name} is not in this run's worktree: commit it, so that the checks can run"}]
    for summary, journal, path in _runs.each_run(cfg) if run_id else []:
        if summary["id"] != run_id:
            continue
        text = journal.read_text(encoding="utf-8", errors="replace")
        events = _events.read_events(str(path)) if path.is_file() else []
        phase, waiting = _phase(text, events, summary)
        if not phase or (phase in (4, 5) and _between_batches(text)):
            return []
        found = _runs.TICKET_KEY.search(summary["name"])
        key = found.group(0) if found else ""
        feature = _journal.header_field(text, "feature") or key
        cases = [entry["path"] for entry in _panel.artifacts(cfg, key, feature, summary.get("modules", []))
                 if entry["kind"] == "test_cases"]
        # A module holds other features' cases too: those that name the ticket are this run's.
        cases = [case for case in cases if _panel.mentions(cfg, case, key)] or cases
        commands = _drafted(text, _commands(cfg, phase, feature, cases)) + _review(cfg, text, journal, phase)
        if waiting:
            commands = _before_gate(commands)
        return [_check(cfg, script, arguments) for script, arguments in commands]
    return []
