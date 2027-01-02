"""Starting a run from the web app: the CLI's arguments, one run at a time, only with the token."""
import http.client
import json
import os
import subprocess
import sys
import textwrap
import threading
import time

import pytest
from ui_server import UiServer

import _checks
import _config
import _console
import _launch
import _runs
import _saved
from _launches import Launches

TOKEN = "test-token"
# Says what it was asked and with which arguments; "hang" never ends by itself.
FAKE = textwrap.dedent('''
    import json, sys, time
    prompt = json.loads(sys.stdin.readline())["message"]["content"][0]["text"]
    def block(kind, **fields):
        role = "assistant" if kind == "tool_use" else "user"
        parent = fields.pop("parent", None)
        print(json.dumps({"type": role, "parent_tool_use_id": parent,
                          "message": {"content": [{"type": kind, **fields}]}}), flush=True)

    if "steps" in prompt:
        block("tool_use", id="a", name="Agent", input={"subagent_type": "code-mapper", "description": "Map  the\\nAPI"})
        block("tool_use", id="b", name="Bash", input={"command": "TOKEN=hunter2 curl https://x"}, parent="a")
        block("tool_result", tool_use_id="b", content="hunter2", is_error=True, parent="a")
        block("tool_use", id="c", name="Read", input={"file_path": "/secret/place/notes.md"}, parent="a")
        block("tool_result", tool_use_id="c", content="hunter2")
        block("tool_use", id="d", name="Bash", input={"command": "git log --token hunter2"})
    if "ask" in prompt:
        block("tool_use", id="q", name="mcp__quality_runner__ask_owner",
              input={"question": "Is the scope right?", "options": ["Yes", "No"]})
        block("tool_result", tool_use_id="q", content="recorded")
    if "many" in prompt:
        for number in range(205):
            block("tool_use", id=str(number), name="Glob", input={})
    if "hang" in prompt:
        time.sleep(60)
    if "wait" in prompt:
        import os
        while not os.path.exists("go"):
            time.sleep(0.02)
    print(json.dumps({"type": "result", "subtype": "success", "result": prompt + " | " + " ".join(sys.argv[1:])}),
          flush=True)
    sys.stdin.read()
''')


@pytest.fixture
def server(project, tmp_path):
    fake = tmp_path / "fake_claude.py"
    fake.write_text(FAKE, encoding="utf-8")
    instance = UiServer(port=0, token=TOKEN, cfg=_config.load(start=project()))
    instance.launcher.settings.command = (sys.executable, str(fake))
    thread = threading.Thread(target=instance.serve_forever, daemon=True)
    thread.start()
    yield instance
    instance.shutdown()
    instance.server_close()


def call(server, method="GET", path="/api/launch", body=None, token=TOKEN):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=30)
    connection.request(method, path, body=None if body is None else json.dumps(body),
                       headers={"Authorization": f"Bearer {token}"})
    response = connection.getresponse()
    status, value = response.status, json.loads(response.read())
    connection.close()
    return status, value


def start(server, arguments):
    return call(server, "POST", body={"arguments": arguments})


def ended(server):
    deadline = time.monotonic() + 20
    while (state := call(server)[1]["launch"])["state"] in ("running", "queued") and time.monotonic() < deadline:
        time.sleep(0.05)
    return state


def test_a_run_gets_the_command_line_as_the_cli_would(server):
    assert call(server) == (200, {"launch": None, "launches": [], "gates": "single-approval", "parallel": 1,
                                 "archived": []})

    status, value = start(server, "  Promo codes web ")

    assert status == 202
    state = ended(server)
    assert state["state"] == "finished"
    assert state["message"].startswith("/quality-runner:quality-runner Promo codes web | -p ")
    assert f"--session-id {value['launch']['id']}" in state["message"]
    assert "--allowedTools mcp__quality_runner__ask_owner" in state["message"]
    assert "ask_owner_mcp.py" in state["message"] and "skip-permissions" not in state["message"]
    assert f"claude --resume {value['launch']['id']}" in state["resume"]


def test_tools_are_allowed_only_from_the_server_side(server):
    server.launcher.settings.allowed_tools = ("Edit", "Write")

    call(server, "POST", body={"arguments": "Promo codes", "allowed_tools": ["Bash"]})

    message = ended(server)["message"]
    assert "--allowedTools mcp__quality_runner__ask_owner,Edit,Write " in message + " " and "Bash" not in message


@pytest.mark.parametrize("arguments", ["", "web", "two\nlines", "Promo --skip", "Promo --env", "x" * 501])
def test_arguments_the_cli_would_refuse(server, arguments):
    status, value = start(server, arguments)

    assert status == 400 and value["error"]
    assert call(server)[1]["launch"] is None


def test_stop_ends_the_session_and_the_queued_one_follows(server):
    first = start(server, "hang")[1]["launch"]
    assert start(server, "Promo codes")[1]["launch"]["state"] == "queued"

    assert call(server, "POST", "/api/launch/stop")[0] == 200

    assert ended(server)["state"] == "finished"
    assert shown(server, first["key"])["state"] == "stopped"


def test_steps_say_what_ran_without_inputs_or_results(server):
    start(server, "steps")

    state = ended(server)

    assert [(step["name"], step["detail"], step["state"], step["parent"]) for step in state["steps"]] == [
        ("Agent", "code-mapper: Map the API", "interrupted", ""),
        ("Bash", "", "failed", "a"),
        ("Read", "notes.md", "done", "a"),
        ("Bash", "git", "interrupted", ""),
    ]
    assert "hunter2" not in json.dumps(state) and all(step["ended"] >= step["started"] for step in state["steps"])


def test_each_session_keeps_its_phase_and_the_skills_and_subagents_it_used(server):
    session = start(server, "steps web")[1]["launch"]["id"]

    first = ended(server)["sessions"]
    answer(server, session, "go on")
    rows = ended(server)["sessions"]

    assert [(row["phase"], row["state"], row["session"]) for row in first] == [("Explore", "finished", session)]
    assert [(call["kind"], call["label"], call["state"]) for call in first[0]["calls"]] == [
        ("agent", "code-mapper: Map the API", "interrupted")]
    assert [row["phase"] for row in rows] == ["Explore", "Explore"]    # an answer goes on with the same phase
    assert call(server)[1]["launches"][0]["sessions"] == []
    saved = _saved.read(_saved.file(server.launcher.cfg))[-1]["state"]["sessions"]
    assert [row["phase"] for row in saved] == ["Explore", "Explore"]
    assert "hunter2" not in json.dumps(saved)


