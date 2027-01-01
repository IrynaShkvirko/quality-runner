"""normalize.py: payload -> event mapping, and the run/answer round trip against the real gate scripts."""
import json

import normalize
import pytest
from factories.journal import row, write_rows
from factories.qa_files import p5_closed, p5_plan
from factories.transcripts import write_jsonl
from helpers import REPO

SID = "sess-1"
PLAN = p5_plan(SID, 2)


def event_of(payload, **kwargs):
    return normalize.to_event({"session_id": SID, "cwd": "/w", "_branch": "main", "_host": "h", **payload},
                              ts="2026-10-26T10:00:00Z", **kwargs)


def tool_of(name, tool_input, **extra):
    return event_of({"hook_event_name": "PreToolUse", "tool_name": name, "tool_input": tool_input, **extra})["tool"]


def hook_answer(out):
    return json.loads(out)["hookSpecificOutput"]


# --- mapping -------------------------------------------------------------------------------------------------

def test_session_start():
    event = event_of({"hook_event_name": "SessionStart", "source": "resume"})

    assert (event["kind"], event["actor"], event["data"]) == ("session.start", "main", {"source": "resume", "host": "h", "branch": "main"})


def test_prompt_and_session_end():
    prompt = event_of({"hook_event_name": "UserPromptSubmit", "prompt": "hello"})
    end = event_of({"hook_event_name": "SessionEnd", "reason": "clear"})

    assert (prompt["kind"], prompt["text"]) == ("prompt", "hello")
    assert (end["kind"], end["data"]["reason"]) == ("session.end", "clear")


def test_stop_maps_continuation_and_text():
    event = event_of({"hook_event_name": "Stop", "last_assistant_message": "done", "stop_hook_active": True,
                      "transcript_path": "/t.jsonl"})

    assert (event["kind"], event["text"], event["continuation"], event["transcript_path"]) == ("turn.end", "done", True, "/t.jsonl")
    assert not event_of({"hook_event_name": "Stop"})["continuation"]


def test_subagents():
    start = event_of({"hook_event_name": "SubagentStart", "agent_id": "a1", "agent_type": "quality-runner:live-verifier"})
    end = event_of({"hook_event_name": "SubagentStop", "agent_id": "a1", "agent_type": "Explore"})

    assert (start["kind"], start["actor"], start["actor_id"]) == ("actor.start", "live-verifier", "a1")
    assert (end["kind"], end["actor"]) == ("actor.end", "Explore")


@pytest.mark.parametrize("event_name", ["SubagentStart", "SubagentStop"])
def test_a_sub_agent_without_a_type_is_no_event(event_name):
    assert event_of({"hook_event_name": event_name, "agent_id": "a1"}) is None          # the compaction agent


@pytest.mark.parametrize(("name", "tool_input", "expected"), [
    ("Read", {"file_path": "/a"}, {"input": {"path": "/a"}}),
    ("Read", {"file_path": "/a", "limit": 5}, {"input": {"path": "/a", "limit": 5}}),
    ("Write", {"file_path": "/a", "content": "x"}, {"kind": "write", "input": {"path": "/a", "content": "x"}}),
    ("Bash", {"command": "ls"}, {"kind": "shell"}),
    ("WebFetch", {"url": "https://x"}, {"input": {"url": "https://x"}}),
    ("mcp__srv__do", {"a": 1}, {"kind": "mcp"}),
    ("mcp__app__wrap_up", {"recap": "x"}, {"kind": "mcp"}),              # no ask -> not a gate
    ("Skill", {"skill": "s"}, {"kind": "other"}),
], ids=["read", "read-with-limit", "write", "bash", "web-fetch", "mcp", "mcp-without-ask", "skill"])
def test_tool_kinds(name, tool_input, expected):
    tool = tool_of(name, tool_input)

    assert {key: tool[key] for key in expected} == expected


