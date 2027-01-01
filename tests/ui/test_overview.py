"""The Overview page's facts."""
import http.client
import json
import threading

import pytest
from ui_server import UiServer

import _config
import _overview

TOKEN = "test-token"


def write(folder, name, status, rows):
    (folder / f"{name}.md").write_text(f"# run\nstatus: {status}\n", encoding="utf-8")
    lines = [json.dumps(row) if isinstance(row, dict) else row for row in rows]
    (folder / f"{name}.events.jsonl").write_text("\n".join(lines), encoding="utf-8")


@pytest.fixture
def cfg(tmp_path):
    (tmp_path / "quality-runner.toml").write_text("[project]\n", encoding="utf-8")
    cfg = _config.load(start=tmp_path)
    folder = cfg.abs(cfg.get("qa.runs"))
    folder.mkdir(parents=True)
    spent = {"model": {"in": 1500}}
    write(folder, "2026-12-26-orders-web", "in-progress", [
        {"ts": "2026-12-26T10:00:00Z", "sid": "s", "ev": "turn", "usage": spent},
        {"ts": "2026-12-26T10:01:00Z", "sid": "s", "ev": "gate", "via": "gate", "ask": "Scope right?"},
        "not a row",
    ])
    write(folder, "2026-12-20-login-web", "closed", [
        {"ts": "2026-12-20T09:00:00Z", "sid": "t", "ev": "turn", "usage": spent},
        {"ts": "2026-12-20T09:01:00Z", "sid": "t", "ev": "commit", "subject": "P6: report"},
        {"ts": "2026-12-20T09:02:00Z", "sid": "t", "ev": "check", "script": "tc.py", "status": "pass"},
    ])
    return cfg


def test_open_runs_todays_tokens_and_the_events_newest_first(cfg):
    found = _overview.overview(cfg, today="2026-12-26")

    assert [(run["id"], run["waiting"]) for run in found["active"]] == [("2026-12-26-orders-web", True)]
    assert found["finished"] == 1
    assert found["tokens"] == "1.5k" and found["cost"] == ""
    assert [(entry["type"], entry["text"]) for entry in found["events"]] == [
        ("gate", "Scope right?"), ("phase", "P6: report")]


def test_the_page_needs_the_token(cfg):
    server = UiServer(port=0, token=TOKEN, cfg=cfg)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    try:
        for token, status in ((TOKEN, 200), ("wrong", 401)):
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=20)
            connection.request("GET", "/api/overview", headers={"Authorization": f"Bearer {token}"})
            response = connection.getresponse()
            body = json.loads(response.read())
            connection.close()
            assert response.status == status
            assert ("events" in body) is (status == 200)
    finally:
        server.shutdown()
        server.server_close()
