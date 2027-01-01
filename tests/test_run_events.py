"""run-events.py: harness-written run facts (hook / show / attach)."""
import json
import os

import pytest
from factories import events
from factories.journal import read_rows
from factories.qa_files import RUNS, p5_card, p5_plan
from fixtures.run_events import RECORDER_SESSION as SID
from helpers import data_text, make_project, run_script, write

SCRIPT = "run-events.py"
P3_REPORT = data_text("run-events/p3-gate-report.md")
CHANNELS = '\n[guards.channel_tool_prefixes]\nweb = "mcp__browser__"\n'


def last_row(recorder):
    return recorder.rows()[-1]


# --- hook ----------------------------------------------------------------------------------------------------

def test_help():
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert code == 0
    assert "exit codes" in out
    assert run_script(SCRIPT, ["hook", "--help"])[0] == 0


def test_session_without_a_journal_leaves_nothing_in_git(recorder):
    code, _, _ = recorder.send("session.start", data={"source": "startup", "host": "m1"})

    assert code == 0
    assert not recorder.events.exists()
    assert (recorder.buffer / f"{SID}.jsonl").is_file()


def test_journal_write_binds_and_flushes_whole_buffer(recorder):
    recorder.send("session.start", data={"source": "startup", "host": "m1", "branch": "main"})
    recorder.send("prompt", text="please verify the feature")
    code, _, _ = recorder.write_journal("# run\n" + p5_plan(SID, 3) + p5_card(SID, 1, ""))
    markers = [row for row in recorder.rows() if row["ev"] == "marker"]

    assert code == 0
    assert [row["ev"] for row in recorder.rows()][:3] == ["session", "prompt", "journal"]
    assert [(marker["phase"], marker["kind"], marker.get("n")) for marker in markers] == [("P5", "CARD", 1), ("P5", "PLAN", 3)]


def test_later_events_follow_the_bound_journal(recorder):
    recorder.write_journal()
    recorder.send("turn.end", text="Card 1 done. Continue?", data={"ctx": 1234})
    last = last_row(recorder)

    assert (last["ev"], last["ctx"], last["q"]) == ("turn", 1234, True)


def test_text_gate_without_question_mark_is_recorded(recorder):
    recorder.write_journal()
    recorder.send("turn.end", text=P3_REPORT)
    last = last_row(recorder)

    assert (last["ev"], last["q"], last["gate_form"]) == ("turn", True, True)
    assert "OK on the set" in last["ask"]


@pytest.mark.parametrize("text", [
    "P3 closed and committed (126b184). Next Phase 4: run it in a fresh session.",
    "Decision: I will rerun TC-3.4 with the right precondition.",
], ids=["ordinary-turn", "decision-word-in-prose"])
def test_a_turn_without_the_report_frame_is_not_a_gate(recorder, text):
    recorder.write_journal()
    recorder.send("turn.end", text=text)
    last = last_row(recorder)

    assert last.get("q") is None
    assert last.get("gate_form") is None


def test_show_lists_text_gate_and_keeps_it_over_a_continuation(recorder):
    recorder.write_journal()
    recorder.send("turn.end", text=P3_REPORT)
    recorder.send("turn.end", text="Addendum: the attempt is recorded.", continuation=True)
    recorder.send("prompt", text="OK, go on")
    code, out, _ = run_script(SCRIPT, ["show", str(recorder.journal), "--json"], cwd=recorder.root)
    gates = json.loads(out)["gates"]

    assert code == 0
    assert len(gates) == 1
    assert gates[0]["via"] == "text"
    assert "OK on the set" in gates[0]["ask"]
    assert gates[0]["answer"] == "OK, go on"


def test_shell_redirect_into_journal_binds(recorder):
    recorder.tool_after("shell", "Bash", {"command": f"echo '<!-- P5-CARD session={SID} n=2 -->' >> {recorder.journal}"})

    assert recorder.events.is_file()


