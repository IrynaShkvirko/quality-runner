"""A local HTTP server that records what it receives (for the HTTP helper and the telemetry exporter)."""
from __future__ import annotations

import http.server
import json
import logging
import socket
import threading

log = logging.getLogger("qr.tests.http")


class RecordingServer:
    """GET /missing -> 404, other GETs -> 200 "hello"; POST -> 200, or 500 for a path ending /fail/v1/traces.
    `requests` holds (path, content type, X-Token header, body) of every POST."""

    def __init__(self):
        self.requests: list[tuple] = []
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(404 if self.path == "/missing" else 200)
                self.end_headers()
                self.wfile.write(b"hello")

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                server.requests.append((self.path, self.headers.get("Content-Type"), self.headers.get("X-Token"), body))
                log.info("POST %s (%d bytes)", self.path, len(body))
                self.send_response(500 if self.path == "/fail/v1/traces" else 200)
                self.end_headers()

            def log_message(self, *args):
                pass

        self.httpd = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def paths(self) -> list[str]:
        return [request[0] for request in self.requests]

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


def free_port() -> int:
    """A local port nothing listens on (bound, then released)."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class OtlpReceiver:
    """An OTLP/HTTP endpoint: every POST is answered 200 `{}` and kept as (path, JSON body, Authorization header)."""

    def __init__(self):
        self.received: list[tuple] = []
        received = self.received

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                received.append((self.path, json.loads(body), self.headers.get("Authorization")))
                log.info("OTLP POST %s", self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *args):
                pass

        self.httpd = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def paths(self) -> list[str]:
        return [path for path, _, _ in self.received]

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


class LoginApi:
    """A tiny API under test: POST /api/admin/login -> {"token": "tok-123"} for password s3cret (401 otherwise);
    GET /api/me needs `Authorization: Bearer tok-123`; GET /go?to=<url> redirects (an open redirect).
    `requests` holds (method, path, email or Authorization header)."""

    def __init__(self):
        self.requests: list[tuple] = []
        requests = self.requests

        class Handler(http.server.BaseHTTPRequestHandler):
            def reply(self, code, payload):
                body = json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(("POST", self.path, body.get("email")))
                if body.get("password") == "s3cret":
                    self.reply(200, {"token": "tok-123"})
                else:
                    self.reply(401, {"error": "Invalid Credentials"})

            def do_GET(self):
                requests.append(("GET", self.path, self.headers.get("Authorization")))
                if self.path.startswith("/go?to="):
                    self.send_response(302)
                    self.send_header("Location", self.path[len("/go?to="):])
                    self.end_headers()
                    return
                if self.headers.get("Authorization") == "Bearer tok-123":
                    self.reply(200, {"email": "admin@x.test", "echo": "tok-123"})
                else:
                    self.reply(401, {"error": "no"})

            def log_message(self, *args):
                pass

        self.httpd = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def logins(self) -> int:
        return sum(1 for method, *_ in self.requests if method == "POST")

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
