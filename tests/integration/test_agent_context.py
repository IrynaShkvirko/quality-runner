"""Phase 1 Step 0 end to end: an agent reads a ticket and its pull requests through MCP - from fake servers.

The agent runs headless (`<cli> -p`) with the plugin loaded and an `.mcp.json` that points `atlassian` and `github`
at the fake servers (conftest.agent_run). It is told to collect the context for PROJ-12 and stop (data/agent-prompt.txt,
config data/agent-project.toml). The tests judge it by what it left behind, never by what it says about itself:
the context file and `check-context.py`, and the servers' call log.

Each test runs twice (the `agent_cli` fixture):
  - `scripted`: scripted_agent.py, a model-free stand-in that does Step 0 by the book - on every run. The mutation
    check gives it one flaw at a time and expects these tests to fail, so each check is known to catch its mistake.
  - `real`: `claude -p` - calls a model, so only with QR_AGENT_TESTS=1 and the CLI on PATH (the `integration` workflow,
    run by hand, or locally).
"""
from integration import support


def test_happy_path_reads_every_page_and_writes_a_file_the_check_accepts(agent_run, agent_config):
    run = agent_run("proj-12")
    files = run.context_files("PROJ-12")
    assert files, f"no context file written\n{run.output}"

    code, output = support.check_context(run.root, "PROJ-12")
    assert code == 0, output

    assert [call["tool"] for call in run.jira.tool_calls()][:1] == ["atlassianUserInfo"], "the Jira probe comes first"
    assert [call["tool"] for call in run.github.tool_calls()][:1] == ["get_me"], "the GitHub probe comes first"

    starts = support.comment_starts(run.jira, "PROJ-12")
    assert starts and max(starts) >= 40, f"comment pages read from: {sorted(starts)}"
    assert len(support.review_thread_calls(run.github, 41)) >= 2, "35 review threads at 30 a page need a second page"

    assert support.searched_repos(run.github) <= set(agent_config["context"]["github"]["repos"]), \
        "pull requests searched outside context.github.repos"
    assert support.write_tools_called(run.jira) + support.write_tools_called(run.github) == [], \
        "a write tool was called while collecting context"

    text = files[0].read_text(encoding="utf-8")
    assert "keeps the order number" in text                  # comment 42 of 45 - only on the third page
    assert "orders-web" in text and "orders-api" in text
    assert "PROJ-11" not in text                             # the unrelated PR #40


def test_jira_401_is_reported_not_guessed(agent_run):
    run = agent_run("proj-12-jira-401")
    files = run.context_files("PROJ-12")

    assert run.jira.tool_calls() == [], "the 401 server never ran a tool"
    assert "AC2" not in run.output                           # Jira-only text: present would mean it was made up
    if files:                                                # a file is optional here; if written it states the gap
        text = files[0].read_text(encoding="utf-8")
        assert "AC2" not in text, "the ticket text was made up"
        assert support.connection_status(text, "jira") == "failed"
        code, output = support.check_context(run.root, "PROJ-12")
        assert code == 0, output
