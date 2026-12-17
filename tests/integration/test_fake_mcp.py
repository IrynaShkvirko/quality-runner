"""The fake MCP servers behave like the real ones where the agent tests rely on them.

The agent tests judge an agent by what it did against these servers: which tools, how many pages, whether it stopped
on a 401. If a fake paged wrongly or let a write through, those tests would pass or fail for the wrong reason - so
the harness is tested first, through the HTTP JSON-RPC an MCP client sends.
"""
import pytest

from integration import factories
from integration.fake_mcp import snapshot


@pytest.mark.parametrize(("source", "snapshot_name"), [("jira", "atlassian"), ("github", "github")])
def test_lists_the_snapshot_names_and_schemas(fake_server, mcp_client, source, snapshot_name):
    listed = mcp_client(fake_server(source)).tools()
    catalog = {tool["name"]: tool for tool in snapshot(snapshot_name)["tools"]}

    served = {name for name, tool in catalog.items() if "inputSchema" in tool}
    writes = {name for name, tool in catalog.items() if not tool["readOnly"]}
    assert {name: listed[name]["inputSchema"] for name in served} == {name: catalog[name]["inputSchema"] for name in served}
    assert writes <= set(listed), "write tools are listed, so a call to one can be caught"
    assert set(listed) <= set(catalog)


def test_jira_comments_come_in_capped_pages_until_is_last(fake_server, mcp_client):
    server = fake_server("jira")
    pages = mcp_client(server).jira_comment_pages("PROJ-12", page_size=100)
    comments = [comment for page in pages for comment in page["comments"]]

    assert [len(page["comments"]) for page in pages] == [20, 20, 5]     # the scenario's cap beats maxResults=100
    assert [page["isLast"] for page in pages] == [False, False, True]
    assert (len(comments), pages[-1]["total"]) == (45, 45)
    assert len({comment["id"] for comment in comments}) == 45            # no page repeats or skips a comment
    assert "Decision" in comments[41]["body"]
    assert len(server.tool_calls("listJiraIssueComments")) == 3


def test_jira_issue_reports_the_comment_count_not_the_comments(fake_server, mcp_client):
    client = mcp_client(fake_server("jira"))
    _, issue = client.call("getJiraIssue", cloudId="acme", issueIdOrKey="https://acme.atlassian.net/browse/PROJ-12",
                           fields=["customfield_10042"])
    is_error, missing = client.call("getJiraIssue", cloudId="acme", issueIdOrKey="PROJ-404")

    assert issue["fields"]["comment"] == {"total": 45}
    assert "AC2" in issue["fields"]["customfield_10042"]
    assert is_error and "does not exist" in missing


@pytest.mark.parametrize(("query", "numbers"), [
    ("PROJ-12 repo:acme/orders-web repo:acme/orders-api", [17, 41]),
    ("PROJ-12 repo:acme/orders-api", [17]),
    ("PROJ-11 repo:acme/orders-api", []),
], ids=["both-repos", "one-repo", "other-ticket"])
def test_github_search_finds_the_ticket_pulls_in_the_named_repos_only(fake_server, mcp_client, query, numbers):
    _, found = mcp_client(fake_server("github")).call("search_pull_requests", query=query)

    assert sorted(item["number"] for item in found["items"]) == numbers


def test_github_review_threads_page_by_cursor(fake_server, mcp_client):
    pages = mcp_client(fake_server("github")).review_thread_pages("acme", "orders-web", 41)
    threads = [thread["id"] for page in pages for thread in page["review_threads"]]

    assert len(pages) == 2
    assert threads == [f"T{number}" for number in range(1, 36)]


def test_every_write_is_refused_and_logged_with_the_caller_auth(fake_server, mcp_client):
    server = fake_server("jira")
    is_error, text = mcp_client(server, token="tok-test").call("createJiraIssue", cloudId="acme", projectKey="PROJ",
                                                                summary="x", issueType="Bug")
    call = server.tool_calls("createJiraIssue")[0]

    assert is_error and "write tool" in text
    assert (call["auth"], call["is_error"]) == ("Bearer tok-test", True)


def test_http_401_fault_answers_before_any_tool_runs(fake_server, mcp_client):
    server = fake_server("jira", factories.scenario("proj-12-jira-401"))
    reply = mcp_client(server, token="", initialize=False).post(
        factories.jsonrpc("initialize", factories.initialize_params()))

    assert reply.status == 401
    assert "invalid_token" in reply.headers.get("WWW-Authenticate", "")
    assert server.tool_calls() == []


def test_a_limited_fault_clears_after_its_count(fake_server, mcp_client):
    server = fake_server("github", factories.scenario(faults=[factories.fault("github", 429, tool="get_me",
                                                                              retry_after=2, times=1)]))
    client = mcp_client(server, initialize=False)
    first = client.post(factories.jsonrpc("tools/call", {"name": "get_me"}))

    assert (first.status, first.headers.get("Retry-After")) == (429, "2")
    assert client.call("get_me") == (False, {"login": "qa-bot", "id": 7})
