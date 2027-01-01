"""The runs table: its numbers are the ones ``run-events.py usage`` prints."""
import json
import subprocess
import sys

from _api import respond
from factories.qa_files import RUNS, run_journal
from helpers import REPO, write

import _config

RUN = "2026-08-06-orders-web"
SCRIPT = REPO / "skills" / "quality-runner" / "scripts" / "run" / "run-events.py"


def turn(ts, **tokens):
    return {"ts": ts, "sid": "s", "ev": "turn", "usage": {"claude-sonnet-5-6": tokens}}


def make(project, rows):
    root = project()
    write(root / RUNS / f"{RUN}.md", run_journal())
    if rows is not None:
        write(root / RUNS / f"{RUN}.events.jsonl", "".join(json.dumps(row) + "\n" for row in rows))
    return root


def test_the_numbers_are_those_of_the_command_line(project):
    root = make(project, [
        turn("2026-08-06T10:00:00Z", **{"in": 1200, "out": 340, "cw": 15000, "cr": 2_000_000}),
        {"ts": "2026-08-06T10:05:00Z", "sid": "s", "ev": "commit", "subject": "P1: map"},
        turn("2026-08-06T10:10:00Z", **{"in": 90, "out": 12000}),
    ])

    status, value = respond(_config.load(start=root), "/api/usage")
    printed = subprocess.run([sys.executable, str(SCRIPT), "usage", str(root / RUNS / f"{RUN}.md")],
                             capture_output=True, text=True, timeout=60, cwd=str(root), check=True).stdout

    assert status == 200
    run = value["runs"][0]
    assert [phase["phase"] for phase in run["phases"]] == ["P1", "after P1"]
    for name, row in [("run", run["usage"])] + [(f"phase {phase['phase']}", phase) for phase in run["phases"]]:
        parts = " \u00b7 ".join(f"{label} {count}" for label, count in zip(value["columns"], row["counts"], strict=True))
        assert f"{name:<16} {row['total']} ({parts})" in printed


def test_a_run_without_an_event_file(project):
    value = respond(_config.load(start=make(project, None)), "/api/usage")[1]

    assert (value["runs"][0]["usage"], value["runs"][0]["note"]) == (None, "no event file")


def test_a_damaged_event_file_does_not_break_the_table(project):
    status, value = respond(_config.load(start=make(project, [{"nothing": "here"}])), "/api/usage")

    assert status == 200
    assert value["runs"][0]["note"] == "the event file cannot be read"
