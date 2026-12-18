"""L1 command-line forms of the hook scripts, and config discovery."""
import os
import stat

import _config
import pytest
from factories.qa_files import RUNS, live_journal
from helpers import run_script, write

SID = "sess-1"


@pytest.mark.parametrize(("session", "code"), [(SID, 2), ("other", 0)], ids=["this-session", "other-session"])
def test_stop_gate_session_form(live_project, session, code):
    exit_code, _, err = run_script("live-stop-gate.py", ["--session", session], cwd=live_project)

    assert exit_code == code
    if code:
        assert "P5" in err


def test_stop_gate_closed_run_passes(live_project):
    write(live_project / RUNS / "r.md", live_journal(closed=True))

    assert run_script("live-stop-gate.py", ["--session", SID], cwd=live_project)[0] == 0


@pytest.mark.parametrize(("brief", "code"), [
    ("CARD-1\nSteps: open\nExpected result: 403\n", 2),
    ("CARD-1\nSteps: open\nObserve: the total\n", 0),
    (None, 4),
], ids=["expected-result-leaks", "observe-only", "missing-file"])
def test_executor_brief_form(live_project, brief, code):
    path = write(live_project / "brief.md", brief) if brief else live_project / "no.md"

    assert run_script("live-executor-guard.py", ["brief", str(path), "--session", SID], cwd=live_project)[0] == code


def test_executor_brief_without_a_file_is_a_usage_error(live_project):
    assert run_script("live-executor-guard.py", ["brief"], cwd=live_project)[0] == 64


@pytest.mark.parametrize(("message", "code"), [
    ("Playwright is unavailable, so I cannot verify this on stage.", 2),
    ("Playwright is unavailable.\nattempt: npx playwright --version → command not found", 0),
    (None, 4),
], ids=["claim-without-attempt", "claim-with-attempt", "missing-file"])
def test_blocked_claim_last_message_form(live_project, message, code):
    path = write(live_project / "message.txt", message) if message else live_project / "no"

    assert run_script("blocked-claim-gate.py", ["--check-last-message", str(path)], cwd=live_project)[0] == code


# --- config discovery ---------------------------------------------------------------------------------------

def show_config(cwd, args=(), env=None):
    return run_script("_config.py", list(args), cwd=cwd, env=env)


def test_nothing_anywhere_is_an_error_not_defaults(nested_dir):
    assert show_config(nested_dir)[0] == 3


def test_config_in_the_qa_root_of_a_parent(tmp_root, nested_dir):
    write(tmp_root / "qa-work/quality-runner.toml", '[project]\nname="inqa"\n')
    code, out, _ = show_config(nested_dir)

    assert code == 0
    assert '"name": "inqa"' in out
    assert f'"root": "{tmp_root}"' in out                 # the project root is one level above qa-work


def test_run_folder_config_beats_the_qa_root(tmp_root, nested_dir):
    write(tmp_root / "qa-work/quality-runner.toml", '[project]\nname="inqa"\n')
    write(tmp_root / "quality-runner.toml", '[project]\nname="top"\n')

    assert '"name": "top"' in show_config(nested_dir)[1]


def test_explicit_path_and_env_variable(tmp_root, nested_dir):
    write(tmp_root / "quality-runner.toml", '[project]\nname="top"\n')
    other = write(tmp_root / "x.toml", '[project]\nname="explicit"\n')

    assert '"name": "explicit"' in show_config(nested_dir, [str(other)])[1]
    assert '"name": "explicit"' in show_config(nested_dir, env={"QUALITY_RUNNER_CONFIG": str(other)})[1]
    assert show_config(nested_dir, env={"QUALITY_RUNNER_CONFIG": str(tmp_root / "gone.toml")})[0] == 3


def test_found_below_cwd(tmp_root):
    write(tmp_root / "proj/sub/quality-runner.toml", '[project]\nname="below"\n')
    code, out, _ = show_config(tmp_root)

    assert code == 0
    assert '"name": "below"' in out


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores directory permissions")
def test_unreadable_dir_below_is_skipped(tmp_root):
    # A directory without permissions below the start (root-owned folders in /tmp on Linux) must not crash the
    # downward search: is_file() raises PermissionError there.
    locked = tmp_root / "a-locked"
    locked.mkdir()
    write(tmp_root / "b-run" / "quality-runner.toml", '[project]\nname = "x"\n')
    locked.chmod(0)
    try:
        found = _config.find_config(None, str(tmp_root))
    finally:
        locked.chmod(stat.S_IRWXU)

    assert found.name == "quality-runner.toml"


def test_bad_toml_is_config_error(tmp_root):
    write(tmp_root / "quality-runner.toml", "this is = = not toml")

    assert show_config(tmp_root)[0] == 3


@pytest.mark.parametrize(("key", "value"), [("qa.runs", "w/r/"), ("qa.tags", "w/t.md")], ids=["braces", "angle-brackets"])
def test_root_placeholder_forms(key, value):
    config = _config.Config({"qa": {"root": "w", "runs": "{root}/r/", "tags": "<root>/t.md"}}, None)

    assert config.get(key) == value
