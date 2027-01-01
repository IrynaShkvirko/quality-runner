#!/usr/bin/env python3
"""What a session needs to know after its context was compacted: its run, whether a gate is open, what to read again.

The run is the unfinished run journal whose event file has this session. The last phase is the last one committed, not
the current one: only the commit is recorded. The adapter prints ``lines`` into the context (SessionStart with source
``compact``); no run for the session -> no lines.

  run-reminder.py --session ID

Prints (JSON): lines.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config
import _events
import _gates
import _journal

NO_GATES = "every-phase"   # how a run whose journal has no `gates:` was started


def run_of(runs: Path, session: str) -> tuple[str, str, list] | None:
    """(journal name, journal text, events) of the unfinished run that has the session, the newest one."""
    for journal in reversed(_journal.list_journals(runs)):
        events_file = Path(_events.event_file(str(journal)))
        if not events_file.is_file():
            continue
        try:
            text = journal.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if not _journal.status_in_progress(text):
            continue
        events = _events.read_events(str(events_file))
        if any(event.get("sid") == session for event in events):
            return journal.name, text, events
    return None


def reminder(runs: Path, session: str) -> list[str]:
    found = run_of(runs, session)
    if not found:
        return []
    name, text, events = found
    last = max((int(number) for _, label in _events.phase_commits(events)
                for number in re.findall(r"P([1-6])", label.split("\u2192")[0])), default=0)
    lines = [f"[quality-runner] The context was compacted. Run: {name} · gates: "
             f"{_journal.header_field(text, 'gates') or NO_GATES} · last phase committed: "
             f"{f'P{last}' if last else 'none'}"]
    if "open" in (_gates.from_events_files(runs, session), _gates.from_journals(runs, session)):
        lines.append("A gate is open: write nothing to the note or the test cases until the human answers.")
    lines.append('Before the next step read again: SKILL.md, the current phase file, note section 1 '
                 '"Where we stopped".')
    return lines


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("run-reminder.py", __doc__)
    parser.add_argument("--session", required=True, metavar="ID", help="the session that was compacted")
    args = parser.parse_args(argv)
    _common.emit({"lines": reminder(_config.load(cfg_arg).path("qa.runs"), args.session)})
    return 0


if __name__ == "__main__":
    _common.run(main)