@pytest.mark.parametrize(("name", "tool_input", "fields"), [
    ("Edit", {"file_path": "/a", "old_string": "o", "new_string": "n"}, ("edit", {"content": "n", "old": "o"})),
    ("MultiEdit", {"file_path": "/a", "edits": [{"old_string": "a", "new_string": "1"}, {"old_string": "b", "new_string": "2"}]},
     ("edit", {"content": "12"})),
    ("Grep", {"pattern": "p", "path": "d"}, ("search", {"content": True})),
    ("Glob", {"pattern": "*.md"}, ("search", {"content": False})),
    ("Agent", {"subagent_type": "quality-runner:live-verifier", "prompt": "p", "description": "d", "model": "sonnet"},
     ("spawn", {"role": "quality-runner:live-verifier", "model": "sonnet"})),
    ("Task", {"prompt": "p"}, ("spawn", {"role": "general-purpose"})),
    ("AskUserQuestion", {"questions": [{"question": "Q1?", "options": [{"label": "a"}, {"label": "b"}]}]},
     ("ask_human", {"question": "Q1?", "options": ["a", "b"]})),
    ("mcp__app__wrap_up", {"ask": "OK?", "actions": [{"label": "Yes"}]}, ("gate", {"ask": "OK?"})),
], ids=["edit", "multi-edit", "grep", "glob", "agent", "task", "ask-user-question", "gate"])
def test_tool_kinds_and_inputs(name, tool_input, fields):
    kind, inputs = fields
    tool = tool_of(name, tool_input)

    assert (tool["kind"], {key: tool["input"][key] for key in inputs}) == (kind, inputs)


def test_post_agent_event():
    response = {"agentId": "a9", "resolvedModel": "m", "isAsync": False, "totalTokens": 10, "totalToolUseCount": 3,
                "totalDurationMs": 50}
    event = event_of({"hook_event_name": "PostToolUse", "tool_name": "Agent", "tool_input": {"subagent_type": "x"},
                      "tool_response": response, "duration_ms": 7})

    assert event["kind"] == "tool.after"
    assert event["tool"]["output"] == {"agent_id": "a9", "model": "m", "background": False, "tokens": 10, "calls": 3, "ms": 50}
    assert event["data"] == {"duration_ms": 7}


def test_post_question_carries_the_answers():
    event = event_of({"hook_event_name": "PostToolUse", "tool_name": "AskUserQuestion",
                      "tool_input": {"questions": [{"question": "Q?"}]}, "tool_response": {"answers": {"Q?": "yes"}}})

    assert event["tool"]["input"]["answers"] == {"Q?": "yes"}


def test_post_failure():
    event = event_of({"hook_event_name": "PostToolUseFailure", "tool_name": "Bash", "tool_input": {"command": "false"},
                      "error": "exit 1"})

    assert (event["kind"], event["tool"]["error"]) == ("tool.failed", "exit 1")


@pytest.mark.parametrize(("extra", "actor"), [
    ({"agent_id": "a1", "agent_type": "rules-skeptic"}, ("rules-skeptic", "a1")),
    ({"agent_id": "a1"}, ("subagent", "a1")),
], ids=["typed", "untyped"])
def test_actor_inside_subagent(extra, actor):
    event = event_of({"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": "/a"}, **extra})

    assert (event["actor"], event.get("actor_id")) == actor


def test_compact_and_unknown():
    event = event_of({"hook_event_name": "PostCompact", "_compact": {"trigger": "auto", "preTokens": 9, "postTokens": 3}})

    assert (event["kind"], event["data"]) == ("compact", {"trigger": "auto", "pre": 9, "post": 3})
    assert event_of({"hook_event_name": "Notification"}) is None


# --- the round trip ------------------------------------------------------------------------------------------

def test_no_config_is_silent_zero_and_does_not_run_the_script(adapter_project, bare_dir):
    payload = {**adapter_project.pre("Bash", {"command": "ls"}), "cwd": str(bare_dir)}

    assert adapter_project.run(["run", "no-such-script.py", "hook"], payload, cwd=bare_dir) == (0, "", "")


def test_config_present_script_missing_is_loud(adapter_project):
    code, _, err = adapter_project.run(["run", "no-such-script.py", "hook"], adapter_project.pre("Bash", {"command": "ls"}))

    assert code == 1
    assert "no-such-script.py" in err
    assert "does not exist" in err