def test_shell_read_of_a_journal_does_not_bind(recorder):
    recorder.tool_after("shell", "Bash", {"command": f"cat {recorder.root}/{RUNS}/2026-11-02-other-web.md"},
                        session_id="22222222-0000-0000-0000-000000000002")

    assert not (recorder.root / RUNS / "2026-11-02-other-web.events.jsonl").exists()


def test_prompt_classes_and_gate_click(recorder):
    recorder.write_journal()
    recorder.tool_after("gate", "wrap_up", {"ask": "Approve the plan?", "options": [
        {"label": "Approve", "message": "Yes, approve the plan"}, {"label": "Change"}]})
    for text in ("Yes, approve the plan", "my own words here", "/quality-runner checkout",
                 "Task (from the session that started this one): do things"):
        recorder.send("prompt", text=text)
    rows = recorder.rows()

    assert [(row["kind"], row.get("label")) for row in rows if row["ev"] == "prompt"] == \
        [("click", "Approve"), ("human", None), ("command", None), ("session-msg", None)]
    assert next(row for row in rows if row["ev"] == "gate")["options"] == ["Approve", "Change"]


@pytest.mark.parametrize("secret", ["hunter2", "abcdef123456"])
def test_secrets_are_redacted(recorder, secret):
    recorder.write_journal()
    recorder.send("prompt", text="use password=hunter2 and Bearer abcdef123456 please")

    assert secret not in next(row for row in recorder.rows() if row["ev"] == "prompt")["text"]


# --- channels and sub-agents ---------------------------------------------------------------------------------

def test_channel_counts_split_main_and_sub_agent(recorder_for):
    recorder = recorder_for(CHANNELS)
    recorder.write_journal()
    recorder.tool_after("mcp", "mcp__browser__click", {})
    recorder.tool_after("shell", "Bash", {"command": "curl -s https://x"})
    recorder.tool_after("mcp", "mcp__browser__click", {}, actor="live-verifier", actor_id="ag1")
    recorder.send("actor.start", actor="live-verifier", actor_id="ag1")
    recorder.send("tool.failed", actor="live-verifier", actor_id="ag1",
                  tool=events.tool("mcp__browser__nav", "mcp", {}, error="boom"))
    recorder.send("actor.end", actor="live-verifier", actor_id="ag1", data={"tokens": 900, "calls": 2, "ms": 5000})
    recorder.send("turn.end", text="ok")
    rows = recorder.rows()
    code, out, _ = recorder.command("show", str(recorder.journal), "--json")
    summary = json.loads(out)
    end = next(row for row in rows if row["ev"] == "agent-end")

    assert next(row for row in rows if row["ev"] == "turn")["tools"] == {"web": 1, "rest": 1}
    assert (end["type"], end["tools"], end["usage_sum"]) == ("live-verifier", {"web": 2}, 900)
    assert code == 0
    assert summary["channels"]["subagents"] == {"web": 2}
    assert summary["agents"][0]["type"] == "live-verifier"


def test_inline_http_senders_count_as_rest(recorder_for):
    recorder = recorder_for(CHANNELS)
    recorder.write_journal()
    sender = ("python3 - <<'PY'\nimport http.client, threading\nc = http.client.HTTPConnection('127.0.0.1', 8765)\n"
              "c.request('PATCH', '/api/orders/2')\nPY")
    for command in (sender, "python3 -c \"import urllib.request as u; u.urlopen('http://x')\"",
                    "python3 scripts/cases/check-tc-tags.py qa/tc.md",      # negative controls: an ordinary script
                    "git log --oneline"):                                    # and a git command are not API calls
        recorder.tool_after("shell", "Bash", {"command": command})
    recorder.send("turn.end", text="ok")

    assert next(row for row in recorder.rows() if row["ev"] == "turn")["tools"] == {"rest": 2}


