"""live-stop-gate.py: a session may not stop in the middle of its own live Phase 5 (or of a configured zone run)."""
import json

import pytest
from factories.qa_files import front_matter, marker, phase5_journal, zone_run
from fixtures.stop_gate import SESSION as SID
from helpers import run_script, write

SCRIPT = "live-stop-gate.py"
PLAN = marker("P5", "PLAN", SID, cards=3)


def card(number, session=SID):
    return marker("P5", "CARD", session, n=number)


def test_help():
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert code == 0
    assert "exit codes" in out


def test_open_phase_blocks_with_reminder(stop_gate):
    stop_gate.put(phase5_journal([PLAN, card(1)]))
    code, out, err = stop_gate.stop()

    assert code == 2
    assert "Reminder 1 of 3" in err
    assert "left: 2, 3" in err
    assert json.loads(out)["status"] == "violation"


def test_three_reminders_then_released_with_reason(stop_gate):
    stop_gate.put(phase5_journal([PLAN, card(1)]))
    reminders = [stop_gate.stop(continuation)[0] for continuation in (False, True, True)]
    code, out, err = stop_gate.stop(True)
    result = json.loads(out)

    assert reminders == [2, 2, 2]
    assert code == 0
    assert result["status"] == "released"
    assert "not finished" in result["reason"]
    assert "not finished" in err
    assert stop_gate.stop()[0] == 2                          # a new turn starts a new chain


def test_output_names_the_journal_path_not_an_object(stop_gate):
    stop_gate.put(phase5_journal([PLAN, card(1)]))
    code, out, _ = stop_gate.stop()
    stop_gate.stop(True)
    stop_gate.stop(True)
    released_code, released, _ = stop_gate.stop(True)

    assert code == 2
    assert json.loads(out)["journals"] == [str(stop_gate.journal)]
    assert released_code == 0
    assert json.loads(released)["journals"] == [str(stop_gate.journal)]
    assert "object at 0x" not in released


def test_reminder_states_the_closed_vs_aborted_rule(stop_gate):
    stop_gate.put(phase5_journal([PLAN, card(1)]))
    _, _, err = stop_gate.stop()

    assert "complete: every card reported" in err
    assert "human: ..." in err


def test_progress_between_reminders_restarts_the_chain(stop_gate):
    stop_gate.put(phase5_journal([PLAN, card(1)]))
    stop_gate.stop()
    stop_gate.stop(True)
    stop_gate.put(phase5_journal([PLAN, card(1), card(2)]))
    code, _, err = stop_gate.stop(True)

    assert code == 2
    assert "Reminder 1 of 3" in err


@pytest.mark.parametrize("markers", [
    [PLAN, card(1), marker("P5", "ABORTED", SID, reason='"package boundary"')],
    [PLAN, card(1), marker("P5", "CLOSED", SID)],
    [PLAN, card(1), card(2), card(3)],
], ids=["aborted", "closed", "complete"])
def test_aborted_closed_and_complete_runs_pass(stop_gate, markers):
    stop_gate.put(phase5_journal(markers))

    assert stop_gate.stop()[0] == 0


def test_status_not_in_progress_passes(stop_gate):
    stop_gate.put(phase5_journal([PLAN, card(1)], status="closed"))

    assert stop_gate.stop()[0] == 0


def test_foreign_session_passes(stop_gate):
    stop_gate.put(phase5_journal([PLAN, card(1)]))

    assert stop_gate.stop(session_id="other")[0] == 0


def test_step3_gate_without_a_marker_of_mine_passes(stop_gate):
    stop_gate.put(front_matter(status="in-progress", phases="[P5]") + "\nCARD-1 done\n")

    assert stop_gate.stop()[0] == 0


def test_no_plan_marker_but_own_marker_blocks(stop_gate):
    stop_gate.put(phase5_journal([card(1)]))
    code, _, err = stop_gate.stop()

    assert code == 2
    assert "no `P5-PLAN` marker" in err


def test_no_journals_passes_and_reports_it(stop_gate):
    code, out, _ = stop_gate.stop()

    assert code == 0
    assert json.loads(out)["open_runs"] == 0