def test_explicit_env_config_that_is_missing_is_loud(adapter_project, bare_dir):
    code, _, err = adapter_project.run(["run", "live-executor-guard.py", "hook"],
                                       {**adapter_project.pre("Bash", {"command": "ls"}), "cwd": str(bare_dir)}, cwd=bare_dir,
                                       env={"QUALITY_RUNNER_CONFIG": str(bare_dir / "gone.toml")})

    assert code == 1
    assert "config" in err.lower()


def test_pretooluse_deny(adapter_project):
    adapter_project.put_journal(PLAN)
    code, out, _ = adapter_project.run(["run", "live-executor-guard.py", "hook"],
                                       adapter_project.pre("Bash", {"command": "adb shell input tap 1 2"}))
    answer = hook_answer(out)

    assert code == 0
    assert (answer["hookEventName"], answer["permissionDecision"]) == ("PreToolUse", "deny")
    assert "live-verifier" in answer["permissionDecisionReason"]


@pytest.mark.parametrize(("command", "agent"), [("adb shell input tap 1 2", True), ("ls", False)], ids=["the-executor", "a-plain-call"])
def test_pretooluse_allow_is_silent(adapter_project, command, agent):
    adapter_project.put_journal(PLAN)
    extra = {"agent_id": "a1", "agent_type": "quality-runner:live-verifier"} if agent else {}

    assert adapter_project.run(["run", "live-executor-guard.py", "hook"], adapter_project.pre("Bash", {"command": command}, **extra))[:2] == (0, "")


def test_stop_gate_blocks_with_exit_2_and_reason_on_stderr(adapter_project):
    adapter_project.put_journal(PLAN)
    code, _, err = adapter_project.run(["run", "live-stop-gate.py"], adapter_project.hook("Stop", last_assistant_message="report"))

    assert code == 2
    assert "P5" in err


def test_stop_gate_passes_a_closed_phase(adapter_project):
    adapter_project.put_journal(PLAN + p5_closed(SID))

    assert adapter_project.run(["run", "live-stop-gate.py"], adapter_project.hook("Stop", last_assistant_message="report"))[:2] == (0, "")


def test_released_stop_becomes_system_message(adapter_project):
    adapter_project.put_journal(PLAN)
    stop = adapter_project.hook("Stop", stop_hook_active=True)
    answers = [adapter_project.run(["run", "live-stop-gate.py"], stop) for _ in range(4)]

    assert [answer[0] for answer in answers[:3]] == [2, 2, 2]
    assert answers[3][0] == 0
    assert "systemMessage" in json.loads(answers[3][1])


def test_script_errors_are_loud_not_blocking(adapter_project):
    code, _, err = adapter_project.run(["run", "blocked-claim-gate.py", "--check-last-message", str(adapter_project.tmp / "none")],
                                       adapter_project.pre("Bash", {"command": "ls"}))

    assert code == 1
    assert "exit code 4" in err


def test_subagent_only_skips_main_session(adapter_project):
    # skeptic-guard would answer exit 4 (no event of its kind) if it ran; skipped -> silent 0
    answer = adapter_project.run(["run", "--subagent-only", "skeptic-guard.py", "hook"], adapter_project.pre("Read", {"file_path": "x"}))

    assert answer[:2] == (0, "")


def test_run_events_records_through_the_adapter(adapter_project):
    code, out, err = adapter_project.run(["run", "run-events.py", "hook"], adapter_project.hook("SessionStart", source="startup"))
    rows = adapter_project.buffered_rows()

    assert (code, out) == (0, ""), err
    assert (rows[0]["ev"], rows[0]["source"]) == ("session", "startup")


def test_a_write_of_the_event_file_is_denied_through_the_adapter(adapter_project):
    write_call = adapter_project.pre("Write", {"file_path": str(adapter_project.root / "qa-work/quality-runner/runs/r.events.jsonl"),
                                               "content": "x"})
    code, out, _ = adapter_project.run(["run", "run-events.py", "hook"], write_call)

    assert code == 0
    assert hook_answer(out)["permissionDecision"] == "deny"


