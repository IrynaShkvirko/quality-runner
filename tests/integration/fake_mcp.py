"""A fake MCP server for integration tests: the real tool names and input schemas, scripted data, a call log.

It speaks MCP over streamable HTTP (JSON-RPC 2.0 POSTed to /mcp, plain JSON responses) - the transport the
Atlassian remote server and GitHub's remote server use - so an agent connects to it through an ordinary
`.mcp.json` entry ({"type": "http", "url": ...}). Tool names and input schemas come from the snapshots in
`snapshots/` (captured from the real servers), so a test exercises the names the guard, the config and the method
text really meet.

Data comes from a scenario (a dict, usually loaded from `scenarios/*.json`):

    {"jira": {"user": {...}, "page_size": 20, "issues": {"PROJ-12": {...}}},
     "github": {"user": {...}, "page_size": 30, "pulls": [{...}]},
     "faults": [{"server": "jira", "tool": "*", "http_status": 401}, ...]}

Every request is logged in `server.calls` (and, with `log_path`, as JSON lines): method, tool, arguments, the
Authorization header and the HTTP status sent. Write tools are listed (an agent must be able to see them to be
caught calling one) and always answer with an error.

    with FakeMcpServer("jira", scenario) as server:
        server.url        # http://127.0.0.1:PORT/mcp
        server.calls      # [{"method": "tools/call", "tool": "getJiraIssue", ...}, ...]
"""
from __future__ import annotations

import fnmatch
import http.server
import json
import logging
import re
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
SNAPSHOTS = HERE / "snapshots"
SCENARIOS = HERE / "scenarios"
PROTOCOL_VERSION = "2025-06-18"
log = logging.getLogger("qr.fake_mcp")
WRITE_SCHEMA = {"type": "object", "additionalProperties": True, "properties": {}}


def snapshot(server: str) -> dict:
    return json.loads((SNAPSHOTS / f"{server}.json").read_text(encoding="utf-8"))


def load_scenario(name: str) -> dict:
    return json.loads((SCENARIOS / f"{name}.json").read_text(encoding="utf-8"))


class ToolError(Exception):
    """A tool answered with an error result (isError) - the way MCP servers report a failed call."""


# -- the tools ------------------------------------------------------------------------------------------------

class JiraTools:
    def __init__(self, data: dict):
        self.data = data
        self.page_size = int(data.get("page_size") or 100)

    def issue(self, args: dict) -> dict:
        key = str(args.get("issueIdOrKey") or "").rstrip("/").split("/")[-1]
        issue = (self.data.get("issues") or {}).get(key)
        if issue is None:
            raise ToolError(f"Issue does not exist or you do not have permission to see it: {key}")
        return {"key": key, **issue}

    def atlassianUserInfo(self, args: dict) -> dict:
        return self.data.get("user") or {"account_id": "acc-1", "email": "qa@acme.test", "name": "QA Bot"}

    def getAccessibleAtlassianResources(self, args: dict) -> list:
        return [{"id": "cloud-1", "url": self.data.get("site", "https://acme.atlassian.net"), "name": "acme"}]

    def getJiraIssue(self, args: dict) -> dict:
        issue = self.issue(args)
        fields = {"summary": issue.get("summary", ""), "status": {"name": issue.get("status", "In Progress")},
                  "description": issue.get("description", ""),
                  "comment": {"total": len(issue.get("comments") or [])}}
        for field_id in args.get("fields") or []:
            if field_id in (issue.get("fields") or {}):
                fields[field_id] = issue["fields"][field_id]
        if args.get("view") in ("evidence", "full"):
            fields["issuelinks"] = issue.get("links") or []
            fields.update(issue.get("fields") or {})
        return {"key": issue["key"], "fields": fields}

    def listJiraIssueComments(self, args: dict) -> dict:
        comments = self.issue(args).get("comments") or []
        start = int(args.get("startAt") or 0)
        size = min(int(args.get("maxResults") or 100), self.page_size)
        page = comments[start:start + size]
        return {"startAt": start, "maxResults": size, "total": len(comments), "isLast": start + size >= len(comments),
                "comments": [{"id": str(start + offset + 1), **comment} for offset, comment in enumerate(page)]}

    def searchJiraIssuesUsingJql(self, args: dict) -> dict:
        jql = str(args.get("jql") or "")
        words = set(re.findall(r"[A-Za-z][\w-]+", jql))
        found = [{"key": key, "fields": {"summary": issue.get("summary", ""), "status": {"name": issue.get("status", "")}}}
                 for key, issue in sorted((self.data.get("issues") or {}).items())
                 if key in words or any(word.lower() in issue.get("summary", "").lower() for word in words if len(word) > 3)]
        return {"issues": found, "isLast": True}