def test_the_next_phase_adds_a_session_for_the_following_phase(server, monkeypatch):
    monkeypatch.setattr(_checks, "_check", lambda cfg, script, arguments: {"name": script, "ok": True, "detail": ""})
    session = start(server, "KEY-4 web")[1]["launch"]["id"]
    ended(server)
    closed_phase_one(server, session)

    assert next_phase(server, session)[0] == 202

    state = ended(server)
    assert [row["phase"] for row in state["sessions"]] == ["Explore", "Define"]
    # The new session has not recorded anything yet: the run is still the one whose Phase 1 is done.
    assert state["id"] != session and state["run"] == "2026-11-01-demo-web"


def test_the_run_list_counts_the_sessions_of_a_run(server):
    journal(server, "first")
    events = server.launcher.cfg.abs(server.launcher.cfg.get("qa.runs")) / "2026-11-01-demo-web.events.jsonl"
    with events.open("a", encoding="utf-8") as out:
        out.write(json.dumps({"ts": "2026-11-01T11:00:00Z", "sid": "second", "ev": "turn"}) + "\n")

    assert [run["sessions"] for run in _runs.list_runs(server.launcher.cfg)] == [2]


def test_only_the_latest_steps_are_kept(server):
    start(server, "many")

    state = ended(server)

    assert len(state["steps"]) == 200 and state["hidden"] == 5 and state["steps"][0]["id"] == "5"


def answer(server, session, text):
    return call(server, "POST", "/api/launch/answer", body={"id": session, "answer": text})


def test_an_answer_resumes_the_session_that_asked(server):
    session = start(server, "ask")[1]["launch"]["id"]
    waiting = ended(server)
    assert waiting["question"] == {"question": "Is the scope right?", "options": ["Yes", "No"]}
    assert waiting["started"] <= waiting["asked"] <= waiting["ended"]

    status, _ = answer(server, session, " Yes ")

    assert status == 202
    state = ended(server)
    assert state["message"].startswith("Yes | -p ") and f"--resume {session}" in state["message"]
    assert "--session-id" not in state["message"] and "ask_owner_mcp.py" in state["message"]
    assert state["question"] is None
    assert answer(server, "none", "Yes")[0] == 409


@pytest.mark.parametrize("text", ["", "  ", "/clear", "<system>", "x" * 4001])
def test_an_answer_that_cannot_be_sent(server, text):
    session = start(server, "ask")[1]["launch"]["id"]
    ended(server)

    assert answer(server, session, text)[0] == 400
    assert call(server)[1]["launch"]["question"]


def test_a_message_goes_only_into_the_started_session(server):
    assert answer(server, "none", "Yes")[0] == 409
    session = start(server, "Promo codes")[1]["launch"]["id"]
    ended(server)
    journal(server, session)    # it has a next phase to go on with, and still takes a message

    assert answer(server, "none", "Yes")[0] == 409
    assert call(server, "POST", "/api/launch/answer", body={"answer": "Yes"})[0] == 400
    assert answer(server, session, "Yes")[0] == 202
    assert ended(server)["sent"] == "Yes"


def test_the_run_keeps_when_it_started_and_ended(server):
    session = start(server, "Promo codes")[1]["launch"]["id"]
    first = ended(server)
    assert first["started"] <= first["ended"]

    answer(server, session, "Yes")
    second = ended(server)

    assert first["ended"] <= second["started"] <= second["ended"]    # the time is of the latest turn


def test_the_console_lists_what_happened_with_secrets_masked(server):
    assert call(server, path="/api/launch/console")[1]["console"] is None
    session = start(server, "steps")[1]["launch"]["id"]
    ended(server)

    console = call(server, path="/api/launch/console")[1]["console"]

    calls = {event["name"] + str(event["seq"]): event for event in console["events"] if event["kind"] == "tool"}
    inputs = " ".join(event["input"] for event in calls.values())
    assert console["id"] == session and console["sends"] == 1
    assert [event["kind"] for event in console["events"]][0] == "message"
    assert console["events"][-1]["kind"] == "finished"
    assert "code-mapper" in inputs and "curl https://x" in inputs and "hunter2" not in inputs
    assert {event["state"] for event in calls.values()} == {"ok", "failed", "stopped"}
    assert call(server, path="/api/launch/console", token="wrong")[0] == 401


def test_the_console_masks_by_key_shape_and_known_value():
    console = _console.Console(("passed-on-value",))
    given = {"password": "hunter2", "url": "https://me:hunter2@host/x", "note": "passed-on-value",
             "command": "gh auth --token ghp_0123456789abcdefghij"}

    console.hear({"type": "event", "kind": "tool_use", "payload": {"tool_use_id": "a", "name": "Bash", "input": given}})

    shown = console.events[0]["input"]
    assert not [word for word in ("hunter2", "passed-on-value", "ghp_") if word in shown]
    path = "/Users/alex/work/projects/storefront/application/components/dashboard at 4f9c2d1a9b8e7f6a5d4c3b2a1f0e9d8c7b6a5f4e"
    assert console.mask(path) == path    # a path and a commit id are not secrets


def test_the_panel_shows_the_ticket_its_documents_and_the_limits(server):
    assert call(server, path="/api/launch/panel")[1]["panel"] is None
    cfg = server.launcher.cfg
    for feature in ("KEY-4", "KEY-44"):
        path = cfg.path("context.file", feature=feature)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Context\n", encoding="utf-8")
    for feature, text in (("promo-codes", "Ticket: KEY-4\n"), ("other", "Ticket: KEY-44\n")):
        path = cfg.path("qa.feature_notes", module="promo", feature=feature)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    session = start(server, "KEY-4 web")[1]["launch"]["id"]
    ended(server)

    before = call(server, path="/api/launch/panel")[1]["panel"]
    journal(server, session)
    after = call(server, path="/api/launch/panel")[1]["panel"]

    assert before["facts"] == [["Ticket", "KEY-4"]]
    assert sorted(entry["path"] for entry in before["artifacts"]) == sorted([
        cfg.rel(cfg.path("context.file", feature="KEY-4")),
        cfg.rel(cfg.path("qa.feature_notes", module="promo", feature="promo-codes"))])
    assert ["Journal", "2026-11-01-demo-web"] in after["facts"]
    assert [label for label, _ in after["limits"]] == ["Budget per phase", "Budget per run", "Context budget"]


