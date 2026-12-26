"""A run's permission request: it waits for the human, and only the UI token answers it."""
import http.client
import json
import os
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest
from ui_server import UiServer

import _config

TOKEN = "test-token"
SERVER = str(Path(__file__).resolve().parents[2] / "adapters" / "claude-code" / "ask_owner_mcp.py")
# A claude that starts the MCP server it was given, asks it for permission and prints what it was told.
FAKE = textwrap.dedent('''
    import json, os, subprocess, sys
    json.loads(sys.stdin.readline())
    args = sys.argv[1:]
    server = json.loads(args[args.index("--mcp-config") + 1])["mcpServers"]["quality_runner"]
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
        "name": "approve", "arguments": {"tool_name": "Bash", "input": {"command": "touch x"}}}}
    child = subprocess.Popen([server["command"], *server["args"]], env={**os.environ, **server["env"]},
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    print(json.dumps(call), file=child.stdin, flush=True)
    told = json.loads(child.stdout.readline())["result"]["content"][0]["text"]
    tool = args[args.index("--permission-prompt-tool") + 1]
    print(json.dumps({"type": "result", "subtype": "success", "result": tool + " " + told}), flush=True)
    child.stdin.close()
    sys.stdin.read()
''')


@pytest.fixture
def server(project, tmp_path):
    fake = tmp_path / "fake_claude.py"
    fake.write_text(FAKE, encoding="utf-8")
    instance = UiServer(port=0, token=TOKEN, cfg=_config.load(start=project()))
    instance.launcher.command = (sys.executable, str(fake))
    instance.launcher.ask_permission = True
    thread = threading.Thread(target=instance.serve_forever, daemon=True)
    thread.start()
    yield instance
    instance.shutdown()
    instance.server_close()


def call(server, method, path, body=None, token=TOKEN):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=30)
    connection.request(method, path, body=None if body is None else json.dumps(body),
                       headers={"Authorization": f"Bearer {token}"})
    response = connection.getresponse()
    status, value = response.status, json.loads(response.read())
    connection.close()
    return status, value


def launch(server, until):
    deadline = time.monotonic() + 20
    while not until(state := call(server, "GET", "/api/launch")[1]["launch"]) and time.monotonic() < deadline:
        time.sleep(0.05)
    return state


def asked(server):
    call(server, "POST", "/api/launch", {"arguments": "Promo codes"})
    return launch(server, lambda state: state["permissions"])


def decide(server, state, allow, **options):
    body = {"id": state["id"], "request": state["permissions"][0]["id"], "allow": allow}
    return call(server, "POST", "/api/launch/permission", body, **options)


@pytest.mark.parametrize(("allow", "told"), [
    (True, {"behavior": "allow", "updatedInput": {"command": "touch x"}}),
    (False, {"behavior": "deny", "message": "the human denied this"}),
])
def test_a_request_waits_for_the_answer(server, allow, told):
    state = asked(server)
    assert [(entry["tool"], entry["input"]) for entry in state["permissions"]] == [("Bash", {"command": "touch x"})]
    assert state["state"] == "running"

    assert decide(server, state, allow)[0] == 200

    ended = launch(server, lambda state: state["state"] != "running")
    tool, answer = ended["message"].split(" ", 1)
    assert tool == "mcp__quality_runner__approve" and json.loads(answer) == told
    assert ended["permissions"] == [] and decide(server, state, allow)[0] == 409


def test_the_run_cannot_answer_itself(server):
    state = asked(server)

    assert decide(server, state, True, token=server.launcher.ticket)[0] == 401
    assert call(server, "GET", "/api/launch", token=server.launcher.ticket)[0] == 401
    assert call(server, "POST", "/api/permission", {"tool": "Bash", "input": {}}, token="wrong")[0] == 401


def test_no_ticket_no_request(server):
    assert call(server, "POST", "/api/permission", {"tool": "Bash", "input": {}}, token="")[0] == 404


def test_stop_ends_a_waiting_request(server):
    asked(server)

    call(server, "POST", "/api/launch/stop")

    state = launch(server, lambda state: state["state"] != "running" and not state["permissions"])
    assert state["state"] == "stopped" and state["permissions"] == [] and server.launcher.ticket == ""


def test_nobody_answering_is_a_denial(server):
    server.launcher.permission_timeout = 0.2

    call(server, "POST", "/api/launch", {"arguments": "Promo codes"})

    assert "nobody answered" in launch(server, lambda state: state["state"] != "running")["message"]


def test_approve_is_offered_only_to_a_web_run():
    listing = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n"
    plain = {name: value for name, value in os.environ.items() if not name.startswith("QR_")}

    def offered(env):
        done = subprocess.run([sys.executable, SERVER], input=listing, env=env, capture_output=True, text=True,
                              timeout=30, check=True)
        return [tool["name"] for tool in json.loads(done.stdout)["result"]["tools"]]

    assert offered(plain) == ["ask_owner"]
    assert offered({**plain, "QR_PERMISSION_URL": "http://127.0.0.1:1"}) == ["ask_owner", "approve"]