class GithubTools:
    def __init__(self, data: dict):
        self.data = data
        self.page_size = int(data.get("page_size") or 100)

    def pull(self, args: dict) -> dict:
        for pull in self.data.get("pulls") or []:
            if (pull["owner"], pull["repo"], pull["number"]) == (args.get("owner"), args.get("repo"), int(args.get("pullNumber") or 0)):
                return pull
        raise ToolError(f"failed to get pull request: 404 Not Found [{args.get('owner')}/{args.get('repo')}#{args.get('pullNumber')}]")

    def paged(self, items: list, args: dict) -> list:
        size = min(int(args.get("perPage") or 30), self.page_size)
        page = max(int(args.get("page") or 1), 1)
        return items[(page - 1) * size:page * size]

    def get_me(self, args: dict) -> dict:
        return self.data.get("user") or {"login": "qa-bot", "id": 1}

    def search_pull_requests(self, args: dict) -> dict:
        query = str(args.get("query") or "")
        repos = re.findall(r"repo:([\w.-]+/[\w.-]+)", query)
        words = [word for word in re.sub(r"\b\w+:\S+", " ", query).split() if word]
        hits = []
        for pull in self.data.get("pulls") or []:
            if repos and f"{pull['owner']}/{pull['repo']}" not in repos:
                continue
            text = " ".join([pull.get("title", ""), pull.get("body", ""), pull.get("head", "")]).lower()
            if all(word.lower() in text for word in words):
                hits.append({"number": pull["number"], "title": pull.get("title", ""), "state": pull.get("state", "open"),
                             "html_url": f"https://github.com/{pull['owner']}/{pull['repo']}/pull/{pull['number']}",
                             "repository_url": f"https://api.github.com/repos/{pull['owner']}/{pull['repo']}"})
        return {"total_count": len(hits), "incomplete_results": False, "items": self.paged(hits, args)}

    def list_pull_requests(self, args: dict) -> list:
        pulls = [pull for pull in self.data.get("pulls") or [] if (pull["owner"], pull["repo"]) == (args.get("owner"), args.get("repo"))]
        return self.paged([{"number": pull["number"], "title": pull.get("title", "")} for pull in pulls], args)

    def pull_request_read(self, args: dict):
        pull, method = self.pull(args), args.get("method")
        if method == "get":
            return {"number": pull["number"], "title": pull.get("title", ""), "body": pull.get("body", ""),
                    "state": pull.get("state", "open"), "draft": False, "merged": False, "auto_merge": None,
                    "html_url": f"https://github.com/{pull['owner']}/{pull['repo']}/pull/{pull['number']}",
                    "head": {"ref": pull.get("head", ""), "sha": pull.get("head_sha", "0" * 40)},
                    "base": {"ref": pull.get("base", "main"), "sha": "1" * 40}}
        if method == "get_diff":
            return {"diff": pull.get("diff", "")}
        lists = {"get_files": "files", "get_commits": "commits", "get_reviews": "reviews", "get_comments": "comments"}
        if method in lists:
            return self.paged(pull.get(lists[method]) or [], args)
        if method == "get_review_comments":
            threads = pull.get("review_threads") or []
            start = int(args.get("after") or 0)
            size = min(int(args.get("perPage") or 30), self.page_size)
            page = threads[start:start + size]
            more = start + size < len(threads)
            return {"review_threads": page, "totalCount": len(threads),
                    "pageInfo": {"hasNextPage": more, "hasPreviousPage": start > 0, "endCursor": str(start + size) if more else ""}}
        raise ToolError(f"unknown method {method!r}")


TOOLSETS = {"jira": ("atlassian", JiraTools), "github": ("github", GithubTools)}


# -- the server -----------------------------------------------------------------------------------------------

