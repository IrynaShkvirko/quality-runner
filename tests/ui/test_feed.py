"""The live feed: every connected page hears of a change, and only with the token."""
import http.client
import json
import threading
import time

import _feed
import _runs
import pytest
from factories.qa_files import run_journal
from helpers import write
from ui_server import UiServer

import _config

TOKEN = "test-token"
RUN = "2026-08-06-orders-web"


@pytest.fixture
def cfg(project):
    return _config.load(start=project())


@pytest.fixture
def server(cfg):
    instance = UiServer(port=0, token=TOKEN, cfg=cfg)
    instance.watcher.stop()    # the tests look for changes themselves
    thread = threading.Thread(target=instance.serve_forever, daemon=True)
    thread.start()
    yield instance
    instance.shutdown()
    instance.server_close()


def connect(server, token=TOKEN):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
    connection.request("GET", "/api/stream", headers={"Authorization": f"Bearer {token}"})
    return connection.getresponse()


def message(response):
    """The lines of the next message, without the blank line that ends it."""
    lines = []
    while (line := response.fp.readline().decode().rstrip("\n")) != "":
        lines.append(line)
    return lines


def test_two_clients_receive_the_same_event(server, cfg):
    first, second = connect(server), connect(server)
    assert message(first) == message(second) == [": connected"]

    write(cfg.abs(cfg.get("qa.runs")) / f"{RUN}.md", run_journal())
    server.watcher.poll()

    event, data = message(first)
    assert [event, data] == message(second)
    assert event == "event: change"
    assert json.loads(data.removeprefix("data: ")) == {"runs": [RUN], "documents": False}


def test_the_stream_needs_the_token(server):
    assert connect(server, "wrong").status == 401


def test_stopping_the_server_ends_the_stream(server):
    response = connect(server)
    message(response)

    server.hub.close()

    assert response.read() == b""
    assert connect(server).status == 503


def test_a_closed_page_is_forgotten(server, monkeypatch):
    monkeypatch.setattr("ui_server.HEARTBEAT", 0.05)
    response = connect(server)
    message(response)
    response.close()

    deadline = time.monotonic() + 5
    while server.hub.size and time.monotonic() < deadline:
        time.sleep(0.05)
    assert server.hub.size == 0


def test_what_counts_as_a_change(cfg, project):
    hub = _feed.Hub()
    client = hub.subscribe()
    watcher = _feed.Watcher(hub, lambda: _runs.stamps(cfg))
    runs = cfg.abs(cfg.get("qa.runs"))

    watcher.poll()
    assert client.empty()
    write(runs / f"{RUN}.md", run_journal())
    watcher.poll()
    write(runs / f"{RUN}.events.jsonl", "{}\n")
    watcher.poll()
    write(cfg.base_dir("qa.feature_notes") / "rename.md", "note")
    watcher.poll()
    (runs / f"{RUN}.md").unlink()
    watcher.poll()

    assert [client.get_nowait() for _ in range(4)] == [
        {"runs": [RUN], "documents": False}, {"runs": [RUN], "documents": False},
        {"runs": [], "documents": True}, {"runs": [RUN], "documents": False}]


def test_a_client_that_stops_reading_is_dropped():
    hub = _feed.Hub()
    client = hub.subscribe()

    for number in range(_feed.BACKLOG + 1):
        hub.publish({"runs": [str(number)]})

    assert hub.size == 0
    assert client.get_nowait() is None


def test_there_is_a_limit_on_clients():
    hub = _feed.Hub()

    assert all(hub.subscribe() for _ in range(_feed.MAX_CLIENTS))
    assert hub.subscribe() is None
