"""Step 4: one HTTP helper (_http), the publish-target strategy (_publish), the telemetry exporter and the shared
utc_now / slug helpers."""
import http.server
import os
import re
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from helpers import LIB, make_project, SCRIPTS  # noqa: E402

sys.path.insert(0, str(LIB))
import _common  # noqa: E402
import _config  # noqa: E402
import _http  # noqa: E402
import _otel  # noqa: E402
import _publish  # noqa: E402


class Handler(http.server.BaseHTTPRequestHandler):
    seen: list = []

    def do_GET(self):
        self.send_response(404 if self.path == "/missing" else 200)
        self.end_headers()
        self.wfile.write(b"hello")

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        Handler.seen.append((self.path, self.headers.get("Content-Type"), self.headers.get("X-Token"), body))
        self.send_response(500 if self.path == "/fail/v1/traces" else 200)
        self.end_headers()

    def log_message(self, *args):
        pass


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        Handler.seen.clear()

    def test_status_is_an_answer_and_no_answer_raises(self):
        self.assertEqual(_http.request("GET", self.base + "/"), (200, b"hello"))
        self.assertEqual(_http.request("GET", self.base + "/missing").status, 404)     # an answer, not an error
        with self.assertRaises(_http.Unreachable):
            _http.request("GET", f"http://127.0.0.1:{free_port()}/", timeout=2)

    def test_send_json_raises_on_error_status(self):
        _http.send_json(self.base + "/ok", {"a": 1})
        self.assertEqual(Handler.seen[0][:2], ("/ok", "application/json"))
        with self.assertRaises(_http.HttpError) as raised:
            _http.send_json(self.base + "/fail/v1/traces", {})
        self.assertEqual(raised.exception.status, 500)

    def test_exporter_sends_traces_then_metrics_and_records(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = make_project(tmp_dir, f'\n[observability]\nendpoint = "{self.base}/"\nheaders_env = "QR_T_HDR"\n')
            cfg = _config.load(str(root / "quality-runner.toml"))
            os.environ["QR_T_HDR"] = "X-Token=abc"
            try:
                exporter = _otel.OtlpHttpExporter(cfg)
            finally:
                del os.environ["QR_T_HDR"]
            recorded = []
            exporter.send({"t": 1}, {"m": 1}, lambda: recorded.append(1))
            self.assertEqual([span[0] for span in Handler.seen], ["/v1/traces", "/v1/metrics"])
            self.assertEqual((Handler.seen[0][2], recorded), ("abc", [1]))
            Handler.seen.clear()
            exporter.send(None, {"m": 1})                                  # nothing new: metrics only
            self.assertEqual([span[0] for span in Handler.seen], ["/v1/metrics"])
            exporter.endpoint = self.base + "/fail"
            recorded.clear()
            with self.assertRaises(_http.HttpError):
                exporter.send({"t": 1}, {"m": 1}, lambda: recorded.append(1))
            self.assertEqual(recorded, [])                           # a failed send records nothing


class Publish(unittest.TestCase):
    def cfg(self, tmp_dir, tables: str):
        root = make_project(tmp_dir, "\n" + tables)
        return _config.load(str(root / "quality-runner.toml"))

    def test_kinds_and_errors(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = self.cfg(tmp_dir, '[[reports.publish]]\nname = "s3"\ncommand = "aws s3 cp {md} s3://b/{key}.md"\n'
                              '[[reports.publish]]\nname = "x"\nkind = "ftp"\n'
                              '[[reports.publish]]\nname = "bad"\ncommand = "cp {nope}"\n')
            pub = _publish.target(cfg, "s3")
            self.assertIsInstance(pub, _publish.CommandPublisher)
            out = pub.publish({}, {"md": "r.md", "json": "r.json", "key": "k", "feature": "f"}, dry=True)
            self.assertEqual(out["command"], ["aws", "s3", "cp", "r.md", "s3://b/k.md"])
            with self.assertRaisesRegex(_config.ConfigError, "kind 'ftp' is not supported .*known: command"):
                _publish.target(cfg, "x")
            with self.assertRaisesRegex(_config.ConfigError, "unknown placeholder"):
                _publish.target(cfg, "bad")                          # checked before anything runs
            with self.assertRaisesRegex(_config.ConfigError, "no \\[\\[reports.publish\\]\\] target named 'nope'"):
                _publish.target(cfg, "nope")

    def test_command_publisher_returns_last_url(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = self.cfg(tmp_dir, f'[[reports.publish]]\nname = "echo"\ncommand = "{sys.executable} -c '
                              '\\"print(\'https://a/1\'); print(\'s3://b/{key}\')\\""\n')
            out = _publish.target(cfg, "echo").publish({}, {"md": "", "json": "", "key": "K", "feature": ""}, False)
            self.assertEqual(out["url"], "s3://b/K")


class Helpers(unittest.TestCase):
    def test_utc_now_and_slug(self):
        self.assertRegex(_common.utc_now(), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(_common.slug(" Web / App "), "Web-App")
        self.assertEqual(_common.slug("///"), "none")
        self.assertEqual(_common.slug("Кошик app", empty="project", unicode=True), "Кошик-app")
        self.assertEqual(_common.slug("Кошик", empty="project"), "project")

    def test_no_script_calls_urlopen_itself(self):
        hits = [path.name for path in Path(SCRIPTS).rglob("*.py")
                if path.name != "_http.py" and re.search(r"\burlopen\(", path.read_text(encoding="utf-8"))]
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
