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
    assert "--allowedTools" not in state["message"] and "skip-permissions" not in state["message"]
    assert f"claude --resume {value['launch']['id']}" in state["resume"]


def test_tools_are_allowed_only_from_the_server_side(server):
    server.launcher.allowed_tools = ("Edit", "Write")

    call(server, "POST", body={"arguments": "Promo codes", "allowed_tools": ["Bash"]})

    message = ended(server)["message"]
    assert "--allowedTools Edit,Write" in message and "Bash" not in message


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
