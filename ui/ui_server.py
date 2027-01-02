#!/usr/bin/env python3
"""The local web UI server. It listens on 127.0.0.1 only and prints a token that every API request must carry.

The token lives in this process's memory and on your terminal: it is not written to a file, put in a URL or passed to
the agent. Do not redirect this output to a file the agent can read.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import queue
import secrets
import signal
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "quality-runner" / "scripts" / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "adapters" / "claude-code"))

import _config
import _runs
import _saved
import _worktree
import _static
from _access import host_refusal, refusal
from _api import respond
from _attachments import MAX_BODY as MAX_LAUNCH_BODY
from _capabilities import capabilities
from _cli_runner import child_env
from _connections import Connections
from _feed import Hub, Watcher
from _launches import Launches
from _overview import overview
from _pulls import Pulls
from _settings import settings

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
MAX_BODY = 16 * 1024
MAX_PERMISSION_BODY = 80 * 1024    # ask_owner_mcp.py sends at most 64 KiB
MAX_PARALLEL = 4
HEARTBEAT = 15.0    # seconds; a comment line shows both ends that the stream is alive
WEB_ROOT = Path(__file__).resolve().parent / "web" / "dist"

log = logging.getLogger(__name__)


class UiServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int = DEFAULT_PORT, token: str = "", cfg: _config.Config | None = None,
                 web_root: Path = WEB_ROOT) -> None:
        super().__init__((HOST, port), Handler)
        self.token = token or secrets.token_urlsafe(32)
        self.cfg = cfg
        self.web_root = web_root
        self.hub = Hub()
        self.watcher = None
        self.launcher = None
        self.connections = None
        self.pulls = None
        if cfg is not None:
            self.launcher = Launches(cfg, self.hub.publish)
            self.launcher.settings.permission_url = f"http://{HOST}:{self.server_port}/api/permission"
            # Checked with the environment a run would get, so the page says what a run would find.
            self.connections = Connections(cfg, child_env(os.environ, self.launcher.settings.pass_env))
            saved = _saved.file(cfg)
            self.pulls = Pulls(cfg.root, self.connections.env, self.hub.publish,
                               store=saved.with_name(f"{saved.stem}-pulls.json"))
            self.launcher.pull_status = self.pulls.status
            self.pulls.start()
            self.watcher = Watcher(self.hub, lambda: _runs.stamps(cfg))
            self.watcher.start()

    def server_close(self) -> None:
        # Also reached when the port is taken, before the feed exists.
        if getattr(self, "launcher", None) is not None:
            self.launcher.close()    # a run left behind would go on with nobody watching
        if getattr(self, "watcher", None) is not None:
            self.watcher.stop()
        if getattr(self, "pulls", None) is not None:
            self.pulls.stop()
        if hasattr(self, "hub"):
            self.hub.close()
        super().server_close()


class Handler(BaseHTTPRequestHandler):
    server: UiServer
    timeout = 30  # a client that sends half a request does not hold a thread for ever

    def _handle(self) -> None:
        path = self.path.split("?", 1)[0]
        if self.command in ("GET", "HEAD") and path != "/api" and not path.startswith("/api/"):
            self._page()
            return
        if path == "/api/permission" and self.server.launcher is not None:
            self._permission()    # the run asks with its own ticket, not with the token
            return
        refused = refusal(self.command, self.headers, self.server.token, self.server.server_port)
        if refused:
            status, reason = refused
            self._answer(status, {"error": reason})
        elif self.command in ("GET", "HEAD") and self.path == "/api/health":
            self._answer(200, {"ok": True})
        elif self.command == "GET" and self.path == "/api/stream":
            self._stream()
        elif path in ("/api/launch", "/api/launch/console", "/api/launch/panel", "/api/launch/thread", "/api/launch/stop", "/api/launch/answer",
                      "/api/launch/next", "/api/launch/permission", "/api/launch/drop",
                      "/api/launch/archive", "/api/launch/delete") and self.server.launcher is not None:
            self._launch(path)
        elif self.command == "GET" and path == "/api/capabilities" and self.server.cfg is not None:
            self._answer(200, capabilities(self.server.cfg))
        elif self.command == "GET" and path == "/api/overview" and self.server.cfg is not None:
            self._answer(200, overview(self.server.cfg))
        elif self.command == "GET" and path == "/api/limits" and self.server.launcher is not None:
            self._answer(200, {**self.server.launcher.limits, "tokens": overview(self.server.cfg)["tokens"]})
        elif self.command == "GET" and path == "/api/config" and self.server.launcher is not None:
            self._answer(200, settings(self.server.cfg, self.server.launcher))
        elif self.command == "GET" and self.server.connections is not None and (
                path == "/api/connections" or path.startswith("/api/connections/")):
            found = self.server.connections.check(path.removeprefix("/api/connections").lstrip("/"))
            self._answer(*((404, {"error": "not found"}) if found is None else (200, {"connections": found})))
        elif self.command in ("GET", "HEAD") and self.server.cfg is not None:
            self._answer(*respond(self.server.cfg, self.path))
        else:
            self._answer(404, {"error": "not found"})

    def _stream(self) -> None:
        client = self.server.hub.subscribe()
        if client is None:
            self._answer(503, {"error": "too many open pages"})
            return
        try:
            self.close_connection = True
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(b": connected\n\n")
            while True:
                try:
                    event = client.get(timeout=HEARTBEAT)
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                    continue
                if event is None:
                    return
                self.wfile.write(f"event: change\ndata: {json.dumps(event)}\n\n".encode())
        except OSError:    # the page was closed
            return
        finally:
            self.server.hub.unsubscribe(client)

    def _launch(self, path: str) -> None:
        launcher = self.server.launcher
        key = parse_qs(urlsplit(self.path).query).get("run", [""])[0]    # which run a read is about
        if self.command == "GET" and path == "/api/launch":
            self._answer(200, {"launch": launcher.state(key) or launcher.state(), "launches": launcher.states(),
                               "gates": str(launcher.cfg.get("gates.mode")), "parallel": launcher.settings.parallel,
                               "archived": launcher.archived()})
        elif self.command == "GET" and path == "/api/launch/console":
            self._answer(200, {"console": launcher.console(key)})
        elif self.command == "GET" and path == "/api/launch/panel":
            self._answer(200, {"panel": launcher.panel(key)})
        elif self.command == "GET" and path == "/api/launch/thread":
            self._answer(200, {"thread": launcher.thread(key)})
        elif self.command == "POST" and path == "/api/launch/stop":
            session = self._body().get("id")
            run = launcher.stop(session if isinstance(session, str) else "")
            self._answer(200, {"launch": run.state() if run else launcher.state()})
        elif self.command == "POST" and path == "/api/launch/answer":
            body = self._body(MAX_LAUNCH_BODY)
            session, answer, files = body.get("id"), body.get("answer"), body.get("files", [])
            if isinstance(session, str) and isinstance(answer, str) and isinstance(files, list):
                self._answer(*launcher.answer(session, answer, files))
            else:
                self._answer(400, {"error": "send JSON with the run's id and the answer"})
        elif self.command == "POST" and path == "/api/launch/archive":
            body = self._body()
            name, archived = body.get("id"), body.get("archived")
            if isinstance(name, str) and isinstance(archived, bool):
                self._answer(*launcher.archive(name, archived))
            else:
                self._answer(400, {"error": "send JSON with the run's id and archived"})
        elif self.command == "POST" and path == "/api/launch/delete":
            name = self._body().get("id")
            self._answer(*launcher.remove(name if isinstance(name, str) else ""))
        elif self.command == "POST" and path == "/api/launch/drop":
            session = self._body().get("id")
            self._answer(*launcher.drop(session if isinstance(session, str) else ""))
        elif self.command == "POST" and path == "/api/launch/permission":
            body = self._body()
            session, request, allow = body.get("id"), body.get("request"), body.get("allow")
            every = body.get("all", False)
            if isinstance(session, str) and isinstance(request, str) and isinstance(allow, bool) \
                    and isinstance(every, bool):
                self._answer(*launcher.decide(session, request, allow, every))
            else:
                self._answer(400, {"error": "send JSON with the run's id, the request and allow"})
        elif self.command == "POST" and path == "/api/launch/next":
            body = self._body(MAX_LAUNCH_BODY)
            session, words, files = body.get("id"), body.get("message", ""), body.get("files", [])
            if isinstance(session, str) and isinstance(words, str) and isinstance(files, list):
                self._answer(*launcher.next_phase(session, words, files))
            else:
                self._answer(400, {"error": "send JSON with the run's id"})
        elif self.command == "POST":
            body = self._body(MAX_LAUNCH_BODY)
            arguments, notes, files = body.get("arguments"), body.get("notes", ""), body.get("files", [])
            if isinstance(arguments, str) and isinstance(notes, str) and isinstance(files, list):
                self._answer(*launcher.start(arguments, notes, files))
            else:
                self._answer(400, {"error": "send JSON with the arguments of the run command"})
        else:
            self._answer(404, {"error": "not found"})

    def _permission(self) -> None:
        running = [run for run in self.server.launcher.running() if run.ticket]
        if not running or self.command != "POST":
            self._answer(404, {"error": "not found"})
            return
        for run in running:    # each running session has a ticket of its own
            refused = refusal(self.command, self.headers, run.ticket, self.server.server_port)
            if not refused:
                break
        if refused:
            self._answer(refused[0], {"error": refused[1]})
            return
        body = self._body(MAX_PERMISSION_BODY)
        tool, given = body.get("tool"), body.get("input")
        if isinstance(tool, str) and isinstance(given, dict):
            decided = run.request_permission(tool, given)
            try:
                self._answer(200, decided)
            except OSError:    # the run was stopped while it waited
                self.close_connection = True
        else:
            self._answer(400, {"error": "send JSON with the tool and its input"})

    def _body(self, limit: int = MAX_BODY) -> dict:
        """The request's JSON object, {} when there is none or it is too large."""
        length = self.headers.get("Content-Length") or ""
        if not length.isdigit() or int(length) > limit:
            return {}
        try:
            value = json.loads(self.rfile.read(int(length)))
        except (ValueError, RecursionError):
            return {}
        return value if isinstance(value, dict) else {}

    def _page(self) -> None:
        refused = host_refusal(self.headers, self.server.server_port)
        if refused:
            self._answer(refused[0], {"error": refused[1]})
            return
        found = _static.find(self.server.web_root, self.path)
        if found:
            self._send(200, *found, {"Content-Security-Policy": _static.POLICY, "Referrer-Policy": "no-referrer"})
        else:
            self._answer(404, {"error": "not found"})

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _handle

    def _answer(self, status: int, value: dict) -> None:
        self._send(status, json.dumps(value).encode(), "application/json", {})

    def _send(self, status: int, body: bytes, kind: str, headers: dict[str, str]) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_message(self, template: str, *values: object) -> None:
        log.info(template, *values)