def test_spawn_records_an_agent_event(recorder_for):
    recorder = recorder_for(CHANNELS)
    recorder.write_journal()
    recorder.send("tool.after", tool=events.tool("Agent", "spawn", {"role": "live-verifier", "prompt": "do it",
                                                                    "description": "card 1"},
                                                  output={"agent_id": "ag9", "model": "small", "tokens": 10}))
    agent = next(row for row in recorder.rows() if row["ev"] == "agent")

    assert (agent["id"], agent["type"], agent["model"], agent["desc"]) == ("ag9", "live-verifier", "small", "card 1")


# --- protection of the event file ----------------------------------------------------------------------------

@pytest.mark.parametrize(("tool_kind", "name", "tool_input"), [
    ("write", "Write", lambda events_file: {"path": str(events_file), "content": "x"}),
    ("edit", "Edit", lambda events_file: {"path": str(events_file), "content": "x"}),
    ("shell", "Bash", lambda events_file: {"command": f"rm {events_file}"}),
], ids=["write", "edit", "rm"])
def test_writes_to_the_event_file_are_blocked(recorder, tool_kind, name, tool_input):
    assert recorder.tool_before(tool_kind, name, tool_input(recorder.events))[0] == 2


def test_a_shell_append_to_the_event_file_is_blocked_with_a_reason(recorder):
    code, out, err = recorder.tool_before("shell", "Bash", {"command": f"echo x >> {recorder.events}"})

    assert code == 2
    assert "harness" in err
    assert json.loads(out)["status"] == "violation"


@pytest.mark.parametrize(("tool_kind", "name", "tool_input"), [
    ("read", "Read", lambda recorder: {"path": str(recorder.events)}),
    ("shell", "Bash", lambda recorder: {"command": f"cat {recorder.events}"}),
    ("write", "Write", lambda recorder: {"path": str(recorder.journal), "content": "x"}),
    ("shell", "Bash", lambda recorder: {"command": f"git commit -m 'rm dupes' -- {recorder.events}"}),
], ids=["read", "cat", "journal-write", "git-commit"])
def test_reads_and_unrelated_writes_pass(recorder, tool_kind, name, tool_input):
    assert recorder.tool_before(tool_kind, name, tool_input(recorder))[0] == 0


# --- commits -------------------------------------------------------------------------------------------------
# run-events finds the commits of a shell call by a wall-clock window: [now - duration_ms - 2 s, now + 1 s], where
# "now" is when the hook runs. A test that commits and then starts the hook as a new process must not depend on how
# fast the machine starts that process, so it reports a call duration far larger than any scheduling delay
# (a busy machine once made the 2 s margin of `duration_ms: 500` too small - a flaky StopIteration).
LONG_CALL_MS = 120_000


def test_commit_event_carries_phase_and_show_reads_it(recorder):
    recorder.git("init", "-q")
    recorder.write_journal()
    write(recorder.root / "a.txt", "a")
    recorder.git("add", ".")
    recorder.git("commit", "-q", "-m", "P5: card 1 report")
    recorder.tool_after("shell", "Bash", {"command": "git commit -m 'P5: card 1 report'"}, data={"duration_ms": LONG_CALL_MS})
    commit = next(row for row in recorder.rows() if row["ev"] == "commit")
    _, summary, _ = recorder.command("show", str(recorder.events), "--json")
    code, text, _ = recorder.command("show", str(recorder.journal))

    assert commit["subject"] == "P5: card 1 report"
    assert json.loads(summary)["phases"][0]["phase"] == "P5"
    assert code == 0
    assert "P5" in text


def test_commit_older_than_the_call_window_is_not_attributed_to_the_call(recorder):
    """The window still means something: a commit made long before the call is not this call's commit."""
    old = "2020-01-01T00:00:00+0000"
    recorder.git("init", "-q")
    recorder.write_journal()
    write(recorder.root / "a.txt", "a")
    recorder.git("add", ".")
    recorder.git("commit", "-q", "-m", "P5: ancient", env={"GIT_AUTHOR_DATE": old, "GIT_COMMITTER_DATE": old})
    recorder.tool_after("shell", "Bash", {"command": "git commit -m 'P5: ancient'"}, data={"duration_ms": 500})

    assert [row for row in recorder.rows() if row["ev"] == "commit"] == []


