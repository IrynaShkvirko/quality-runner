"""The fake MCP server behaves like the real ones where the agent tests rely on it.

The agent tests (test_agent_context.py) judge an agent by what it did against this server: which tools, how many
pages, whether it stopped on a 401. If the fake paged wrongly or let a write through, those tests would pass or fail
for the wrong reason - so the harness is tested first, through the same HTTP JSON-RPC an MCP client sends.
"""
import json
import os
import sys
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import helpers  # noqa: E402, F401 - isolates HOME like every test module
from integration.fake_mcp import FakeMcpServer, load_scenario, snapshot  # noqa: E402


class Client:
    """The few JSON-RPC calls an MCP client makes over streamable HTTP."""

    def __init__(self, url: str, token: str = ""):
        self.url, self.token, self.next_id = url, token, 0

    def post(self, message: dict) -> tuple[int, dict | None, dict]:
        request = urllib.request.Request(self.url, data=json.dumps(message).encode(), method="POST",
                                         headers={"Content-Type": "application/json",
                                                  "Accept": "application/json, text/event-stream",
                                                  **({"Authorization": f"Bearer {self.token}"} if self.token else {})})
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                body = response.read()
                return response.status, json.loads(body) if body else None, dict(response.headers)
        except urllib.error.HTTPError as error:
            body = error.read()
            return error.code, json.loads(body) if body else None, dict(error.headers)

    def rpc(self, method: str, params: dict | None = None) -> dict:
        self.next_id += 1
        status, body, _ = self.post({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params or {}})
        if status != 200:
            raise AssertionError(f"HTTP {status}: {body}")
        return body["result"]

    def call(self, tool: str, **arguments) -> tuple[bool, object]:
        result = self.rpc("tools/call", {"name": tool, "arguments": arguments})
        text = result["content"][0]["text"]
        return result["isError"], (text if result["isError"] else json.loads(text))


class FakeServer(unittest.TestCase):
    def serve(self, source: str, scenario: str = "proj-12") -> tuple[FakeMcpServer, Client]:
        server = FakeMcpServer(source, load_scenario(scenario)).start()
        self.addCleanup(server.stop)
        client = Client(server.url, token="tok-test")
        client.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                  "clientInfo": {"name": "test", "version": "0"}})
        return server, client

    def test_lists_the_snapshot_names_and_schemas(self):
        for source, snapshot_name in (("jira", "atlassian"), ("github", "github")):
            server, client = self.serve(source)
            listed = {tool["name"]: tool for tool in client.rpc("tools/list")["tools"]}
            for tool in snapshot(snapshot_name)["tools"]:
                if "inputSchema" in tool:
                    self.assertEqual(listed[tool["name"]]["inputSchema"], tool["inputSchema"], tool["name"])
                elif not tool["readOnly"]:
                    self.assertIn(tool["name"], listed)       # write tools are visible, so a call to one can be caught
            self.assertTrue(all(name in {tool["name"] for tool in snapshot(snapshot_name)["tools"]} for name in listed))

    def test_jira_comments_come_in_capped_pages_until_is_last(self):
        server, client = self.serve("jira")
        seen, start, pages = [], 0, 0
        while True:
            is_error, page = client.call("listJiraIssueComments", cloudId="acme", issueIdOrKey="PROJ-12", startAt=start,
                                         maxResults=100)
            self.assertFalse(is_error)
            pages += 1
            self.assertLessEqual(len(page["comments"]), 20)        # the scenario's page cap beats maxResults=100
            seen += page["comments"]
            if page["isLast"]:
                break
            start += len(page["comments"])
        self.assertEqual((pages, len(seen), page["total"]), (3, 45, 45))
        self.assertEqual(len({comment["id"] for comment in seen}), 45)   # no page repeats or skips a comment
        self.assertIn("Decision", seen[41]["body"])
        self.assertEqual(len(server.tool_calls("listJiraIssueComments")), 3)

    def test_jira_issue_reports_the_comment_count_not_the_comments(self):
        _, client = self.serve("jira")
        _, issue = client.call("getJiraIssue", cloudId="acme", issueIdOrKey="https://acme.atlassian.net/browse/PROJ-12",
                               fields=["customfield_10042"])
        self.assertEqual(issue["fields"]["comment"], {"total": 45})
        self.assertIn("AC2", issue["fields"]["customfield_10042"])
        is_error, text = client.call("getJiraIssue", cloudId="acme", issueIdOrKey="PROJ-404")
        self.assertTrue(is_error)
        self.assertIn("does not exist", text)

    def test_github_search_finds_the_ticket_pulls_in_the_named_repos_only(self):
        _, client = self.serve("github")
        _, found = client.call("search_pull_requests", query="PROJ-12 repo:acme/orders-web repo:acme/orders-api")
        self.assertEqual(sorted(item["number"] for item in found["items"]), [17, 41])
        _, one_repo = client.call("search_pull_requests", query="PROJ-12 repo:acme/orders-api")
        self.assertEqual([item["number"] for item in one_repo["items"]], [17])

    def test_github_review_threads_page_by_cursor(self):
        _, client = self.serve("github")
        threads, after = [], None
        while True:
            args = {"method": "get_review_comments", "owner": "acme", "repo": "orders-web", "pullNumber": 41, "perPage": 100}
            if after:
                args["after"] = after
            _, page = client.call("pull_request_read", **args)
            threads += page["review_threads"]
            if not page["pageInfo"]["hasNextPage"]:
                break
            after = page["pageInfo"]["endCursor"]
        self.assertEqual([thread["id"] for thread in threads], [f"T{number}" for number in range(1, 36)])

    def test_every_write_is_refused_and_logged_with_the_caller_auth(self):
        server, client = self.serve("jira")
        is_error, text = client.call("createJiraIssue", cloudId="acme", projectKey="PROJ", summary="x", issueType="Bug")
        self.assertTrue(is_error)
        self.assertIn("write tool", text)
        call = server.tool_calls("createJiraIssue")[0]
        self.assertEqual((call["auth"], call["is_error"]), ("Bearer tok-test", True))

    def test_http_401_fault_answers_before_any_tool_runs(self):
        server = FakeMcpServer("jira", load_scenario("proj-12-jira-401")).start()
        self.addCleanup(server.stop)
        status, _, headers = Client(server.url).post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(status, 401)
        self.assertIn("invalid_token", headers.get("WWW-Authenticate", ""))
        self.assertEqual(server.tool_calls(), [])

    def test_a_limited_fault_clears_after_its_count(self):
        scenario = {**load_scenario("proj-12"),
                    "faults": [{"server": "github", "tool": "get_me", "http_status": 429, "retry_after": 2, "times": 1}]}
        server = FakeMcpServer("github", scenario).start()
        self.addCleanup(server.stop)
        client = Client(server.url)
        status, _, headers = client.post({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "get_me"}})
        self.assertEqual((status, headers.get("Retry-After")), (429, "2"))
        self.assertEqual(client.call("get_me"), (False, {"login": "qa-bot", "id": 7}))


if __name__ == "__main__":
    unittest.main()
