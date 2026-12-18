"""Guards: a test run never writes to (or reads config from) the real home directory."""
import os
import subprocess
import sys
import uuid
from pathlib import Path

import helpers
import pytest
from factories import events
from helpers import FAKE_HOME, REAL_HOME, run_script, write

OVERRIDES = ("QA_STOP_GATE_STATE", "QA_SKEPTIC_DIR", "QA_RUN_EVENTS_DIR", "QA_HYGIENE_STATE", "CLAUDE_PLUGIN_ROOT")


def test_home_is_a_throwaway_directory():
    child_home = subprocess.run([sys.executable, "-c", "from pathlib import Path; print(Path.home())"],
                                capture_output=True, text=True, env=dict(os.environ)).stdout.strip()

    assert os.path.realpath(REAL_HOME) != os.path.realpath(FAKE_HOME)
    assert os.path.realpath(os.path.expanduser("~")) == os.path.realpath(FAKE_HOME)
    assert os.path.realpath(child_home) == os.path.realpath(FAKE_HOME)
    assert os.environ["QUALITY_RUNNER_HOME"].startswith(FAKE_HOME)


@pytest.mark.parametrize("variable", OVERRIDES)
def test_no_override_variable_leaks_in(variable):
    assert variable not in os.environ


def test_default_state_dirs_land_in_the_fake_home_not_the_real_one(root):
    sid = "iso-" + uuid.uuid4().hex
    write(root / "qa-work/quality-runner/runs/r.md",
          f"---\nstatus: in-progress\nphases: [P5]\n---\n<!-- P5-PLAN session={sid} cards=2 -->\n")
    stop_code, _, _ = run_script("live-stop-gate.py", [], cwd=root,       # a continuation stop writes the counter
                                 stdin=events.turn_end(root, sid, continuation=True))
    record_code, _, err = run_script("run-events.py", ["hook"], cwd=root, stdin=events.session_start(root, sid))
    fake = Path(FAKE_HOME) / ".quality-runner"
    real = Path(REAL_HOME) / ".quality-runner"

    assert stop_code == 2
    assert record_code == 0, err
    assert (fake / "stop-gate" / f"{sid}.json").is_file(), list(fake.rglob("*"))
    assert (fake / "run-events" / f"{sid}.jsonl").is_file()
    assert (list(real.rglob(f"*{sid}*")) if real.is_dir() else []) == []


def test_test_session_files_in_the_real_home_are_untouched():
    # Earlier, unisolated runs left files such as sess-1.json in the real ~/.quality-runner; whatever is there must
    # not be created or modified by this run.
    assert helpers.real_state_files() == helpers.REAL_STATE_AT_START