def test_scan_adds_peak_context_and_compaction_events(adapter_project):
    transcript = write_jsonl(adapter_project.tmp / "t.jsonl", [
        {"type": "assistant", "message": {"usage": {"input_tokens": 100, "cache_read_input_tokens": 900}}},
        {"type": "system", "subtype": "compact_boundary", "uuid": "u1", "timestamp": "2026-10-26T10:00:00Z",
         "compactMetadata": {"trigger": "auto", "preTokens": 5000, "postTokens": 800}},
        {"type": "assistant", "message": {"usage": {"input_tokens": 50, "cache_read_input_tokens": 200}}}])
    stop = adapter_project.hook("Stop", last_assistant_message="ok", transcript_path=str(transcript))
    code, _, err = adapter_project.run(["run", "--scan", "run-events.py", "hook"], stop)
    rows = adapter_project.buffered_rows()
    adapter_project.run(["run", "--scan", "run-events.py", "hook"], stop)        # the offset advanced: nothing twice

    assert code == 0, err
    assert [record["ev"] for record in rows] == ["compact", "turn"]
    assert (rows[0]["pre"], rows[0]["post"]) == (5000, 800)
    assert rows[1]["ctx"] == 1000
    assert [record["ev"] for record in adapter_project.buffered_rows()] == ["compact", "turn", "turn"]


@pytest.mark.parametrize(("args", "payload", "code"), [
    (["run", "x.py"], "not json", 1), (["run"], {}, 64), (["bogus"], {}, 64),
], ids=["not-json", "run-without-a-script", "unknown-command"])
def test_bad_stdin_and_usage(adapter_project, args, payload, code):
    assert adapter_project.run(args, payload)[0] == code


def test_help(adapter_project):
    code, out, _ = adapter_project.run(["--help"], "")

    assert code == 0
    assert "Exit codes" in out


@pytest.mark.parametrize("source", ["startup", "compact"])
def test_session_id_is_printed_into_context(adapter_project, source):
    code, out, err = adapter_project.run(["session-id"], adapter_project.hook("SessionStart", source=source))

    assert code == 0, err
    assert f"session id: {SID}" in out                     # after a compaction the id is repeated (the context lost it)
    assert "P5-PLAN" in out


@pytest.mark.parametrize(("source", "reminded"), [("compact", True), ("startup", False), ("resume", False)])
def test_session_start_after_a_compaction_names_the_run(adapter_project, source, reminded):
    adapter_project.put_journal("")
    write_rows(adapter_project.journal.with_suffix(".events.jsonl"),
               [row("commit", "2026-11-01T10:00:00Z", sid=SID, subject="P2: rules")])
    code, out, err = adapter_project.run(["session-id"], adapter_project.hook("SessionStart", source=source))

    assert code == 0, err
    assert f"session id: {SID}" in out
    assert ("Run: r.md · gates: every-phase · last phase committed: P2" in out) is reminded


def test_a_broken_reminder_still_prints_the_id(adapter_project):
    (adapter_project.root / "quality-runner.toml").write_text("not = [valid")
    code, out, err = adapter_project.run(["session-id"], adapter_project.hook("SessionStart", source="compact"))

    assert code == 0, err
    assert f"session id: {SID}" in out


def test_session_id_silent_for_a_sub_agent_and_outside_a_project(adapter_project):
    start = adapter_project.hook("SessionStart", source="startup")
    elsewhere = adapter_project.tmp / "elsewhere"
    elsewhere.mkdir()

    assert adapter_project.run(["session-id"], {**start, "agent_id": "a1"})[:2] == (0, "")
    assert adapter_project.run(["session-id"], {**start, "cwd": str(elsewhere)}, cwd=elsewhere)[:2] == (0, "")
    assert adapter_project.run(["session-id"], "not json")[0] == 1


def test_pre_outside_project_is_silent(adapter_project, bare_dir):
    payload = {**adapter_project.pre("Bash", {"command": "ls"}), "cwd": str(bare_dir)}

    assert adapter_project.run(["pre"], payload, cwd=bare_dir) == (0, "", "")