@pytest.mark.parametrize("remote, name, page", [
    ("https://s3cretkey@github.com/owner/shop.git", "owner/shop", "https://github.com/owner/shop"),
    ("git@github.com:owner/shop.git", "owner/shop", "https://github.com/owner/shop"),
    ("https://example.com/team/shop", "team/shop", "")])
def test_the_panel_names_the_repository_and_branch_without_the_token(server, remote, name, page):
    cfg = server.launcher.cfg
    for arguments in (("init", "-q", "-b", "feature/promo"), ("remote", "add", "origin", remote)):
        subprocess.run(["git", *arguments], cwd=cfg.root, check=True)
    start(server, "KEY-4 web")
    ended(server)

    shown = call(server, path="/api/launch/panel")[1]["panel"]

    assert shown["facts"][:2] == [["Repo", name], ["Branch", "feature/promo"]]
    assert shown["repo_url"] == page and "s3cretkey" not in str(shown)


def test_a_stop_message_with_choices_is_a_question():
    message = ("**Stopped in Phase 1: KEY-4 already has a run**\n\n**WHY:** Two runs.\n\n**PICK ONE:**\n"
               "1. **Continue the old run** (recommended): I delete the new files.\n"
               "2. **Keep the new run:** I finish it here.\n3. stop\n\n*Note: nothing is committed*")

    assert _launch.choices(message) == {
        "question": "Stopped in Phase 1: KEY-4 already has a run",
        "options": ["Continue the old run (recommended)", "Keep the new run", "stop"]}
    assert _launch.choices("P1 closed") is None and _launch.choices("**PICK ONE:**") is None


def test_a_gate_question_written_in_words_is_a_question():
    message = "## P6 · Report\n\n**Decision:**\n1. File it?\n\n**Accept all recommendations, or change some (say which)?**\n"

    assert _launch.choices(message) == {
        "question": "Accept all recommendations, or change some (say which)?",
        "options": ["Accept all recommendations", "Change some (say which)"]}
    assert _launch.choices(message + "\nAnswered: yes.") is None


def test_a_run_that_stops_with_choices_waits_for_one(server):
    call(server, "POST", body={"arguments": "Promo codes", "notes": "**PICK ONE:**\n1. **Go on:** now\n2. **Stop:** here"})

    state = ended(server)

    assert state["question"]["options"] == ["Go on", "Stop"]
    assert state["asked"] and state["can_next"] is False


def test_the_run_names_its_project(server):
    start(server, "Promo codes")

    cfg = server.launcher.cfg
    ended(server)
    cfg.data["project"]["name"] = "{name}"
    assert call(server)[1]["launch"]["project"] == cfg.root.name
    cfg.data["project"]["name"] = "Shop"
    assert call(server)[1]["launch"]["project"] == "Shop"


def test_a_message_takes_files(server):
    session = start(server, "Promo codes")[1]["launch"]["id"]
    ended(server)
    body = {"id": session, "answer": "See the file", "files": [{"name": "spec.md", "data": "aGk="}]}

    assert call(server, "POST", "/api/launch/answer", body=body)[0] == 202

    assert "attachments/" in ended(server)["message"] and "spec.md" in ended(server)["message"]
    body["files"] = [{"name": "run.exe", "data": "aGk="}]
    assert call(server, "POST", "/api/launch/answer", body=body)[0] == 400


def test_the_question_stays_when_the_answer_did_not_reach_the_session(server):
    session = start(server, "ask")[1]["launch"]["id"]
    ended(server)
    server.launcher.settings.command = ("no-such-claude",)

    answer(server, session, "Yes")

    state = ended(server)
    assert state["state"] == "failed" and state["question"]["question"] == "Is the scope right?"
    assert "answered" not in [item["kind"] for item in server.launcher.get().thread()["items"]]


def test_an_answered_question_stays_in_the_conversation_with_its_choices(server):
    session = start(server, "ask")[1]["launch"]["id"]
    ended(server)

    answer(server, session, "Yes")
    ended(server)

    items = server.launcher.get().thread()["items"]
    card = next(index for index, item in enumerate(items) if item["kind"] == "answered")
    assert (items[card]["chosen"], items[card]["others"]) == ("Yes", ["No"])
    assert items[card + 1]["kind"] == "you" and items[card + 1]["text"] == "Yes"
    saved = _saved.read(_saved.file(server.launcher.cfg))[-1]["thread"]
    assert "answered" in [item["kind"] for item in saved]


def next_phase(server, session):
    return call(server, "POST", "/api/launch/next", body={"id": session})


def test_automate_starts_its_own_skill_and_has_no_next_phase(server):
    status, value = start(server, " automate  checkout --lang python --repo=web ")

    assert status == 202
    state = ended(server)
    assert state["command"] == "/quality-runner:automate checkout --lang python --repo=web"
    assert state["message"].startswith(state["command"] + " | ")
    assert (state["automate"], state["auto_next"], state["can_next"], state["checks"]) == (True, False, False, [])
    assert [row["phase"] for row in state["sessions"]] == ["Automate"]
    status, value = call(server, "POST", "/api/launch/next", body={"id": state["id"]})
    assert status == 409 and "no phases" in value["error"]


def test_an_answer_goes_on_with_an_automate_run(server):
    session = start(server, "automate ask")[1]["launch"]["id"]
    assert ended(server)["question"]["question"] == "Is the scope right?"

    assert answer(server, session, "Yes")[0] == 202
    state = ended(server)
    assert f"--resume {session}" in state["message"]
    assert [row["phase"] for row in state["sessions"]] == ["Automate", "Automate"]


