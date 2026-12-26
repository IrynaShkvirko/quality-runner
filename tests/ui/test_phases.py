"""The state of each of a run's six phases."""
import pytest
from _phases import gate_open, timeline


def row(name, ts, **fields):
    return {"ev": name, "ts": ts, "sid": "s", **fields}


def states(journal="", events=(), status="in-progress", listed=()):
    return [phase["state"] for phase in timeline(journal, list(events), status, list(listed))["phases"]]


def test_a_finished_run():
    assert states(status="closed", listed=["P1", "P2"]) == ["done", "done"] + ["skipped"] * 4
    assert states(status="closed") == ["unknown"] * 6


def test_a_running_run_goes_by_its_commits():
    events = [row("commit", "1", subject="P1: map"), row("commit", "2", subject="P2\u2192P3: rules")]

    assert states(events=events, listed=["P1", "P5"]) == ["done", "done", "running"] + ["pending"] * 3


def test_a_commit_of_a_range_closes_all_of_it():
    assert states(events=[row("commit", "1", subject="P3+P4: cases")])[:5] == ["done"] * 4 + ["running"]


def test_a_waiting_gate():
    result = timeline("<!-- GATE-OPEN session=a -->", [row("commit", "1", subject="P1: map")], "in-progress", [])

    assert result["waiting"] is True
    assert [phase["state"] for phase in result["phases"]][:2] == ["done", "waiting"]


def test_without_an_event_file_nothing_is_guessed():
    result = timeline("<!-- GATE-OPEN session=a -->", [], "in-progress", ["P1"])

    assert result["waiting"] is True
    assert {phase["state"] for phase in result["phases"]} == {"unknown"}


@pytest.mark.parametrize("journal, events, open_", [
    ("", [], False),
    ("<!-- GATE-OPEN session=a -->\n<!-- GATE-CLOSED session=a -->", [], False),
    ("", [row("turn", "1", gate_form=True)], True),
    ("", [row("turn", "1", gate_form=True), row("prompt", "2", kind="human")], False),
    ("", [row("turn", "1", gate_form=True), row("prompt", "2", kind="system")], True),
    ("", [row("gate", "1", via="ask", answer="yes")], False),
    ("", [row("gate", "1", via="ask")], True),
])
def test_when_a_gate_is_open(journal, events, open_):
    assert gate_open(journal, events) is open_