# --- show and attach -----------------------------------------------------------------------------------------

def test_show_without_an_event_file_is_an_error(recorder):
    code, _, err = recorder.command("show", str(recorder.journal))

    assert code == 4
    assert "no event file" in err


def test_attach_binds_a_session_that_never_wrote_a_journal(recorder):
    recorder.send("session.start", data={"source": "startup"})
    recorder.send("prompt", text="hello there")
    bound_before = recorder.events.exists()
    write(recorder.journal, "# run\n")
    code, out, _ = recorder.command("attach", SID[:8], str(recorder.journal))

    assert not bound_before
    assert code == 0, out
    assert json.loads(out)["action"] == "attached"
    assert [row["ev"] for row in recorder.rows()] == ["session", "prompt", "journal"]


def test_attach_to_an_unknown_session_is_an_input_error(recorder):
    assert recorder.command("attach", "nosuch", str(recorder.journal))[0] == 4


@pytest.mark.parametrize("args", [lambda recorder: ["attach", SID, str(recorder.root / "README.md")],
                                  lambda recorder: ["attach"]], ids=["not-a-journal", "no-arguments"])
def test_attach_usage_errors(recorder, args):
    recorder.send("session.start")

    assert recorder.command(*args(recorder))[0] == 64


# --- worktrees -----------------------------------------------------------------------------------------------

def test_tail_of_a_session_is_pulled_into_the_next_worktree(tmp_path):
    repo = os.path.realpath(tmp_path) + "/repo/.claude/worktrees"
    tree_a, tree_b = make_project(f"{repo}/a"), make_project(f"{repo}/b")
    for tree in (tree_a, tree_b):
        (tree / RUNS).mkdir(parents=True)
    env = {"QA_RUN_EVENTS_DIR": str(tmp_path / "buf")}
    name = "2026-11-01-demo-web.md"
    sid_a, sid_b = "aaaaaaaa-0000-0000-0000-000000000001", "bbbbbbbb-0000-0000-0000-000000000002"
    sends = [(tree_a, events.tool_after(tree_a, "Write", "write", {"path": str(tree_a / RUNS / name), "content": "x"},
                                        actor=None, session_id=sid_a)),
             (tree_a, events.prompt(tree_a, "a human tail written after the gate commit", sid_a)),
             (tree_b, events.tool_after(tree_b, "Write", "write", {"path": str(tree_b / RUNS / name), "content": "x"},
                                        actor=None, session_id=sid_b))]
    for cwd, event in sends:
        run_script(SCRIPT, ["hook"], stdin=event, cwd=cwd, env=env)
    texts = [row.get("text") for row in read_rows((tree_b / RUNS / name).with_suffix(".events.jsonl"))]

    assert "a human tail written after the gate commit" in texts


# --- errors --------------------------------------------------------------------------------------------------

def test_missing_config_is_exit_3(bare_dir):
    assert run_script(SCRIPT, ["hook"], stdin=events.prompt(bare_dir, "x", SID), cwd=bare_dir)[0] == 3


@pytest.mark.parametrize(("args", "stdin", "code"), [
    (["hook"], "", 4),
    (["hook"], "{bad", 4),
    (["hook"], {"kind": "bogus"}, 4),
    ([], None, 64),
    (["extract", "x"], None, 64),                        # dropped; lives in the adapter
], ids=["empty", "not-json", "unknown-kind", "no-subcommand", "dropped-subcommand"])
def test_bad_event_is_exit_4_and_no_subcommand_is_64(root, args, stdin, code):
    assert run_script(SCRIPT, args, stdin=stdin, cwd=root)[0] == code


def test_event_without_session_id_is_not_recorded_but_not_an_error(root, tmp_path):
    code, out, _ = run_script(SCRIPT, ["hook"], stdin={"kind": "prompt", "cwd": str(root), "text": "x"}, cwd=root,
                              env={"QA_RUN_EVENTS_DIR": str(tmp_path / "buf")})

    assert code == 0
    assert not json.loads(out)["recorded"]
