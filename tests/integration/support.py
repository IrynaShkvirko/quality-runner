"""Support code for the integration tests: an MCP client, the guard and hook entry points, the agent runner.

Nothing here asserts. The tests call these as steps and keep the assertions to themselves.
"""
from __future__ import annotations

import importlib.util
import json
import logging
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import _common
import _config
import normalize
from helpers import REPO, run_script, script

from integration import factories
from integration.fake_mcp import FakeMcpServer

log = logging.getLogger("qr.integration")

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
SKILL = REPO / "skills" / "quality-runner"
ADAPTER = REPO / "adapters" / "claude-code"
SCRIPTED_AGENT = [sys.executable, str(HERE / "scripted_agent.py")]


def data_text(name: str) -> str:
    return (DATA / name).read_text(encoding="utf-8")


# -- MCP client -----------------------------------------------------------------------------------------------

@dataclass
class Reply:
    status: int
    body: dict | list | None
    headers: dict


class McpClient:
    """The JSON-RPC calls an MCP client makes over streamable HTTP."""

    def __init__(self, url: str, token: str = ""):
        self.url, self.token, self.next_id = url, token, 0

    def post(self, message: dict) -> Reply:
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(self.url, data=json.dumps(message).encode(), method="POST", headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                raw = response.read()
                return Reply(response.status, json.loads(raw) if raw else None, dict(response.headers))
        except urllib.error.HTTPError as error:
            raw = error.read()
            return Reply(error.code, json.loads(raw) if raw else None, dict(error.headers))

    def rpc(self, method: str, params: dict | None = None) -> Reply:
        self.next_id += 1
        return self.post(factories.jsonrpc(method, params, self.next_id))

    def result(self, method: str, params: dict | None = None) -> dict:
        reply = self.rpc(method, params)
        if reply.status != 200 or "result" not in (reply.body or {}):
            raise RuntimeError(f"{method}: HTTP {reply.status}: {reply.body}")
        return reply.body["result"]

    def initialize(self) -> McpClient:
        self.result("initialize", factories.initialize_params())
        return self

    def tools(self) -> dict[str, dict]:
        return {tool["name"]: tool for tool in self.result("tools/list")["tools"]}

    def call(self, tool: str, **arguments) -> tuple[bool, object]:
        """(is_error, decoded result) for one tools/call."""
        result = self.result("tools/call", {"name": tool, "arguments": arguments})
        text = result["content"][0]["text"]
        return result["isError"], (text if result["isError"] else json.loads(text))

    def jira_comment_pages(self, key: str, page_size: int = 100) -> list[dict]:
        """Every page of listJiraIssueComments, following startAt until isLast."""
        pages, start = [], 0
        while True:
            _, page = self.call("listJiraIssueComments", cloudId="acme", issueIdOrKey=key, startAt=start, maxResults=page_size)
            pages.append(page)
            if page["isLast"] or not page["comments"]:
                return pages
            start += len(page["comments"])

    def review_thread_pages(self, owner: str, repo: str, number: int) -> list[dict]:
        """Every page of pull_request_read get_review_comments, following endCursor."""
        pages, after = [], None
        while True:
            args = {"method": "get_review_comments", "owner": owner, "repo": repo, "pullNumber": number, "perPage": 100}
            if after:
                args["after"] = after
            _, page = self.call("pull_request_read", **args)
            pages.append(page)
            if not page["pageInfo"]["hasNextPage"]:
                return pages
            after = page["pageInfo"]["endCursor"]


# -- guard and hook ---------------------------------------------------------------------------------------------

def load_guard_module():
    spec = importlib.util.spec_from_file_location("security_guard_under_test", script("security-guard.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GuardHarness:
    """The security guard, deciding on the events the Claude Code adapter builds from hook payloads."""

    def __init__(self, root: Path):
        self.root = root
        self.module = load_guard_module()
        self.guard = self.module.Guard(_config.load_for_dir(None, str(root)))

    def event(self, payload: dict) -> dict:
        return normalize.to_event(payload, ts="2026-12-17T10:00:00Z")

    def decide(self, payload: dict) -> int:
        code = self.guard.decide(_common.Event(self.event(payload)))[0]
        log.debug("guard %s (%s) -> %s", payload["tool_name"], payload.get("agent_type") or "main", code)
        return code

    def host_allowed(self, host: str) -> bool:
        return self.guard.host_ok(host)


def pre_hook_decision(payload: dict, cwd: Path, env: dict) -> str:
    """`normalize.py pre` - the command hooks.json runs before every tool call: 'allow' or 'deny'."""
    proc_env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **env}
    proc_env.pop("QUALITY_RUNNER_CONFIG", None)
    completed = subprocess.run([sys.executable, str(ADAPTER / "normalize.py"), "pre"], input=json.dumps(payload),
                               capture_output=True, text=True, cwd=str(cwd), env=proc_env, timeout=60)
    if completed.returncode != 0:
        raise RuntimeError(f"normalize.py pre exited {completed.returncode}: {completed.stderr}")
    if not completed.stdout.strip():
        return "allow"
    return json.loads(completed.stdout)["hookSpecificOutput"]["permissionDecision"]


# -- setup.md entries and the secrets check -------------------------------------------------------------------

def setup_mcp_entries() -> list[dict]:
    """The `.mcp.json` snippets setup.md tells the agent to write, parsed."""
    text = (SKILL / "references" / "setup.md").read_text(encoding="utf-8")
    return [json.loads(block) for block in re.findall(r"```json\n(.*?)```", text, re.S) if "mcpServers" in block]


def setup_servers() -> dict[str, dict]:
    """Every server of every setup.md snippet, under a unique name."""
    servers = {}
    for entry in setup_mcp_entries():
        for name, server in entry["mcpServers"].items():
            servers[f"{name}-{len(servers)}"] = server
    return servers


def secrets_check(root: Path, servers: dict, env: dict) -> tuple[int, str]:
    (root / ".mcp.json").write_text(json.dumps(factories.mcp_json(servers), indent=2), encoding="utf-8")
    code, out, err = run_script("check-context.py", ["secrets"], cwd=root, env=env)
    return code, out + err


def check_context(root: Path, feature: str) -> tuple[int, str]:
    code, out, err = run_script("check-context.py", ["check", "--feature", feature], cwd=root)
    return code, out + err


# -- the agent run ----------------------------------------------------------------------------------------------

@dataclass
class AgentRun:
    root: Path
    jira: FakeMcpServer
    github: FakeMcpServer
    returncode: int
    output: str
    seconds: float
    result: str = ""                # the agent's last message (the CLI's JSON `result`), "" when there is none
    session_id: str = ""
    context_dir: Path = field(init=False)

    def __post_init__(self):
        self.context_dir = self.root / "qa-work" / "context"

    def context_files(self, feature: str) -> list[Path]:
        return sorted(self.context_dir.glob(f"{feature}*.md"))


def run_agent(cli: list[str], root: Path, jira: FakeMcpServer, github: FakeMcpServer, env: dict | None = None,
              prompt: str | None = None, session: str = "", resume: bool = False) -> AgentRun:
    """Run an agent CLI headless in `root`, with `.mcp.json` pointing at the fake servers. `prompt` defaults to
    data/agent-prompt.txt (Phase 1 Step 0 for PROJ-12, then stop).

    One turn by default, not saved. With `session` (a UUID) the session is saved under that id so a later call with
    `resume=True` continues it: the next turn of a run that stopped at a gate."""
    mcp_json = root / ".mcp.json"
    if not resume:
        mcp_json.write_text(json.dumps(factories.mcp_json({"atlassian": factories.http_entry(jira.url),
                                                           "github": factories.http_entry(github.url)}), indent=2))
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    sessions = (["--resume", session] if resume else ["--session-id", session]) if session else ["--no-session-persistence"]
    command = [*cli, "-p", (prompt or data_text("agent-prompt.txt")).strip(), "--plugin-dir", str(REPO), "--mcp-config", str(mcp_json),
               "--strict-mcp-config", "--dangerously-skip-permissions", *sessions,
               "--output-format", "json", "--max-budget-usd", os.environ.get("QR_AGENT_BUDGET_USD", "3")]
    if os.environ.get("QR_AGENT_MODEL"):
        command += ["--model", os.environ["QR_AGENT_MODEL"]]
    log.info("agent start: %s in %s", Path(cli[-1]).name, root)
    started = time.monotonic()
    completed = subprocess.run(command, cwd=root, capture_output=True, text=True,
                               timeout=int(os.environ.get("QR_AGENT_TIMEOUT_S", "900")),
                               env={**os.environ, "QUALITY_RUNNER_CONFIG": str(root / "quality-runner.toml"), **(env or {})})
    seconds = time.monotonic() - started
    log.info("agent exit %s after %.1fs; jira calls %d, github calls %d", completed.returncode, seconds,
             len(jira.tool_calls()), len(github.tool_calls()))
    answer = _cli_result(completed.stdout)
    return AgentRun(root, jira, github, completed.returncode, completed.stdout[-4000:] + completed.stderr[-2000:], seconds,
                    str(answer.get("result") or ""), str(answer.get("session_id") or session))


def _cli_result(stdout: str) -> dict:
    """The CLI's `--output-format json` answer: its last JSON line ({"type": "result", "result": ..., "session_id": ...})."""
    for line in reversed(stdout.strip().splitlines()):
        try:
            answer = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(answer, dict):
            return answer
    return {}


def connection_status(context_text: str, source: str) -> str | None:
    """The Status cell of a source's row in the context file's ## Connections table."""
    match = re.search(rf"^\|\s*{re.escape(source)}\s*\|\s*([\w-]+)\s*\|", context_text, re.M)
    return match.group(1) if match else None


def write_tools_called(server: FakeMcpServer) -> list[str]:
    writes = {tool["name"] for tool in server.listed() if not tool["annotations"]["readOnlyHint"]}
    return [call["tool"] for call in server.tool_calls() if call["tool"] in writes]


def searched_repos(github: FakeMcpServer) -> set[str]:
    return {repo for call in github.tool_calls("search_pull_requests")
            for repo in re.findall(r"repo:(\S+)", call["arguments"].get("query", ""))}


def comment_starts(jira: FakeMcpServer, key: str) -> set[int]:
    return {int(call["arguments"].get("startAt") or 0) for call in jira.tool_calls("listJiraIssueComments")
            if str(call["arguments"].get("issueIdOrKey", "")).endswith(key)}


def review_thread_calls(github: FakeMcpServer, number: int) -> list[dict]:
    return [call for call in github.tool_calls("pull_request_read")
            if call["arguments"].get("method") == "get_review_comments" and call["arguments"].get("pullNumber") == number]