@pytest.mark.parametrize(("tool", "tool_input"), [
    ("Bash", lambda root: {"command": "ls"}),
    ("Read", lambda root: {"file_path": str(root / "quality-runner.toml")}),
    ("Write", lambda root: {"file_path": str(root / "x.md"), "content": "x"}),
    ("Glob", lambda root: {"pattern": "*"}),
])
def test_pre_allows_a_plain_call_with_every_gate_quiet(adapter_project, tool, tool_input):
    assert adapter_project.run(["pre"], adapter_project.pre(tool, tool_input(adapter_project.root))) == (0, "", "")


def test_pre_denies_when_the_security_guard_breaks(adapter_project):
    config = adapter_project.root / "quality-runner.toml"
    config.write_text(config.read_text() + '\n[security]\ncommand_allow = ["("]\n')          # a regex that does not compile
    code, out, _ = adapter_project.run(["pre"], adapter_project.pre("Bash", {"command": "ls"}))
    answer = hook_answer(out)

    assert code == 0
    assert answer["permissionDecision"] == "deny"
    assert "security guard could not check" in answer["permissionDecisionReason"]


def test_pre_runs_every_gate_and_joins_the_denials(adapter_project):
    adapter_project.put_journal(PLAN)
    command = "adb shell input tap 1 2 && echo x >> qa-work/quality-runner/runs/r.events.jsonl"
    code, out, err = adapter_project.run(["pre"], adapter_project.pre("Bash", {"command": command}))
    answer = hook_answer(out)

    assert (code, err) == (0, "")
    assert (answer["hookEventName"], answer["permissionDecision"]) == ("PreToolUse", "deny")
    assert "live-verifier" in answer["permissionDecisionReason"]          # live-executor-guard.py
    assert "run event file" in answer["permissionDecisionReason"]         # run-events.py
    assert "\n\n" in answer["permissionDecisionReason"]


@pytest.mark.parametrize(("payload", "gates"), [
    ({"tool_name": "Bash"}, ["run-events.py", "security-guard.py", "gate-wait-hook.py", "live-executor-guard.py", "output-hygiene.py"]),
    ({"tool_name": "Read"}, ["security-guard.py", "live-executor-guard.py", "output-hygiene.py"]),
    ({"tool_name": "Read", "agent_id": "a1"}, ["security-guard.py", "skeptic-guard.py", "live-executor-guard.py", "output-hygiene.py"]),
    ({"tool_name": "NotebookEdit"}, ["run-events.py", "security-guard.py"]),
    ({"tool_name": "Agent"}, ["security-guard.py", "live-executor-guard.py", "agent-model-guard.py"]),
    ({"tool_name": "mcp__x__y"}, ["security-guard.py", "live-executor-guard.py", "output-hygiene.py"]),
    ({"tool_name": "Glob"}, ["security-guard.py"]),                 # the security guard sees every tool
    ({"tool_name": "ReadMe"}, ["security-guard.py"]),               # a full match, not a prefix
], ids=["bash", "read", "read-in-a-sub-agent", "notebook-edit", "agent", "mcp", "glob", "readme"])
def test_pre_matches_tools_like_the_old_hook_entries(payload, gates):
    assert [gate[1] for gate in normalize.pre_gates_for(payload)] == gates


def test_pretooluse_is_one_hook_entry():
    pre = json.loads((REPO / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"]

    assert len(pre) == 1
    assert "matcher" not in pre[0]
    assert [hook["args"][1:] for hook in pre[0]["hooks"]] == [["pre"]]


def test_session_start_hook_prints_the_id_first():
    hooks = json.loads((REPO / "hooks" / "hooks.json").read_text())["hooks"]["SessionStart"][0]["hooks"]

    assert hooks[0]["args"][1:] == ["session-id"]


def test_event_command_prints_the_normalized_event(adapter_project):
    _, out, _ = adapter_project.run(["event"], {"hook_event_name": "UserPromptSubmit", "session_id": SID, "cwd": "/w", "prompt": "hi"})

    assert json.loads(out)["kind"] == "prompt"
