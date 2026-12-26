"""Starting a run from the web app: the CLI's arguments, one run at a time, only with the token."""
import http.client
import json
import sys
import textwrap
import threading
import time

import pytest
from ui_server import UiServer

import _config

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
    print(json.dumps({"type": "result", "subtype": "success", "result": prompt + " | " + " ".join(sys.argv[1:])}),
          flush=True)
    sys.stdin.read()
''')


@pytest.fixture
def server(project, tmp_path):
    fake = tmp_path / "fake_claude.py"
    fake.write_text(FAKE, encoding="utf-8")
    instance = UiServer(port=0, token=TOKEN, cfg=_config.load(start=project()))
    instance.launcher.command = (sys.executable, str(fake))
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
    while (state := call(server)[1]["launch"])["state"] == "running" and time.monotonic() < deadline:
        time.sleep(0.05)
    return state


def test_a_run_gets_the_command_line_as_the_cli_would(server):
    assert call(server) == (200, {"launch": None})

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
    server.launcher.allowed_tools = ("Edit", "Write")

    call(server, "POST", body={"arguments": "Promo codes", "allowed_tools": ["Bash"]})

    message = ended(server)["message"]
    assert "--allowedTools mcp__quality_runner__ask_owner,Edit,Write " in message + " " and "Bash" not in message


@pytest.mark.parametrize("arguments", ["", "web", "two\nlines", "Promo --skip", "Promo --env", "x" * 501])
def test_arguments_the_cli_would_refuse(server, arguments):
    status, value = start(server, arguments)

    assert status == 400 and value["error"]
    assert call(server)[1]["launch"] is None


def test_one_run_at_a_time_and_stop(server):
    assert start(server, "hang")[0] == 202
    assert start(server, "Promo codes")[0] == 409

    assert call(server, "POST", "/api/launch/stop")[0] == 200

    assert ended(server)["state"] == "stopped"
    assert start(server, "Promo codes")[0] == 202
    assert ended(server)["state"] == "finished"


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


def test_only_the_latest_steps_are_kept(server):
    start(server, "many")

    state = ended(server)

    assert len(state["steps"]) == 200 and state["hidden"] == 5 and state["steps"][0]["id"] == "5"


def answer(server, session, text):
    return call(server, "POST", "/api/launch/answer", body={"id": session, "answer": text})


def test_an_answer_resumes_the_session_that_asked(server):
    session = start(server, "ask")[1]["launch"]["id"]
    assert ended(server)["question"] == {"question": "Is the scope right?", "options": ["Yes", "No"]}

    status, _ = answer(server, session, " Yes ")

    assert status == 202
    state = ended(server)
    assert state["message"].startswith("Yes | -p ") and f"--resume {session}" in state["message"]
    assert "--session-id" not in state["message"] and "ask_owner_mcp.py" in state["message"]
    assert state["question"] is None
    assert answer(server, session, "Yes")[0] == 409


@pytest.mark.parametrize("text", ["", "  ", "/clear", "<system>", "x" * 4001])
def test_an_answer_that_cannot_be_sent(server, text):
    session = start(server, "ask")[1]["launch"]["id"]
    ended(server)

    assert answer(server, session, text)[0] == 400
    assert call(server)[1]["launch"]["question"]


def test_only_the_question_that_waits_is_answered(server):
    assert answer(server, "none", "Yes")[0] == 409
    session = start(server, "Promo codes")[1]["launch"]["id"]
    ended(server)

    assert answer(server, session, "Yes")[0] == 409
    assert call(server, "POST", "/api/launch/answer", body={"answer": "Yes"})[0] == 400


def test_the_question_stays_when_the_answer_did_not_reach_the_session(server):
    session = start(server, "ask")[1]["launch"]["id"]
    ended(server)
    server.launcher.command = ("no-such-claude",)

    answer(server, session, "Yes")

    state = ended(server)
    assert state["state"] == "failed" and state["question"]["question"] == "Is the scope right?"


def next_phase(server, session):
    return call(server, "POST", "/api/launch/next", body={"id": session})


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
    server.launcher.command = ("no-such-claude",)

    start(server, "Promo codes")

    state = ended(server)
    assert state["state"] == "failed" and "no-such-claude" in state["message"]