@pytest.mark.parametrize("arguments", ["automate", "automate --lang python", "automate checkout flow",
                                       "automate checkout --lang ruby", "automate checkout --repo -x"])
def test_an_automate_line_that_names_no_single_feature_is_refused(server, arguments):
    status, value = start(server, arguments)

    assert status == 400 and "automate {feature}" in value["error"]


def test_a_fix_round_is_started_as_an_automate_run(server):
    assert start(server, "automate checkout --fix")[0] == 202

    assert ended(server)["command"] == "/quality-runner:automate checkout --fix"


def test_the_card_of_an_automate_run_carries_what_the_pull_request_says(server, monkeypatch):
    address = "https://github.com/acme/web/pull/7"
    monkeypatch.setattr(_launch._automate, "progress", lambda cfg, arguments: {"pull_request": address})
    server.launcher.pull_status = lambda asked: {"state": "open", "asked": asked}
    start(server, "automate checkout")

    assert ended(server)["progress"]["pull"] == {"state": "open", "asked": address}


def journal(server, session, status="in-progress", closed=True):
    """The run journal and event file that a phase session leaves: it asked at its gate, and was maybe answered."""
    folder = server.launcher.cfg.abs(server.launcher.cfg.get("qa.runs"))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "2026-11-01-demo-web.md").write_text(f"status: {status}\n", encoding="utf-8")
    rows = [{"ts": "2026-11-01T10:00:00Z", "sid": session, "ev": "gate", "via": "gate", "ask": "OK?"}]
    if closed:
        rows.append({"ts": "2026-11-01T10:01:00Z", "sid": session, "ev": "prompt", "kind": "click", "label": "Yes"})
    (folder / "2026-11-01-demo-web.events.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows),
                                                            encoding="utf-8")


def closed_phase_one(server, session):
    """A run whose Phase 1 is committed, so the checks of Phase 1 apply to it."""
    journal(server, session)
    folder = server.launcher.cfg.abs(server.launcher.cfg.get("qa.runs"))
    (folder / "2026-11-01-demo-web.md").write_text("---\nfeature: KEY-4\nstatus: in-progress\n---\n", encoding="utf-8")
    with (folder / "2026-11-01-demo-web.events.jsonl").open("a", encoding="utf-8") as events:
        events.write(json.dumps({"ts": "2026-11-01T10:02:00Z", "sid": session, "ev": "commit",
                                 "subject": "P1: explore"}) + "\n")


@pytest.mark.parametrize("header, chains", [
    ("gates: single-approval\n", True), ("gates: every-phase\n", False), ("", False)])
def test_only_a_run_recorded_as_single_approval_goes_on_by_itself(server, header, chains):
    session = start(server, "KEY-4 web")[1]["launch"]["id"]
    ended(server)
    closed_phase_one(server, session)
    folder = server.launcher.cfg.abs(server.launcher.cfg.get("qa.runs"))
    (folder / "2026-11-01-demo-web.md").write_text(f"---\nfeature: KEY-4\n{header}---\n", encoding="utf-8")

    assert _checks.single_approval(server.launcher.cfg, session) is chains


@pytest.mark.parametrize("phase, journal_text, reviewed", [
    (3, "gates: single-approval\n", True), (3, "gates: every-phase\n", False), (1, "gates: single-approval\n", False)])
def test_single_approval_work_is_also_checked_for_a_review(server, phase, journal_text, reviewed):
    cfg = server.launcher.cfg
    journal_file = cfg.abs("qa-work/runs/run.md")

    assert bool(_checks._review(cfg, journal_text, journal_file, phase)) is reviewed


@pytest.mark.parametrize("mode, drafted", [("single-approval", True), ("every-phase", False)])
def test_only_single_approval_asks_for_drafts(mode, drafted):
    commands = _checks._drafted(f"gates: {mode}\n", [("checks/check-writes.py", ["--feature", "PROJ-1"])])

    assert ("--drafted" in commands[0][1]) is drafted


def test_a_waiting_gate_accepts_the_deferrals_it_asks_about():
    assert _checks._before_gate([("checks/check-writes.py", ["--feature", "PROJ-1"])])[0][1][-1] == "--gate"
    commands = _checks._before_gate([("cases/check-coverage-map.py", ["cases.md"]),
                                     ("cases/check-coverage-map.py", None), ("cases/check-tc-tags.py", ["cases.md"])])

    assert commands == [("cases/check-coverage-map.py", ["cases.md", "--gate"]),
                        ("cases/check-coverage-map.py", None), ("cases/check-tc-tags.py", ["cases.md"])]


def test_verdicts_are_not_checked_between_batches():
    plan, boundary = "<!-- P5-PLAN session=a cards=4 -->", "<!-- P5-ABORTED session=a reason=batch -->"

    assert _checks._between_batches(plan + boundary) and not _checks._between_batches(plan + boundary + plan)


def test_a_failed_check_holds_back_the_next_phase(server):
    session = start(server, "KEY-4 web")[1]["launch"]["id"]
    ended(server)
    closed_phase_one(server, session)    # and no context file, which Phase 1 must leave

    status, value = next_phase(server, session)
    state = call(server)[1]["launch"]

    assert status == 409 and "checks failed: check-context" in value["error"]
    assert state["can_next"] is False and state["id"] == session
    assert [check["ok"] for check in state["checks"]].count(False) == 1


def test_the_checks_pass_and_the_next_phase_starts(server, monkeypatch):
    session = start(server, "KEY-4 web")[1]["launch"]["id"]
    ended(server)
    closed_phase_one(server, session)
    monkeypatch.setattr(_checks, "_check", lambda cfg, script, arguments: {"name": script, "ok": True, "detail": ""})

    assert next_phase(server, session)[0] == 202


