"""The Config & limits page's facts."""
import http.client
import json
import threading

import pytest
from ui_server import UiServer

import _config

TOKEN = "test-token"
TOML = '''
[project]
name = "Shop"
terms = "postgres://admin:hunter2@db/shop"

[tracker]
create = "curl -H 'Authorization: Bearer hunter2hunter2' https://x?token=hunter2"

[pricing]
budget_per_run = 5
'''


@pytest.fixture
def server(tmp_path):
    (tmp_path / "quality-runner.toml").write_text(TOML, encoding="utf-8")
    instance = UiServer(port=0, token=TOKEN, cfg=_config.load(start=tmp_path))
    instance.launcher.settings.allowed_tools = ("Write",)
    threading.Thread(target=instance.serve_forever, args=(0.01,), daemon=True).start()
    yield instance
    instance.shutdown()
    instance.server_close()


def get(server, token=TOKEN):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=20)
    connection.request("GET", "/api/config", headers={"Authorization": f"Bearer {token}"})
    response = connection.getresponse()
    body = response.read().decode()
    connection.close()
    return response.status, body


def test_the_limits_the_file_and_its_defaults_are_shown_without_secrets(server):
    status, body = get(server)

    found = json.loads(body)
    limits = {name: value for name, value, _ in found["limits"]}
    rows = {row["key"]: row for section in found["sections"] if section["name"] == "project" for row in section["rows"]}
    assert status == 200 and found["error"] == ""
    assert limits["pricing.budget_per_run"] == "5 USD" and limits["pricing.budget_per_phase"] == "no limit"
    assert ["Tools allowed by --allow-tool", "Write"] in found["web"]
    assert rows["name"] == {"key": "name", "value": "Shop", "set": True}
    assert rows["language"]["set"] is False
    assert "hunter2" not in body
    assert get(server, token="wrong")[0] == 401


def test_an_edit_shows_and_a_broken_file_says_so(server):
    server.cfg.file.write_text("[pricing]\nbudget_per_run = 9\n", encoding="utf-8")
    assert "9 USD" in get(server)[1]

    server.cfg.file.write_text("not toml [", encoding="utf-8")
    found = json.loads(get(server)[1])

    assert "cannot parse" in found["error"] and found["limits"] == []
