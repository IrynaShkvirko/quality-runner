"""The connections page's checks, against stand-ins for claude and gh."""
import http.client
import json
import sys
import textwrap
import threading

import pytest
from ui_server import UiServer

import _config

TOKEN = "test-token"
CLAUDE = textwrap.dedent('''
    import json, sys
    args = sys.argv[1:]
    if args == ["--version"]:
        print("9.9.9 (Claude Code)")
    elif args == ["auth", "status"]:
        print(json.dumps({"loggedIn": True, "authMethod": "claude.ai", "subscriptionType": "pro",
                          "email": "someone@acme.test", "loginExpiresAt": "2027-01-17T00:00:00Z"}))
    else:
        print("Checking MCP server health…\\n")
        print("claude.ai Atlassian: https://mcp.example/sse?key=hunter2 - ✓ Connected")
        print("plugin:figma:figma: figma-mcp --token hunter2 - ✗ Failed to connect")
''')
GH_FAKE = "print('github.com\\n  ✓ Logged in to github.com account octo (keyring)\\n  - Token: gho_hunter2')"


@pytest.fixture
def server(tmp_path):
    (tmp_path / "quality-runner.toml").write_text('[context.jira]\nread = "tracker"\n', encoding="utf-8")
    instance = UiServer(port=0, token=TOKEN, cfg=_config.load(start=tmp_path))
    instance.connections.claude_command = (sys.executable, "-c", CLAUDE)
    instance.connections.gh_command = (sys.executable, "-c", GH_FAKE)
    threading.Thread(target=instance.serve_forever, args=(0.01,), daemon=True).start()
    yield instance
    instance.shutdown()
    instance.server_close()


def get(server, path, token=TOKEN):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=20)
    connection.request("GET", path, headers={"Authorization": f"Bearer {token}"})
    response = connection.getresponse()
    body = response.read().decode()
    connection.close()
    return response.status, body


def test_each_tool_is_asked_and_no_secret_reaches_the_page(server):
    status, body = get(server, "/api/connections")

    found = {entry["id"]: entry for entry in json.loads(body)["connections"]}
    assert status == 200
    assert [found[name]["status"] for name in ("claude", "github", "jira", "figma", "playwright")] == [
        "ok", "ok", "ok", "failed", "not_configured"]
    assert ["Plan", "Pro"] in found["claude"]["details"]
    assert ["Account", "octo"] in found["github"]["details"]
    assert ["A run reads it through", "tracker"] in found["jira"]["details"]
    assert "hunter2" not in body and "someone@acme.test" not in body


def test_one_can_be_checked_again(server):
    status, body = get(server, "/api/connections/github")

    assert status == 200 and [entry["id"] for entry in json.loads(body)["connections"]] == ["github"]
    assert get(server, "/api/connections/nothing")[0] == 404
    assert get(server, "/api/connections", token="wrong")[0] == 401


def test_a_missing_program_is_said_so(server):
    server.connections.claude_command = server.connections.gh_command = ("no-such-program",)

    found = {entry["id"]: entry["status"] for entry in json.loads(get(server, "/api/connections")[1])["connections"]}

    assert found == {"claude": "failed", "github": "not_configured", "jira": "failed", "figma": "failed",
                     "playwright": "failed"}
