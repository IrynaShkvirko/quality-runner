"""The sessions of a run started from the web app, one row each: the phase, how it ended, its model, time and cost,
and the skills and subagents it used. A phase is a session, and so is what an answer resumes. The rows are part of the
run's state, so they are saved and shown again with it. Only labels are kept, as for the steps.
"""
from __future__ import annotations

import time

MAX_SESSIONS = 50
MAX_CALLS = 40
KINDS = {"Skill": "skill", "Agent": "agent", "Task": "agent"}


def begin(sessions: list[dict], phase: str, session: str) -> None:
    sessions.append({"session": session, "phase": phase, "state": "running", "model": "", "started": time.time(),
                     "ended": None, "cost_usd": 0.0, "calls": []})
    del sessions[:-MAX_SESSIONS]


def call(sessions: list[dict], call_id: str, tool: str, label: str) -> None:
    """Note a tool call of the running session when it is a skill or a subagent."""
    if not sessions or tool not in KINDS or len(sessions[-1]["calls"]) >= MAX_CALLS:
        return
    sessions[-1]["calls"].append({"id": call_id, "kind": KINDS[tool], "label": label, "state": "running",
                                  "started": time.time(), "ended": None, "tokens": None})


def result(sessions: list[dict], call_id: str, failed: bool) -> None:
    for row in sessions[-1]["calls"] if sessions else []:
        if row["id"] == call_id:
            row.update(state="failed" if failed else "done", ended=time.time())


def end(sessions: list[dict], state: str, model: str, cost: float, events: list[dict], phase: str) -> None:
    """Close the running session. ``events`` are the run's recorded rows, which hold what each subagent spent;
    ``phase`` is the one it committed, '' when it committed none."""
    if not sessions or sessions[-1]["state"] != "running":
        return
    row = sessions[-1]
    row.update(state=state, model=model, cost_usd=cost, ended=time.time(), phase=phase or row["phase"])
    for found in row["calls"]:
        if found["state"] == "running":
            found.update(state="interrupted", ended=time.time())
    spent = [event for event in events if event.get("ev") == "agent" and event.get("sid") == row["session"]]
    for found in row["calls"]:
        if found["kind"] != "agent" or found["tokens"] is not None:
            continue
        for index, event in enumerate(spent):
            # The label is "type: description", cut to a short length.
            desc = " ".join(str(event.get("desc") or "").split())
            if desc and found["label"].rstrip("…").split(": ", 1)[-1][:20] == desc[:20]:
                found["tokens"] = spent.pop(index).get("tokens")
                break


def interrupted(sessions: list[dict]) -> None:
    """After a restart nothing of them still runs; how long it ran is not known."""
    for row in sessions:
        if row["state"] == "running":
            row["state"] = "stopped"
        for found in row["calls"]:
            if found["state"] == "running":
                found["state"] = "interrupted"


def copy(sessions: list[dict]) -> list[dict]:
    return [{**row, "calls": [dict(found) for found in row["calls"]]} for row in sessions]
