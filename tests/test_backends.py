"""One HTTP helper (_http), the publish-target strategy (_publish), the telemetry exporter and the shared utc_now /
slug helpers."""
import re
import sys

import _common
import _config
import _http
import _publish
import pytest
from helpers import SCRIPTS
from support.http_server import free_port

PUBLISH_TARGETS = ('\n[[reports.publish]]\nname = "s3"\ncommand = "aws s3 cp {md} s3://b/{key}.md"\n'
                   '[[reports.publish]]\nname = "x"\nkind = "ftp"\n'
                   '[[reports.publish]]\nname = "bad"\ncommand = "cp {nope}"\n')


def test_a_status_is_an_answer(http_server):
    assert _http.request("GET", http_server.base + "/") == (200, b"hello")
    assert _http.request("GET", http_server.base + "/missing").status == 404     # an answer, not an error


def test_no_answer_raises():
    with pytest.raises(_http.Unreachable):
        _http.request("GET", f"http://127.0.0.1:{free_port()}/", timeout=2)


def test_send_json(http_server):
    _http.send_json(http_server.base + "/ok", {"a": 1})

    assert http_server.requests[0][:2] == ("/ok", "application/json")


def test_send_json_raises_on_error_status(http_server):
    with pytest.raises(_http.HttpError) as raised:
        _http.send_json(http_server.base + "/fail/v1/traces", {})

    assert raised.value.status == 500


def test_exporter_sends_traces_then_metrics_and_records(http_server, exporter):
    recorded = []
    exporter.send({"t": 1}, {"m": 1}, lambda: recorded.append(1))

    assert http_server.paths() == ["/v1/traces", "/v1/metrics"]
    assert (http_server.requests[0][2], recorded) == ("abc", [1])


def test_exporter_with_nothing_new_sends_metrics_only(http_server, exporter):
    exporter.send(None, {"m": 1})

    assert http_server.paths() == ["/v1/metrics"]


def test_a_failed_send_records_nothing(http_server, exporter):
    exporter.endpoint = http_server.base + "/fail"
    recorded = []
    with pytest.raises(_http.HttpError):
        exporter.send({"t": 1}, {"m": 1}, lambda: recorded.append(1))

    assert recorded == []


def test_command_target_fills_its_placeholders(config_for):
    publisher = _publish.target(config_for(PUBLISH_TARGETS), "s3")
    out = publisher.publish({}, {"md": "r.md", "json": "r.json", "key": "k", "feature": "f"}, dry=True)

    assert isinstance(publisher, _publish.CommandPublisher)
    assert out["command"] == ["aws", "s3", "cp", "r.md", "s3://b/k.md"]


@pytest.mark.parametrize(("name", "message"), [
    ("x", "kind 'ftp' is not supported .*known: command"),
    ("bad", "unknown placeholder"),                         # checked before anything runs
    ("nope", "no \\[\\[reports.publish\\]\\] target named 'nope'"),
], ids=["unknown-kind", "unknown-placeholder", "unknown-target"])
def test_target_errors(config_for, name, message):
    with pytest.raises(_config.ConfigError, match=message):
        _publish.target(config_for(PUBLISH_TARGETS), name)


def test_command_publisher_returns_last_url(config_for):
    cfg = config_for(f'\n[[reports.publish]]\nname = "echo"\ncommand = "{sys.executable} -c '
                     '\\"print(\'https://a/1\'); print(\'s3://b/{key}\')\\""\n')
    out = _publish.target(cfg, "echo").publish({}, {"md": "", "json": "", "key": "K", "feature": ""}, False)

    assert out["url"] == "s3://b/K"


def test_utc_now():
    assert re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$", _common.utc_now())


@pytest.mark.parametrize(("text", "options", "expected"), [
    (" Web / App ", {}, "Web-App"),
    ("///", {}, "none"),
    ("Кошик app", {"empty": "project", "unicode": True}, "Кошик-app"),
    ("Кошик", {"empty": "project"}, "project"),
])
def test_slug(text, options, expected):
    assert _common.slug(text, **options) == expected


def test_no_script_calls_urlopen_itself():
    hits = [path.name for path in SCRIPTS.rglob("*.py")
            if path.name != "_http.py" and re.search(r"\burlopen\(", path.read_text(encoding="utf-8"))]

    assert hits == []
