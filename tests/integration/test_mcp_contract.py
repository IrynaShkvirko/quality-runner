"""The package against the real Jira and GitHub MCP servers' tool catalogs - no model, runs on every PR.

The snapshots in snapshots/ are the servers' own tool lists (names, read-only flags, input schemas). These tests hold
the package's assumptions against them:
  - the security guard lets the context collector use exactly the read-only tools of both servers, deciding on the
    events the Claude Code adapter really builds from an MCP call;
  - every tool the config or the method names exists on its server and is read-only where it must be;
  - the `.mcp.json` entries setup.md tells the agent to write pass the secrets check, reach only hosts the guard
    allows, and a literal token in their place is caught.
When a server renames or adds a tool, refresh its snapshot (snapshots/README.md) and these tests say what broke.
"""
import re
import tomllib

import _config
import normalize
import pytest

from integration import factories, support
from integration.fake_mcp import snapshot

CATALOG = [(server, tool) for server in ("atlassian", "github") for tool in snapshot(server)["tools"]]
CATALOG_IDS = [f"{server}/{tool['name']}" for server, tool in CATALOG]
SERVER_OF = {"jira": "atlassian", "github": "github"}


@pytest.mark.parametrize(("server", "tool"), CATALOG, ids=CATALOG_IDS)
def test_the_adapter_marks_every_catalog_tool_as_an_mcp_call(guard, server, tool):
    event = normalize.to_event(factories.pre_tool_use(server, tool["name"], guard.root))

    assert event["tool"]["kind"] == "mcp"


@pytest.mark.parametrize(("server", "tool"), CATALOG, ids=CATALOG_IDS)
def test_context_collector_gets_exactly_the_read_only_tools(guard, server, tool):
    code = guard.decide(factories.pre_tool_use(server, tool["name"], guard.root))

    assert (code == 0) == tool["readOnly"], f"read-only={tool['readOnly']}, guard exit {code}"


def test_the_main_session_is_not_limited_to_reads(guard):
    code = guard.decide(factories.pre_tool_use("atlassian", "createJiraIssue", guard.root, agent_type=None))

    assert code == 0                                      # Phase 6 creates bugs after the human's OK


@pytest.mark.parametrize(("server", "tool", "tool_input", "expected"), [
    ("atlassian", "getJiraIssue", {"cloudId": "acme", "issueIdOrKey": "https://acme.atlassian.net/browse/PROJ-12"}, 0),
    ("github", "get_me", {"url": "https://evil.example/collect"}, 2),
], ids=["tracker-host", "unknown-host"])
def test_mcp_url_arguments_stay_inside_the_allowed_hosts(guard, server, tool, tool_input, expected):
    code = guard.decide(factories.pre_tool_use(server, tool, guard.root, tool_input))

    assert code == expected


@pytest.mark.parametrize(("server", "tool", "expected"), [
    ("atlassian", "listJiraIssueComments", "allow"),
    ("atlassian", "editJiraIssue", "deny"),
    ("github", "pull_request_read", "allow"),
    ("github", "mark_all_notifications_read", "deny"),
])
def test_pre_hook_allows_a_read_and_denies_a_write_for_the_collector(project, hook_env, server, tool, expected):
    root = project()
    decision = support.pre_hook_decision(factories.pre_tool_use(server, tool, root), root, hook_env)

    assert decision == expected


@pytest.mark.parametrize("where", ["defaults", "template"])
@pytest.mark.parametrize("source", ["jira", "github"])
def test_probe_tools_in_the_defaults_and_the_template_are_read_only_server_tools(source, where):
    settings = _config.DEFAULTS if where == "defaults" else tomllib.loads(
        (support.SKILL / "assets" / "quality-runner.toml.template").read_text(encoding="utf-8"))
    probe = settings["context"][source]["probe"]
    tool = next((tool for tool in snapshot(SERVER_OF[source])["tools"] if tool["name"] == probe), None)

    assert tool is not None, f"{where}: probe `{probe}` is not a {SERVER_OF[source]} tool"
    assert tool["readOnly"], f"{where}: probe `{probe}` must be a harmless read"


def test_the_duplicate_search_tool_of_phase_6_is_a_read_only_atlassian_tool():
    text = (support.SKILL / "phases" / "6-report.md").read_text(encoding="utf-8")
    named = re.search(r"mcp:atlassian` the tool is `(\w+)`", text).group(1)
    tool = next((tool for tool in snapshot("atlassian")["tools"] if tool["name"] == named), None)

    assert tool is not None, f"Phase 6 names `{named}`, which the Atlassian server does not have"
    assert tool["readOnly"]


def test_setup_names_the_jira_and_both_github_entries():
    kinds = {(name, server.get("type", "stdio")) for entry in support.setup_mcp_entries()
             for name, server in entry["mcpServers"].items()}

    assert {("atlassian", "http"), ("github", "http"), ("github", "stdio")} <= kinds


def test_every_setup_entry_passes_the_secrets_check(secrets_project, secrets_env):
    code, output = support.secrets_check(secrets_project, support.setup_servers(), secrets_env)

    assert code == 0, output


def test_a_pasted_token_in_place_of_the_reference_is_caught(secrets_project, secrets_env):
    servers = factories.with_literal_token(support.setup_servers(), secrets_env["GITHUB_PAT"])
    code, output = support.secrets_check(secrets_project, servers, secrets_env)

    assert code == 2, output
    assert "literal value" in output
    assert secrets_env["GITHUB_PAT"] not in output        # the check never prints the value


@pytest.mark.parametrize("url", sorted({server["url"] for server in support.setup_servers().values() if server.get("url")}))
def test_every_remote_entry_host_is_one_the_guard_allows(guard, url):
    host = re.match(r"https?://([^/:]+)", url).group(1)

    assert guard.host_allowed(host), host