@pytest.mark.parametrize("arguments, after", [("KEY-4 web", "Explore"), ("KEY-4 web --gates every-phase", "")])
def test_single_approval_starts_the_next_phase_once(server, monkeypatch, arguments, after):
    monkeypatch.setattr(_checks, "run", lambda cfg, run_id: [{"name": "check", "ok": True, "detail": ""}])
    monkeypatch.setattr(_checks, "closed_by", lambda cfg, session: 1)
    monkeypatch.setattr(_checks, "single_approval", lambda cfg, session: True)    # read from the journal, below
    monkeypatch.setattr(_runs, "next_phase_blocker", lambda cfg, session: "")

    first = start(server, arguments)[1]["launch"]["id"]
    deadline = time.monotonic() + 10
    while (state := ended(server))["id"] == first and after and time.monotonic() < deadline:
        time.sleep(0.05)
    time.sleep(0.5)    # a third session would have started by now
    later = ended(server)

    assert (later["id"] != first) is bool(after) and later["started_after"] == after
    assert later["id"] == state["id"]    # the phase it started closed nothing new, so it stopped there


def test_a_message_starts_the_next_phase_and_is_said_to_it_alone(server, monkeypatch):
    monkeypatch.setattr(_checks, "_check", lambda cfg, script, arguments: {"name": script, "ok": True, "detail": ""})
    session = start(server, "KEY-4 web")[1]["launch"]["id"]
    assert ended(server)["hands_over"] is False    # it closed nothing: it may have asked something in plain words
    closed_phase_one(server, session)
    assert call(server)[1]["launch"]["hands_over"] is True
    body = {"id": session, "message": "Skip the slow cases", "files": [{"name": "a.txt", "data": "aGk="}]}

    status, value = call(server, "POST", "/api/launch/next", body=body)

    state = ended(server)
    assert status == 202 and state["id"] == value["launch"]["id"] != session
    assert "answers no gate" in state["message"] and "Skip the slow cases" in state["message"]
    assert f"{state['id']}/a.txt" in state["message"] and "--resume" not in state["message"]
    thread = call(server, path="/api/launch/thread")[1]["thread"]["items"]
    assert {"kind": "you", "text": "Skip the slow cases", "files": ["a.txt"]}.items() <= thread[-1 if thread[-1]["kind"] == "you" else -2].items()

    closed_phase_one(server, state["id"])
    assert next_phase(server, state["id"])[0] == 202
    assert "Skip the slow cases" not in ended(server)["message"]


def test_a_message_that_reads_as_a_command_starts_nothing(server):
    session = start(server, "KEY-4 web")[1]["launch"]["id"]
    ended(server)
    closed_phase_one(server, session)

    assert call(server, "POST", "/api/launch/next", body={"id": session, "message": "/clear"})[0] == 400


@pytest.mark.parametrize("arguments", ["KEY-4 web", "KEY-4 web --gates every-phase"])
def test_execute_goes_on_after_a_batch_a_few_times_in_a_row(server, monkeypatch, arguments):
    monkeypatch.setattr(_checks, "batch_ended", lambda cfg, session: True)
    monkeypatch.setattr(_runs, "next_phase_blocker", lambda cfg, session: "")

    start(server, arguments)
    deadline = time.monotonic() + 15
    while (state := ended(server))["batches"] < _launch.MAX_BATCHES and time.monotonic() < deadline:
        time.sleep(0.05)
    time.sleep(0.5)    # one more would have started by now

    state = ended(server)
    assert state["batches"] == _launch.MAX_BATCHES == len(state["sessions"]) - 1
    assert state["state"] == "finished" and state["can_next"] is True


def test_the_phase_a_session_closed_is_read_from_its_commits(server):
    session = start(server, "KEY-4 web")[1]["launch"]["id"]
    ended(server)
    cfg = server.launcher.cfg
    assert _checks.closed_by(cfg, session) == 0

    closed_phase_one(server, session)

    assert (_checks.closed_by(cfg, session), _checks.closed_by(cfg, "another")) == (1, 0)


def test_the_next_phase_starts_in_a_fresh_session(server):
    session = start(server, "Promo codes web")[1]["launch"]["id"]
    ended(server)
    journal(server, session)

    status, value = next_phase(server, session)

    assert status == 202 and value["launch"]["id"] != session
    state = ended(server)
    assert state["message"].startswith("/quality-runner:quality-runner Promo codes web | -p ")
    assert f"--session-id {state['id']}" in state["message"] and "--resume" not in state["message"]
    assert next_phase(server, session)[0] == 409


@pytest.mark.parametrize(("written", "why"), [
    (None, "no run journal"),
    ({"closed": False}, "gate is still open"),
    ({"status": "closed"}, "run is finished"),
])
def test_no_next_phase_yet(server, written, why):
    session = start(server, "Promo codes")[1]["launch"]["id"]
    ended(server)
    if written is not None:
        journal(server, session, **written)

    status, value = next_phase(server, session)

    assert status == 409 and why in value["error"]
    assert call(server)[1]["launch"]["id"] == session


def test_no_next_phase_while_a_question_waits(server):
    session = start(server, "ask")[1]["launch"]["id"]
    ended(server)

    assert next_phase(server, session) == (409, {"error": "answer its question first"})


def test_nothing_starts_without_the_token(server):
    assert call(server, "POST", body={"arguments": "Promo"}, token="wrong")[0] == 401
    assert call(server)[1]["launch"] is None


def test_a_body_that_is_not_a_command(server):
    assert call(server, "POST", body=["Promo"])[0] == 400
    assert call(server, "POST", body={"arguments": "x" * 5000})[0] == 400


def test_a_missing_claude_is_said(server):
    server.launcher.settings.command = ("no-such-claude",)

    start(server, "Promo codes")

    state = ended(server)
    assert state["state"] == "failed" and "no-such-claude" in state["message"]


def test_notes_and_files_follow_the_command_and_stay_for_the_next_phase(server, monkeypatch):
    sent = []
    monkeypatch.setattr(_launch.Launcher, "_spawn", lambda self, state, prompt, **which: (sent.append(prompt), (202, {}))[1])
    files = [{"name": "a.txt", "data": "aGk="}]

    status, _ = server.launcher.start("Promo web", "  only the discount field ", files)

    assert status == 202
    assert sent[0].startswith("/quality-runner:quality-runner Promo web\n\n")
    assert "only the discount field" in sent[0] and "/a.txt" in sent[0]
    assert server.launcher.get().thread()["items"][0]["text"] == "Promo web\nonly the discount field"
    assert server.launcher.state()["command"] == "/quality-runner:quality-runner Promo web"
    assert server.launcher.state()["files"] == ["a.txt"]

    server.launcher.get()._state["state"] = "finished"
    monkeypatch.setattr("_runs.next_phase_blocker", lambda cfg, session: "")
    server.launcher.next_phase(server.launcher.state()["id"])

    assert sent[1] == sent[0]


