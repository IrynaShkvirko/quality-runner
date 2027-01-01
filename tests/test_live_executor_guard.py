"""live-executor-guard.py: while Phase 5 runs, only the live verifier drives the device, and its brief and reads stay
blind to expected results."""
import json

import pytest
from factories import events
from factories.qa_files import p5_aborted, p5_card, p5_closed, p5_dispatcher, p5_plan
from helpers import data_text, run_script

SID, OTHER = "sess-aaaa-1111", "sess-bbbb-2222"
PLAN = p5_plan(SID)
CARD1 = p5_card(SID, 1)
CLEAN = data_text("live-executor-guard/clean-brief.txt")


def tool(root, name, kind, tool_input=None, actor="main", session_id=SID):
    return events.tool_before(root, name, kind, tool_input, actor=actor, session_id=session_id)


def spawn(root, prompt, role="live-verifier"):
    return tool(root, "Agent", "spawn", {"role": role, "prompt": prompt})


def read(root, path, actor="live-verifier"):
    return tool(root, "Read", "read", {"path": str(path)}, actor=actor)


def test_main_session_denied_in_window(executor_project):
    executor_project.put(PLAN)

    assert executor_project.decide(tool(executor_project.root, "mcp__playwright__navigate", "mcp", {"url": "https://x.test"})) == 2


@pytest.mark.parametrize(("actor", "code"), [("live-verifier", 0), ("Explore", 2)])
def test_executor_allowed_other_actor_denied(executor_project, actor, code):
    executor_project.put(PLAN)

    assert executor_project.decide(tool(executor_project.root, "mcp__playwright__navigate", "mcp", actor=actor)) == code


@pytest.mark.parametrize(("body", "status", "session"), [
    ("CARD-1 done\n", "in-progress", SID),
    (PLAN + CARD1 + p5_closed(SID), "in-progress", SID),
    (PLAN + p5_aborted(SID), "in-progress", SID),
    (PLAN, "done", SID),
    (PLAN, "in-progress", OTHER),
], ids=["no-plan", "closed", "aborted", "run-done", "other-session"])
def test_outside_window_silent(executor_project, body, status, session):
    executor_project.put(body, status)

    assert executor_project.decide(tool(executor_project.root, "mcp__playwright__x", "mcp", session_id=session)) == 0


@pytest.mark.parametrize(("journal_tail", "code"), [
    (p5_dispatcher(SID, 1, "human: connect -> browser"), 0),
    (p5_dispatcher(SID, 1, "unstable: three different results"), 0),
    (p5_dispatcher(SID, 1, "more convenient myself"), 2),
    (p5_dispatcher(SID, 1, "human: x") + CARD1, 2),           # the next CARD marker closes the exception
], ids=["human-reason", "unstable-reason", "no-accepted-reason", "closed-by-next-card"])
def test_dispatcher_exception(executor_project, journal_tail, code):
    executor_project.put(PLAN + journal_tail)

    assert executor_project.decide(tool(executor_project.root, "mcp__playwright__x", "mcp")) == code


@pytest.mark.parametrize(("command", "code"), [
    ("adb shell input tap 10 20", 2), ("~/.maestro/bin/maestro test x.yaml", 2), ("xcrun simctl boot x", 2),
    ("./qa/stand.sh install", 2), ("wrapper.sh admin --browser", 2), ("wrapper.sh admin", 0),
    ("cat flows/login.yaml", 0), ("git status", 0),
])
def test_shell_device_commands(executor_project, command, code):
    executor_project.put(PLAN)

    assert executor_project.decide(events.shell(executor_project.root, command, session_id=SID)) == code


def test_the_live_verifier_may_run_device_commands(executor_project):
    executor_project.put(PLAN)

    assert executor_project.decide(events.shell(executor_project.root, "adb exec-out screencap -p", actor="live-verifier",
                                                session_id=SID)) == 0


@pytest.mark.parametrize("prompt", [
    CLEAN + "\nCheck BUG-3.", CLEAN + "\nExpected result: 403", "Covers: TC-2.1\n" + CLEAN,
    CLEAN + "\n**Expected outcome:** 403", CLEAN + "\n- Forecast: fails", CLEAN + "\n(static-fail in P4)",
    CLEAN + "\nqa-work/test-cases/orders/x.md",
], ids=["bug-id", "expected-result", "case-id", "expected-outcome", "forecast", "static-verdict", "case-file-path"])
def test_brief_with_an_expectation_is_refused(executor_project, prompt):
    executor_project.put(PLAN)

    assert executor_project.decide(spawn(executor_project.root, prompt)) == 2


@pytest.mark.parametrize(("prompt", "role", "in_window", "code"), [
    (CLEAN, "live-verifier", True, 0),
    ("BUG-3", "Explore", True, 0),
    ("BUG-3", "live-verifier", False, 0),                  # outside the window
], ids=["clean-brief", "other-role", "outside-window"])
def test_brief_allowed(executor_project, prompt, role, in_window, code):
    executor_project.put(PLAN if in_window else "")

    assert executor_project.decide(spawn(executor_project.root, prompt, role)) == code


@pytest.mark.parametrize(("path", "actor", "code"), [
    ("qa-work/test-cases/o/f-v1.md", "live-verifier", 2),
    ("qa-work/test-plans/o/f.md", "live-verifier", 2),
    ("qa-work/feature-notes/o/x.md", "live-verifier", 2),
    ("qa-work/quality-runner/runs/2026-10-26-demo-web.md", "live-verifier", 2),
    ("skills/x/references/5-executor-standard.md", "live-verifier", 0),
    ("qa-work/quality-runner/runs/evidence/x/1.png", "live-verifier", 0),
    ("qa-work/test-cases/o/x.md", "main", 0),
], ids=["case-file", "test-plan", "feature-note", "run-journal", "executor-standard", "evidence", "main-session"])
def test_read_blindness(executor_project, path, actor, code):
    executor_project.put(PLAN)

    assert executor_project.decide(read(executor_project.root, f"{executor_project.root}/{path}", actor)) == code


def test_shell_read_of_a_case_file_is_blind_too(executor_project):
    executor_project.put(PLAN)

    assert executor_project.decide(events.shell(executor_project.root, "cd qa-work && cat test-cases/o/x.md",
                                                actor="live-verifier", session_id=SID)) == 2


def test_missing_config_is_error_not_pass(bare_dir):
    code, _, err = run_script("live-executor-guard.py", ["hook"], cwd=bare_dir,
                              stdin=events.shell(bare_dir, "adb x", session_id=SID))

    assert code == 3
    assert "quality-runner.toml" in err


@pytest.mark.parametrize("stdin", ["not json", "", {"kind": "turn.end"}], ids=["not-json", "empty", "wrong-kind"])
def test_bad_input_is_error(executor_project, stdin):
    assert executor_project.decide(stdin) == 4


def test_help_and_usage():
    code, out, _ = run_script("live-executor-guard.py", ["--help"])

    assert code == 0
    assert "exit codes" in out
    assert run_script("live-executor-guard.py", ["nope"])[0] == 64


def test_stdout_is_json(executor_project):
    executor_project.put(PLAN)
    code, out, _ = executor_project.ask(tool(executor_project.root, "mcp__playwright__x", "mcp"))

    assert (code, json.loads(out)["status"]) == (2, "violation")
