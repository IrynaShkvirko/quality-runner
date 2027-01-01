"""Whether a gate is open for a session: shared by the gate-wait guard and the reminder after a compaction.

Two sources: the harness-written event files ``<journal>.events.jsonl`` and the ``GATE-OPEN`` / ``GATE-CLOSED``
markers of the run journals (guards/gate-wait-hook.py says how they are weighed).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import _journal

HUMAN_PROMPTS = ("human", "click", "relayed", "session-msg")   # answers; agent-msg / system / command are not


def from_events_files(runs: Path, sid: str):
    """'open' / 'closed' / None from the harness event files of this session."""
    state, seen = None, False
    if not runs.is_dir():
        return None
    rows = []
    for events_file in sorted(runs.glob("*.events.jsonl")):
        try:
            lines = events_file.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        for line_no, line in enumerate(lines):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if sid and str(row.get("sid") or "") == sid:
                rows.append((row.get("ts") or "", line_no, row))
    rows.sort(key=lambda row: (row[0], row[1]))
    for _, _, row in rows:
        if row.get("ev") == "gate":
            seen = True
            state = "closed" if (row.get("via") == "ask" and row.get("answer")) else "open"
        elif row.get("ev") == "turn" and row.get("gate_form"):
            seen = True
            state = "open"          # a text gate: the report was shown and the turn ended
        elif row.get("ev") == "prompt" and row.get("kind") in HUMAN_PROMPTS and state == "open":
            state = "closed"
    return state if seen else None


def from_journals(runs: Path, sid: str):
    """'open' / 'closed' / None from GATE-OPEN / GATE-CLOSED markers owned by the session."""
    esc = re.escape(sid)
    state = None
    for journal in _journal.list_journals(runs):
        try:
            text = journal.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for marker in re.finditer(rf"<!--\s*GATE-(OPEN|CLOSED)\s+session={esc}\b[^>]*-->", text):
            state = marker.group(1).lower()
    return state