def _interrupt(number: int, frame: object) -> None:
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="quality-runner web UI server (127.0.0.1 only)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"port to listen on (default {DEFAULT_PORT})")
    parser.add_argument("--project", default=".", help="folder with quality-runner.toml (default: the current one)")
    parser.add_argument("--allow-tool", action="append", default=[], metavar="TOOL",
                        help="a tool a run started from the web app may use without asking, e.g. Edit (repeatable)")
    parser.add_argument("--pass-env", action="append", default=[], metavar="NAME",
                        help="an environment variable to hand to such a run, e.g. a tracker token (repeatable)")
    parser.add_argument("--parallel", type=int, default=1, metavar="N",
                        help=f"sessions at once, 1 to {MAX_PARALLEL} (default 1); above 1 each new run gets a git worktree")
    args = parser.parse_args(argv)
    try:
        cfg = _config.load(start=args.project)
    except _config.ConfigError as error:
        parser.error(str(error))
    if not 1 <= args.parallel <= MAX_PARALLEL:
        parser.error(f"--parallel takes 1 to {MAX_PARALLEL}")
    if args.parallel > 1 and (why := _worktree.problem(cfg)):
        parser.error(f"--parallel {args.parallel}: {why}")
    try:
        server = UiServer(args.port, cfg=cfg)
    except (OSError, OverflowError) as error:
        parser.error(f"cannot listen on {HOST}:{args.port}: {error}")
    server.launcher.settings.allowed_tools = tuple(args.allow_tool)
    server.launcher.settings.pass_env = tuple(args.pass_env)
    server.launcher.settings.parallel = args.parallel
    server.connections.env = child_env(os.environ, server.launcher.settings.pass_env)
    server.pulls.env = server.connections.env
    for number in (signal.SIGTERM, getattr(signal, "SIGHUP", signal.SIGTERM)):
        signal.signal(number, _interrupt)    # so that closing the terminal also stops a run
    with server:
        print(f"quality-runner UI: http://{HOST}:{server.server_port}\nToken: {server.token}", flush=True)
        if not (server.web_root / "index.html").is_file():
            print("The web app is not built, so only the API answers. Build it: npm --prefix ui/web ci && "
                  "npm --prefix ui/web run build", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
