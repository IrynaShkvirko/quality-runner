"""The Capabilities page's facts, read from the plugin's own files."""
import http.client
import json
import threading

import pytest
from ui_server import UiServer

import _capabilities
import _config

TOKEN = "test-token"


@pytest.fixture
def cfg(tmp_path):
    (tmp_path / "quality-runner.toml").write_text('[models]\nstrong = "fable"\n', encoding="utf-8")
    return _config.load(start=tmp_path)


def test_the_plugin_is_listed_with_the_projects_models(cfg):
    found = _capabilities.capabilities(cfg)

    agents = {entry["name"]: dict(entry["facts"]) for entry in found["agents"]}
    skills = {entry["name"]: entry["description"] for entry in found["skills"]}
    assert list(skills) == ["automate", "quality-runner"]
    assert skills["quality-runner"].startswith("Phase-gated QA workflow")
    assert agents["rules-skeptic"]["Model"] == "fable (strong)"
    assert "Bash" in agents["rules-skeptic"]["Cannot use"]
    assert {"security-guard", "output-hygiene"} <= {entry["name"] for entry in found["guards"]}
    assert all(entry["description"] for entries in found.values() for entry in entries)


def test_an_agent_the_config_does_not_name_keeps_its_own_model_and_broken_files_are_left_out(cfg, tmp_path):
    (tmp_path / "plugin" / "agents").mkdir(parents=True)
    (tmp_path / "plugin" / "agents" / "helper.md").write_text("---\nname: helper\nmodel: haiku\n---\n", "utf-8")
    (tmp_path / "plugin" / "agents" / "notes.md").write_text("no frontmatter", "utf-8")

    found = _capabilities.capabilities(cfg, tmp_path / "plugin")

    assert found["agents"] == [{"name": "helper", "description": "",
                                "facts": [["Model", "haiku"], ["Cannot use", "nothing"]]}]
    assert found["skills"] == found["guards"] == []


def test_the_page_needs_the_token(cfg):
    server = UiServer(port=0, token=TOKEN, cfg=cfg)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    try:
        for token, status in ((TOKEN, 200), ("wrong", 401)):
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=20)
            connection.request("GET", "/api/capabilities", headers={"Authorization": f"Bearer {token}"})
            response = connection.getresponse()
            body = json.loads(response.read())
            connection.close()
            assert response.status == status
            assert ("agents" in body) is (status == 200)
    finally:
        server.shutdown()
        server.server_close()
