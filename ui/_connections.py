"""Are the tools a run leans on signed in? Asked of the tools themselves, in the run's folder and environment.

No check starts a model run. Nothing a tool prints is passed on as it is: only its state, a version, the account name
and the plan reach the page. Server addresses and commands can hold tokens, so they are never shown.

The page's part is adapted from jarvis-agent, ``engine/src/infrastructure/connections/claude-cli-probe.ts`` at commit
741cd75, Copyright (c) 2026 Ivan Lapa, MIT License.
"""
from __future__ import annotations

import json
import re
import subprocess
import threading
from collections.abc import Mapping
from datetime import UTC, datetime

import _config

TIMEOUT = 45.0    # seconds; `claude mcp list` starts every server it checks
NAMES = {"claude": "Claude CLI", "github": "GitHub", "jira": "Jira", "figma": "Figma", "playwright": "Playwright"}
# id -> words one of which names the MCP server
SERVERS = {"jira": ("atlassian", "jira"), "figma": ("figma",), "playwright": ("playwright",)}
CONFIG_KEYS = {"github": "context.github.read", "jira": "context.jira.read", "figma": "context.figma.read"}
_SERVER = re.compile(r"^(.+?): .* - (.+)$")
_ACCOUNT = re.compile(r"Logged in to (\S+) (?:account|as) (\S+)")


class Connections:
    def __init__(self, cfg: _config.Config, env: Mapping[str, str], claude_command: tuple[str, ...] = ("claude",),
                 gh_command: tuple[str, ...] = ("gh",)) -> None:
        self.cfg = cfg
        self.env = env
        self.claude_command = claude_command
        self.gh_command = gh_command
        self._lock = threading.Lock()    # one round of checks at a time, however many pages ask

    def check(self, only: str = "") -> list[dict] | None:
        """Every connection, or the one named; None for a name that is not a connection."""
        if only and only not in NAMES:
            return None
        wanted = [only] if only else list(NAMES)
        with self._lock:
            listed = self._servers() if any(name in SERVERS for name in wanted) else None
            found = []
            for name in wanted:
                if name == "claude":
                    status, summary, details = self._claude()
                elif name == "github":
                    status, summary, details = self._github()
                else:
                    status, summary, details = _server(name, listed)
                key = CONFIG_KEYS.get(name)
                if key:
                    details.append(("A run reads it through", str(self.cfg.get(key) or "none")))
                found.append({"id": name, "name": NAMES[name], "status": status, "summary": summary,
                              "details": details, "checked": datetime.now(UTC).isoformat(timespec="seconds")})
        return found

    def _run(self, command: tuple[str, ...]) -> tuple[int, str] | None:
        """``(exit code, everything printed)``, None when the program is missing or does not answer."""
        try:
            done = subprocess.run(command, cwd=self.cfg.root, env=dict(self.env), stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, errors="replace", timeout=TIMEOUT, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return done.returncode, done.stdout + done.stderr

    def _claude(self) -> tuple[str, str, list]:
        version = self._run((*self.claude_command, "--version"))
        if version is None or version[0] != 0:
            return "failed", "The claude command cannot be run. Install Claude Code.", []
        details = [("Version", (version[1].strip().splitlines() or ["unknown"])[-1])]
        answer = self._run((*self.claude_command, "auth", "status"))
        try:
            auth = json.loads(answer[1][answer[1].index("{"):answer[1].rindex("}") + 1]) if answer else None
        except ValueError:
            auth = None
        if not isinstance(auth, dict):
            return "warning", "Installed, but it does not say who is signed in.", details
        if auth.get("loggedIn") is not True:
            return "failed", "Not signed in. Run: claude auth login", details
        method = str(auth.get("authMethod") or "unknown")
        plan = str(auth.get("subscriptionType") or "").capitalize()
        details.append(("Login", method))
        if plan:
            details.append(("Plan", plan))
        if auth.get("loginExpiresAt"):
            details.append(("Expires", str(auth["loginExpiresAt"])[:10]))
        if method == "api_key":
            return "warning", "Signed in with an API key: runs are billed to the API.", details
        return "ok", f"Signed in · {plan}" if plan else "Signed in", details

    def _github(self) -> tuple[str, str, list]:
        answer = self._run((*self.gh_command, "auth", "status"))
        if answer is None:
            return "not_configured", "The gh command was not found.", []
        account = _ACCOUNT.search(answer[1])
        if answer[0] != 0 or not account:
            return "failed", "Not signed in. Run: gh auth login", []
        return "ok", "Signed in", [("Host", account[1]), ("Account", account[2])]

    def _servers(self) -> dict[str, str] | None:
        """``{server name: what the CLI says of it}``, None when the list cannot be read."""
        answer = self._run((*self.claude_command, "mcp", "list"))
        if answer is None or answer[0] != 0:
            return None
        found = (_SERVER.match(line.strip()) for line in answer[1].splitlines())
        return {match[1]: match[2].lstrip("- ") for match in found if match}


def _server(name: str, listed: dict[str, str] | None) -> tuple[str, str, list]:
    if listed is None:
        return "failed", "Claude Code could not list its MCP servers.", []
    matches = [(server, said) for server, said in listed.items()
               if any(word in server.lower() for word in SERVERS[name])]
    if not matches:
        return "not_configured", "No MCP server for it is set up in Claude Code.", []
    # With several, the one that works is the one a run can use.
    server, said = next((match for match in matches if "✓" in match[1]), matches[0])
    said = re.sub(r"^[^\w]+", "", said)
    if said.startswith("Connected"):
        return "ok", said, [("MCP server", server)]
    return "failed" if said.startswith("Failed") else "warning", said, [("MCP server", server)]
