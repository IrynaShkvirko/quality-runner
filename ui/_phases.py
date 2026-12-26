"""Where each of a run's six phases stands, read from its journal and event file.

A phase is done when a commit names it. A gate is open under the same rules as ``scripts/guards/gate-wait-hook.py``:
the event file or a ``GATE-OPEN`` marker says so. Nothing is guessed: without an event file, a running run's phases
are "unknown".
"""
from __future__ import annotations

import re

import _events

NAMES = ("Explore", "Define", "Design", "Verify", "Execute", "Report")
ANSWERS = ("human", "click", "relayed", "session-msg")


def _committed(events: list[dict]) -> set[int]:
    done: set[int] = set()
    for _, label in _events.phase_commits(events):
        numbers = [int(number) for number in re.findall(r"P([1-6])", label)]
        if "\u2192" in label:    # "P2\u2192P3" closes P2 and opens P3
            done.add(numbers[0])
        else:
            done.update(range(numbers[0], numbers[-1] + 1))
    return done


def gate_open(journal: str, events: list[dict]) -> bool:
    asked = False
    for event in sorted(events, key=lambda row: row.get("ts") or ""):
        if event.get("ev") == "gate":
            asked = not (event.get("via") == "ask" and event.get("answer"))
        elif event.get("ev") == "turn" and event.get("gate_form"):
            asked = True
        elif event.get("ev") == "prompt" and event.get("kind") in ANSWERS:
            asked = False
    markers = re.findall(r"<!--\s*GATE-(OPEN|CLOSED)\s+session=", journal)
    return asked or markers[-1:] == ["OPEN"]


def timeline(journal: str, events: list[dict], status: str, listed: list[str]) -> dict:
    """``{"waiting": bool, "phases": [{"id", "name", "state"}]}``; a state is done, waiting, running, pending,
    skipped (a finished run did not include the phase) or unknown."""
    states = ["unknown"] * len(NAMES)
    waiting = status == "in-progress" and gate_open(journal, events)
    done = _committed(events)
    if status in ("closed", "provisional"):
        done |= {number for number in range(1, len(NAMES) + 1) if f"P{number}" in listed}
        if done:
            states = ["done" if number in done else "skipped" for number in range(1, len(NAMES) + 1)]
    elif status == "in-progress" and events:
        last = max(done, default=0)
        states = ["done" if number <= last else "pending" for number in range(1, len(NAMES) + 1)]
        if last < len(NAMES):
            states[last] = "waiting" if waiting else "running"
    return {"waiting": waiting,
            "phases": [{"id": f"P{number}", "name": name, "state": states[number - 1]}
                       for number, name in enumerate(NAMES, 1)]}