def test_a_bad_file_starts_nothing(server):
    status, body = server.launcher.start("Promo web", "", [{"name": "a.exe", "data": "aGk="}])

    assert status == 400 and "a.exe" in body["error"]
    assert server.launcher.state() is None


def test_a_run_is_called_after_its_ticket(server):
    cfg = server.launcher.cfg
    assert _runs.launch_name(cfg, "option 2") == ""
    assert _runs.launch_name(cfg, "https://acme.test/browse/PROJ-7 web") == "PROJ-7"

    context = cfg.path("context.file", feature="PROJ-7")
    context.parent.mkdir(parents=True, exist_ok=True)
    context.write_text("# Context — PROJ-7\n\n## Items\n\n### CTX-1 · parent · PROJ-1\n- **Title:** Other\n\n"
                       "### CTX-2 · ticket · PROJ-7\n- **Title:** Blog analytics\n", encoding="utf-8")

    assert _runs.launch_name(cfg, "PROJ-7 web") == "PROJ-7 · Blog analytics"


def test_allow_all_holds_until_the_next_start(server, monkeypatch):
    launcher = server.launcher
    monkeypatch.setattr(_launch.Launcher, "_spawn", lambda self, state, prompt, **which: (202, {}))
    launcher.settings.permission_timeout = 5
    launcher.start("Promo web")
    session = launcher.state()["id"]
    answers = []
    waiting = [threading.Thread(target=lambda: answers.append(launcher.get().request_permission("Bash", {}))) for _ in range(2)]
    for thread in waiting:
        thread.start()
    while len(launcher.state()["permissions"]) < 2:
        time.sleep(0.01)

    launcher.decide(session, launcher.state()["permissions"][0]["id"], True, every=True)
    for thread in waiting:
        thread.join(timeout=5)

    assert [answer["allow"] for answer in answers] == [True, True]
    assert launcher.get().request_permission("Bash", {}) == {"allow": True, "message": ""}
    assert launcher.state()["allow_all"] is True

    launcher.get()._state["state"] = "finished"
    launcher.start("Promo web")
    assert launcher.state()["allow_all"] is False


def test_a_choice_in_plain_text_is_answered_and_offers_no_next_phase(server, monkeypatch):
    launcher, sent = server.launcher, []
    monkeypatch.setattr(_launch.Launcher, "_spawn", lambda self, state, prompt, **which: (sent.append((prompt, which)), (202, {}))[1])
    monkeypatch.setattr("_runs.next_phase_blocker", lambda cfg, session: "")
    launcher.start("Promo web")
    session = launcher.state()["id"]

    launcher.get()._state.update(state="finished", message="**Stopped**\n\n**PICK ONE:**\n1. A")
    assert launcher.state()["can_next"] is False
    launcher.get()._state["message"] = "P1 closed"
    assert launcher.state()["can_next"] is True
    launcher.get()._state["message"] = "**PICK ONE:**"
    status, _ = launcher.answer(session, " 1 ")

    assert status == 202 and sent[-1] == ("1", {"resume": session})


def conversation(server):
    return call(server, path="/api/launch/thread")[1]["thread"]["items"]


def test_the_conversation_is_kept_over_messages_and_phases(server):
    assert call(server, path="/api/launch/thread") == (200, {"thread": None})

    session = start(server, "Promo codes web steps")[1]["launch"]["id"]
    ended(server)
    call(server, "POST", "/api/launch/answer", body={"id": session, "answer": "Go on"})
    ended(server)
    journal(server, session)
    next_phase(server, session)
    ended(server)

    items = conversation(server)
    assert [item["kind"] for item in items] == ["you", "work", "you", "phase"] + ["work"] * (len(items) > 4)
    assert (items[0]["text"], items[2]["text"]) == ("Promo codes web steps", "Go on")
    assert {call_["state"] for call_ in items[1]["calls"]} >= {"ok", "failed", "stopped"}
    assert "hunter2" not in json.dumps(items)    # neither a command line nor an output is kept


def test_a_new_run_starts_its_own_conversation(server):
    start(server, "Promo codes web ask")
    ended(server)
    assert [item.get("text") for item in conversation(server)][:2] == ["Promo codes web ask", "Is the scope right?"]

    start(server, "Another feature")
    ended(server)
    assert [item.get("text") for item in conversation(server)] == ["Another feature"]


def restarted(server):
    return Launches(server.launcher.cfg, lambda change: None)


def test_a_restarted_server_shows_the_run_again(server):
    session = start(server, "Promo codes web ask steps")[1]["launch"]["id"]
    ended(server)

    again = restarted(server)

    assert (again.state()["id"], again.state()["question"]["question"]) == (session, "Is the scope right?")
    assert again.thread()["items"] == conversation(server)

    assert again.answer(session, "Yes")[0] == 202
    assert [item["seq"] for item in again.thread()["items"]] == sorted({item["seq"] for item in again.thread()["items"]})


def test_a_run_that_was_going_is_shown_as_stopped(server):
    start(server, "Promo codes web steps hang")
    deadline = time.monotonic() + 10
    while len(call(server)[1]["launch"]["steps"]) < 4 and time.monotonic() < deadline:
        time.sleep(0.05)

    state = restarted(server).state()

    assert state["state"] == "stopped" and not state["permissions"]
    assert "running" not in {step["state"] for step in state["steps"]} | {
        made["state"] for item in restarted(server).thread()["items"] for made in item.get("calls", [])}
    call(server, "POST", "/api/launch/stop", body={})