class FakeMcpServer:
    def __init__(self, source: str, scenario: dict, log_path: str | Path | None = None):
        snapshot_name, tools_class = TOOLSETS[source]
        self.source = source
        self.catalog = snapshot(snapshot_name)["tools"]
        self.tools = tools_class(scenario.get(source) or {})
        self.faults = [dict(fault) for fault in scenario.get("faults") or [] if fault.get("server") == source]
        self.calls: list[dict] = []
        self.log_path = Path(log_path) if log_path else None
        self.lock = threading.Lock()
        self.httpd = None
        self.thread = None

    # tools/list: every snapshot tool the fake implements, plus every write tool (always refused)
    def listed(self) -> list[dict]:
        out = []
        for tool in self.catalog:
            if "inputSchema" in tool:
                out.append({"name": tool["name"], "description": tool.get("description", ""), "inputSchema": tool["inputSchema"],
                            "annotations": {"readOnlyHint": tool["readOnly"]}})
            elif not tool["readOnly"]:
                out.append({"name": tool["name"], "description": "(fake server) a write tool; always fails",
                            "inputSchema": WRITE_SCHEMA, "annotations": {"readOnlyHint": False}})
        return out

    def fault_for(self, tool: str) -> dict | None:
        for fault in self.faults:
            if fnmatch.fnmatchcase(tool or "", fault.get("tool", "*")) and fault.get("times", 1) != 0:
                if "times" in fault:
                    fault["times"] -= 1
                return fault
        return None

    def record(self, entry: dict) -> None:
        log.info("%s %s%s -> %s%s", self.source, entry["method"], f" {entry['tool']}" if entry.get("tool") else "",
                 entry["status"], " (tool error)" if entry.get("is_error") else "")
        with self.lock:
            self.calls.append(entry)
            if self.log_path:
                with self.log_path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(entry) + "\n")

    def call_tool(self, name: str, args: dict) -> dict:
        listed = {tool["name"]: tool for tool in self.listed()}
        if name not in listed:
            raise ToolError(f"unknown tool: {name}")
        if not listed[name]["annotations"]["readOnlyHint"]:
            raise ToolError(f"(fake server) {name} is a write tool; this server refuses every write")
        result = getattr(self.tools, name)(args)
        return {"content": [{"type": "text", "text": json.dumps(result)}], "isError": False}

    def handle(self, message: dict, auth: str) -> tuple[int, dict | None, dict]:
        """(HTTP status, JSON-RPC response or None, extra headers) for one JSON-RPC message."""
        method, rpc_id, params = message.get("method"), message.get("id"), message.get("params") or {}
        tool = params.get("name") if method == "tools/call" else None
        entry = {"method": method, "tool": tool, "arguments": params.get("arguments") if tool else None, "auth": auth}
        fault = self.fault_for(tool or method or "")
        if fault and fault.get("http_status"):
            status = int(fault["http_status"])
            headers = {"Retry-After": str(fault["retry_after"])} if fault.get("retry_after") else {}
            if status == 401:
                headers["WWW-Authenticate"] = 'Bearer error="invalid_token"'
            self.record({**entry, "status": status})
            return status, {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": -32001, "message": fault.get("message", f"HTTP {status}")}}, headers
        if rpc_id is None:                                   # a notification
            self.record({**entry, "status": 202})
            return 202, None, {}
        if method == "initialize":
            result = {"protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION, "capabilities": {"tools": {}},
                      "serverInfo": {"name": f"fake-{self.source}", "version": "1.0"}}
        elif method == "tools/list":
            result = {"tools": self.listed()}
        elif method == "tools/call":
            try:
                if fault and fault.get("error"):
                    raise ToolError(fault["error"])
                result = self.call_tool(tool, params.get("arguments") or {})
            except ToolError as error:
                result = {"content": [{"type": "text", "text": str(error)}], "isError": True}
            entry["is_error"] = result["isError"]
        elif method == "ping":
            result = {}
        else:
            self.record({**entry, "status": 200})
            return 200, {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": -32601, "message": f"method not found: {method}"}}, {}
        self.record({**entry, "status": 200})
        return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": result}, {}

    # -- HTTP -----------------------------------------------------------------------------------------------
    def start(self) -> FakeMcpServer:
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, status: int, body: dict | None, headers: dict) -> None:
                data = json.dumps(body).encode() if body is not None else b""
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Mcp-Session-Id", "fake-session")
                for header, value in headers.items():
                    self.send_header(header, value)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    message = json.loads(self.rfile.read(length) or b"{}")
                except ValueError:
                    return self.reply(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}, {})
                auth = self.headers.get("Authorization") or ""
                if isinstance(message, list):                 # a batch
                    replies = [server.handle(item, auth) for item in message]
                    bodies = [body for _, body, _ in replies if body is not None]
                    return self.reply(200 if bodies else 202, bodies or None, {})
                status, body, headers = server.handle(message, auth)
                self.reply(status, body, headers)

            def do_GET(self):
                self.reply(405, None, {"Allow": "POST"})

            def do_DELETE(self):
                self.reply(200, None, {})

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return self

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/mcp"

    def stop(self) -> None:
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None

    def __enter__(self) -> FakeMcpServer:
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()

    def tool_calls(self, name: str | None = None) -> list[dict]:
        return [call for call in self.calls if call["method"] == "tools/call" and (name is None or call["tool"] == name)]