# --- [[guards.stop_gate_zones]]: the project's own multi-unit runs are guarded like Phase 5 -------------------

@pytest.mark.parametrize("fragment", ["cells per the plan: 3 | reported: 1 | left: 2, 3", "<!-- REG-CLOSED session=<id> -->",
                                      "skills/regression: stop conditions", "The REG run is NOT FINISHED"])
def test_zone_run_blocks_with_its_own_vocabulary(zone_gate, fragment):
    zone_gate.put(zone_run([marker("REG", "PLAN", SID, units=3), marker("REG", "UNIT", SID, n=1)]), zone_gate.regression_run)
    code, _, err = zone_gate.stop()

    assert code == 2, err
    assert fragment in err
    assert "Phase 5" not in err


@pytest.mark.parametrize(("markers", "status"), [
    ([marker("VER", "PLAN", SID, units=2), marker("VER", "CLOSED", SID)], "in-progress"),
    ([marker("VER", "PLAN", "other-session", units=2)], "in-progress"),
    ([marker("VER", "PLAN", SID, units=2)], "closed"),
], ids=["closed", "foreign", "not-live"])
def test_closed_foreign_and_not_live_pass(zone_gate, markers, status):
    zone_gate.put(zone_run(markers, status=status), zone_gate.verify_run)

    assert zone_gate.stop()[0] == 0


def test_a_live_zone_run_owned_by_this_session_blocks(zone_gate):
    zone_gate.put(zone_run([marker("VER", "PLAN", SID, units=2)]), zone_gate.verify_run)

    assert zone_gate.stop()[0] == 2


def test_only_files_matching_the_zone_glob_count(zone_gate):
    write(zone_gate.regression_run.parent / "other.txt", "x")                               # glob `*.md` only
    write(zone_gate.root / "qa-work/verification-flow/notes.md", zone_run([marker("VER", "PLAN", SID, units=2)]))
    zone_gate.put(zone_run([], status="closed"), zone_gate.verify_run)

    assert zone_gate.stop()[0] == 0                          # `notes.md` does not match verify-run-*.md


def test_one_counter_for_all_zones_and_release(zone_gate):
    zone_gate.put(zone_run([marker("REG", "PLAN", SID, units=3)]), zone_gate.regression_run)
    zone_gate.put(zone_run([marker("VER", "PLAN", SID, units=2)]), zone_gate.verify_run)
    code, _, first = zone_gate.stop()
    reminders = [zone_gate.stop(True)[0] for _ in range(2)]
    released_code, out, err = zone_gate.stop(True)

    assert code == 2
    assert "2 | reported: 0" in first
    assert "3 | reported: 0" in first
    assert reminders == [2, 2]
    assert released_code == 0
    assert json.loads(out)["status"] == "released"
    assert "cells left" in err
    assert "tickets left" in err


def test_bad_zone_config_is_exit_3(project, tmp_path):
    root = project('[[guards.stop_gate_zones]]\ndir = "x"\n')                               # no prefix
    code, _, err = run_script(SCRIPT, stdin={"kind": "turn.end", "session_id": SID, "cwd": str(root)}, cwd=root,
                              env={"QA_STOP_GATE_STATE": str(tmp_path / "state")})

    assert code == 3
    assert "stop_gate_zones[1]" in err


# --- input errors --------------------------------------------------------------------------------------------

def test_missing_config_is_exit_3(bare_dir):
    assert run_script(SCRIPT, stdin={"kind": "turn.end", "session_id": SID, "cwd": str(bare_dir.resolve())}, cwd=bare_dir)[0] == 3


@pytest.mark.parametrize("stdin", [
    lambda root: "", lambda root: "nope", lambda root: {"kind": "turn.end", "cwd": str(root)},
    lambda root: {"kind": "prompt", "session_id": "x"},
], ids=["empty", "not-json", "no-session-id", "wrong-kind"])
def test_bad_events_are_exit_4(root, stdin):
    assert run_script(SCRIPT, stdin=stdin(root), cwd=root)[0] == 4


def test_usage_error_is_64():
    assert run_script(SCRIPT, ["--bogus"])[0] == 64