def test_what_is_saved_is_private_and_masked(server, monkeypatch):
    monkeypatch.setenv("QR_TEST_SECRET", "swordfish-42")
    server.launcher.settings.pass_env = ("QR_TEST_SECRET",)
    start(server, "Promo codes web swordfish-42")
    ended(server)

    saved = _saved.file(server.launcher.cfg)

    assert saved.stat().st_mode & 0o077 == 0 and "swordfish-42" not in saved.read_text(encoding="utf-8")


@pytest.mark.parametrize("content", ["{", "[]", '{"version": 1, "state": 4}'])
def test_a_file_that_cannot_be_used_is_ignored(server, content):
    saved = _saved.file(server.launcher.cfg)
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_text(content, encoding="utf-8")

    assert restarted(server).state() is None


def test_the_run_list_and_the_started_run_name_the_repository_and_branch(server):
    root = server.launcher.cfg.root
    subprocess.run(["git", "init", "-q", "-b", "qa/promo"], cwd=root, check=True)
    subprocess.run(["git", "remote", "add", "origin", "https://github.com/acme/promo.git"], cwd=root, check=True)
    start(server, "Promo codes web")

    state = ended(server)

    assert (state["repo"], state["branch"]) == ("acme/promo", "qa/promo")
    assert {(run["repo"], run["branch"], bool(run["active"])) for run in _runs.list_runs(server.launcher.cfg)} <= {
        ("acme/promo", "", True)}


def test_a_described_run_gets_arguments_and_keeps_the_words(server):
    status, value = start(server, "test PROJ-4 in web, the change is in acme/promo#7")
    assert status == 202, value

    state = ended(server)

    assert state["command"].endswith(" PROJ-4 web")
    assert conversation(server)[0]["text"] == "test PROJ-4 in web, the change is in acme/promo#7"


def test_a_finished_run_stays_beside_the_next_one(server):
    first = start(server, "Promo codes web")[1]["launch"]
    ended(server)
    second = start(server, "Checkout web")[1]["launch"]
    ended(server)

    listed = call(server)[1]["launches"]

    assert [run["key"] for run in listed] == [second["key"], first["key"]]
    shown = call(server, "GET", f"/api/launch?run={first['key']}")[1]["launch"]
    assert shown["command"].endswith("Promo codes web")
    items = call(server, "GET", f"/api/launch/thread?run={first['key']}")[1]["thread"]["items"]
    assert items[0]["text"] == "Promo codes web"
    assert [run["key"] for run in restarted(server).states()] == [second["key"], first["key"]]


def test_an_older_run_takes_a_message_and_keeps_its_key(server):
    first = start(server, "Promo codes web")[1]["launch"]
    ended(server)
    start(server, "Checkout web")
    ended(server)

    status, value = call(server, "POST", "/api/launch/answer", body={"id": first["id"], "answer": "Go on"})

    assert (status, value["launch"]["key"]) == (202, first["key"])
    assert ended(server)["key"] == first["key"]


def shown(server, key):
    return call(server, "GET", f"/api/launch?run={key}")[1]["launch"]


def test_a_run_started_meanwhile_is_queued_and_starts_in_turn(server):
    start(server, "Checkout web hang")
    second = start(server, "Search web")[1]["launch"]
    third = start(server, "Promo codes web")[1]["launch"]

    assert [second["state"], third["state"], second["resume"]] == ["queued", "queued", ""]
    status, _ = call(server, "POST", "/api/launch/answer", body={"id": second["id"], "answer": "Go on"})
    assert status == 409

    call(server, "POST", "/api/launch/stop", body={})

    assert ended(server)["key"] == third["key"]
    first_out, last_out = shown(server, second["key"]), shown(server, third["key"])
    assert (first_out["state"], last_out["state"]) == ("finished", "finished")
    assert f"--session-id {second['id']}" in first_out["message"] and first_out["started"] <= last_out["started"]


def test_a_message_sent_meanwhile_is_queued(server):
    first = start(server, "Promo codes web")[1]["launch"]
    ended(server)
    start(server, "Checkout web hang")

    status, value = call(server, "POST", "/api/launch/answer", body={"id": first["id"], "answer": "Go on"})

    assert (status, value["launch"]["state"]) == (202, "queued")
    call(server, "POST", "/api/launch/stop", body={})
    deadline = time.monotonic() + 20
    while (state := shown(server, first["key"]))["state"] != "finished" and time.monotonic() < deadline:
        time.sleep(0.05)
    assert f"--resume {first['id']}" in state["message"] and "Go on" in state["message"]


def test_a_queued_run_can_be_removed_and_a_message_then_starts_it(server):
    running = start(server, "Checkout web hang")[1]["launch"]
    waiting = start(server, "Search web")[1]["launch"]

    removed = call(server, "POST", "/api/launch/stop", body={"id": waiting["id"]})[1]["launch"]

    assert (removed["state"], removed["resume"]) == ("stopped", "")
    assert shown(server, running["key"])["state"] == "running"
    call(server, "POST", "/api/launch/stop", body={})
    deadline = time.monotonic() + 20
    while shown(server, running["key"])["state"] == "running" and time.monotonic() < deadline:
        time.sleep(0.05)
    assert call(server, "POST", "/api/launch/answer", body={"id": waiting["id"], "answer": "Go"})[0] == 202
    out = ended(server)["message"]
    assert f"--session-id {waiting['id']}" in out and "Search web" in out


def test_a_queued_run_does_not_start_by_itself_after_a_restart(server):
    start(server, "Checkout web hang")
    waiting = start(server, "Search web")[1]["launch"]

    again = restarted(server)

    state = again.state(waiting["key"])
    assert (state["state"], state["resume"]) == ("stopped", "") and "queued" in state["message"]
    call(server, "POST", "/api/launch/stop", body={"id": waiting["id"]})
    call(server, "POST", "/api/launch/stop", body={})


def test_a_run_saved_by_the_version_before_is_shown(server):
    start(server, "Promo codes web")
    ended(server)
    saved = _saved.file(server.launcher.cfg)
    one = json.loads(saved.read_text(encoding="utf-8"))["runs"][0]
    del one["key"]
    saved.write_text(json.dumps({"version": 1, **one}), encoding="utf-8")

    assert restarted(server).state()["key"] == one["state"]["id"]


