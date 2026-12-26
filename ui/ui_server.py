#!/usr/bin/env python3
"""The local web UI server. It listens on 127.0.0.1 only and prints a token that every request must carry.

The token lives in this process's memory and on your terminal: it is not written to a file, put in a URL or passed to
the agent. Do not redirect this output to a file the agent can read.
"""
from __future__ import annotations

import argparse
import json
import logging
import secrets
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "quality-runner" / "scripts" / "lib"))

import _config
from _access import refusal
from _api import respond

HOST = "127.0.0.1"
DEFAULT_PORT = 8765

log = logging.getLogger(__name__)


class UiServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int = DEFAULT_PORT, token: str = "", cfg: _config.Config | None = None) -> None:
        super().__init__((HOST, port), Handler)
        self.token = token or secrets.token_urlsafe(32)
        self.cfg = cfg


class Handler(BaseHTTPRequestHandler):
    server: UiServer
    timeout = 30  # a client that sends half a request does not hold a thread for ever

    def _handle(self) -> None:
        refused = refusal(self.command, self.headers, self.server.token, self.server.server_port)
        if refused:
            status, reason = refused
            self._answer(status, {"error": reason})
        elif self.command in ("GET", "HEAD") and self.path == "/api/health":
            self._answer(200, {"ok": True})
        elif self.command in ("GET", "HEAD") and self.server.cfg is not None:
            self._answer(*respond(self.server.cfg, self.path))
        else:
            self._answer(404, {"error": "not found"})

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _handle

    def _answer(self, status: int, value: dict) -> None:
        body = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_message(self, template: str, *values: object) -> None:
        log.info(template, *values)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="quality-runner web UI server (127.0.0.1 only)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"port to listen on (default {DEFAULT_PORT})")
    parser.add_argument("--project", default=".", help="folder with quality-runner.toml (default: the current one)")
    args = parser.parse_args(argv)
    try:
        cfg = _config.load(start=args.project)
    except _config.ConfigError as error:
        parser.error(str(error))
    try:
        server = UiServer(args.port, cfg=cfg)
    except (OSError, OverflowError) as error:
        parser.error(f"cannot listen on {HOST}:{args.port}: {error}")
    with server:
        print(f"quality-runner UI: http://{HOST}:{server.server_port}\nToken: {server.token}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