def test_a_message_written_while_a_session_runs_goes_when_it_ends(server, monkeypatch):
    monkeypatch.setattr(_launch.Launcher, "_takes", lambda self, state: bool(state.get("later")))
    session = start(server, "Promo codes wait")[1]["launch"]["id"]

    assert answer(server, session, "Skip card two")[0] == 202
    status, value = answer(server, session, "and card three")

    assert (status, value["launch"]["state"], value["launch"]["later"]) == (202, "running", "Skip card two\nand card three")
    (server.cfg.root / "go").touch()
    deadline = time.monotonic() + 20
    while not (state := ended(server)).get("sent") and time.monotonic() < deadline:
        time.sleep(0.05)
    assert state["sent"] == "Skip card two\nand card three" and f"--resume {session}" in state["message"]
    assert "later" not in state


def test_a_kept_message_stays_when_the_session_closed_nothing(server):
    session = start(server, "Promo codes wait")[1]["launch"]["id"]
    answer(server, session, "Go on")
    (server.cfg.root / "go").touch()

    state = ended(server)

    assert (state["state"], state["later"], state["sent"]) == ("finished", "Go on", "")


def test_a_kept_message_never_answers_a_question(server):
    session = start(server, "ask wait")[1]["launch"]["id"]
    answer(server, session, "Yes")
    (server.cfg.root / "go").touch()

    state = ended(server)

    assert state["question"] and state["later"] == "Yes" and state["sent"] == ""
    assert answer(server, session, "Yes")[0] == 202
    assert "later" not in ended(server)


def test_a_kept_message_stays_after_stop_and_can_be_removed(server):
    session = start(server, "Checkout web hang")[1]["launch"]["id"]
    drop = lambda: call(server, "POST", "/api/launch/drop", body={"id": session})[0]    # noqa: E731
    assert drop() == 409
    answer(server, session, "Go on")

    call(server, "POST", "/api/launch/stop", body={})

    assert ended(server)["later"] == "Go on"
    assert drop() == 200
    assert "later" not in call(server)[1]["launch"]


def test_a_running_session_takes_no_files(server):
    session = start(server, "Checkout web hang")[1]["launch"]["id"]

    body = {"id": session, "answer": "See this", "files": [{"name": "a.txt", "data": "aGk="}]}

    assert call(server, "POST", "/api/launch/answer", body=body)[0] == 400


def test_a_stopped_session_can_be_told_to_go_on(server):
    session = start(server, "Checkout web hang")[1]["launch"]["id"]
    assert not call(server)[1]["launch"]["can_continue"]

    call(server, "POST", "/api/launch/stop", body={})

    assert ended(server)["can_continue"] is True
    assert answer(server, session, "Continue from where you stopped.")[0] == 202


def test_an_open_gate_offers_no_continue(server, monkeypatch):
    monkeypatch.setattr(_launch.Launcher, "_gate_open", lambda self, session: True)
    start(server, "Checkout web hang")

    call(server, "POST", "/api/launch/stop", body={})

    assert ended(server)["can_continue"] is False


@pytest.mark.parametrize(("typed", "line"), [
    ("automate tc 1.1", "automate KEY-4 TC-1.1"),
    ("Automate TC-1.1, TC-2.3 and tc2.4", "automate KEY-4 TC-1.1 TC-2.3 TC-2.4"),
    ("automate KEY-9", "automate KEY-9"),
    ("automate KEY-4 tc-1.1 --lang python", "automate KEY-4 TC-1.1 --lang python"),
    ("automate everything", ""),
    ("automate the login tests", ""),
    ("please automate tc 1.1", ""),
])
def test_a_message_that_asks_for_tests_is_read_as_the_command(typed, line):
    assert _launch.automate_line(typed, "KEY-4", strict=True) == line


def test_without_a_feature_there_is_nothing_to_automate():
    assert _launch.automate_line("automate tc 1.1", strict=True) == ""


def test_an_archived_run_leaves_the_default_view_and_comes_back(server):
    key = start(server, "Promo codes web")[1]["launch"]["key"]
    ended(server)

    assert call(server, "POST", "/api/launch/archive", {"id": key, "archived": True}) == (200, {})
    found = call(server)[1]
    assert found["archived"] == [key] and found["launch"] is None and len(found["launches"]) == 1

    assert call(server, "POST", "/api/launch/archive", {"id": key, "archived": False}) == (200, {})
    assert call(server)[1]["launch"]["key"] == key


def test_a_deleted_run_is_gone_after_a_restart(server):
    key = start(server, "Promo codes web")[1]["launch"]["key"]
    ended(server)
    call(server, "POST", "/api/launch/archive", {"id": key, "archived": True})

    assert call(server, "POST", "/api/launch/delete", {"id": key}) == (200, {})

    found = call(server)[1]
    assert found["launches"] == [] and found["archived"] == []
    assert Launches(server.launcher.cfg, lambda change: None).states() == []


def test_a_running_run_is_not_deleted(server):
    key = start(server, "Promo codes hang")[1]["launch"]["key"]

    assert call(server, "POST", "/api/launch/delete", {"id": key})[0] == 409
    assert len(call(server)[1]["launches"]) == 1
    call(server, "POST", "/api/launch/stop", {})


def test_deleting_a_journal_keeps_the_documents_and_waits_for_a_quiet_one(server):
    cfg = server.launcher.cfg
    folder = cfg.abs(cfg.get("qa.runs"))
    folder.mkdir(parents=True, exist_ok=True)
    journal = folder / "2026-01-01-promo-web.md"
    journal.write_text("---\nstatus: closed\n---\n", encoding="utf-8")
    document = folder.parent / "kept.md"
    document.write_text("kept", encoding="utf-8")

    assert call(server, "POST", "/api/launch/delete", {"id": journal.stem})[0] == 409
    os.utime(journal, (0, 0))
    assert call(server, "POST", "/api/launch/delete", {"id": journal.stem}) == (200, {})
    assert not journal.exists() and document.exists()
    assert call(server, "POST", "/api/launch/delete", {"id": journal.stem})[0] == 404
    assert call(server, "POST", "/api/launch/delete", {"id": "../kept"})[0] == 404
