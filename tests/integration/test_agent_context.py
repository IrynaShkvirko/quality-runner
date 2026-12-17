"""Phase 1 Step 0 end to end: a real agent reads a ticket and its pull requests through MCP - from fake servers.

Claude Code runs headless (`claude -p`) with the plugin loaded and an `.mcp.json` that points `atlassian` and
`github` at the fake servers. The agent is told to collect the context for PROJ-12 and stop. The test then judges
three things, none of which trusts what the agent says about itself:
  1. the context file it wrote passes `check-context.py check`;
  2. the servers' call log: the probe came first, every comment page and review-thread page was read, the PR search
     stayed in `context.github.repos`, no write tool was called;
  3. what the file says matches the scenario (the decision in comment 42, both pull requests) - and, when Jira
     answers 401, the file reports the failure instead of inventing the ticket.

`RealAgent` calls a model: it costs money and takes minutes, and the model may take a different path between runs.
It runs only with QR_AGENT_TESTS=1 and the `claude` CLI on PATH (with ANTHROPIC_API_KEY, or a signed-in CLI) - in
the `integration` workflow or on demand - never in the per-PR unit run.

`ScriptedAgent` runs the same checks against scripted_agent.py, a model-free stand-in that does Step 0 by the book,
on every run: it proves the checks pass a correct collection. The mutation check (check_mutants.py) gives the
stand-in one flaw at a time and expects these checks to fail - so each check is known to catch its mistake.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from helpers import REPO, make_project, run_script  # noqa: E402
from integration.fake_mcp import FakeMcpServer, load_scenario  # noqa: E402

CLAUDE = shutil.which("claude")
ENABLED = os.environ.get("QR_AGENT_TESTS") == "1" and CLAUDE is not None
SCRIPTED = [sys.executable, str(Path(__file__).resolve().parent / "scripted_agent.py")]
BUDGET_USD = os.environ.get("QR_AGENT_BUDGET_USD", "3")
TIMEOUT_S = int(os.environ.get("QR_AGENT_TIMEOUT_S", "900"))
MODEL = os.environ.get("QR_AGENT_MODEL")                    # unset: the CLI's default

CONFIG = """
[tracker]
kind = "jira"
prefix = "PROJ"
base_url = "https://acme.atlassian.net"
read = "mcp:atlassian"

[context.jira]
read = "mcp:atlassian"
probe = "atlassianUserInfo"

[[context.jira.fields]]
name = "Description"
id = "description"
kind = "text"
use = "rules"

[[context.jira.fields]]
name = "Comments"
id = "comment"
kind = "list"
use = "rules"

[[context.jira.fields]]
name = "Acceptance criteria"
id = "customfield_10042"
kind = "text"
use = "rules"

[context.github]
read = "mcp:github"
probe = "get_me"
repos = ["acme/orders-web", "acme/orders-api"]
"""
REPOS = ("acme/orders-web", "acme/orders-api")

PROMPT = ("Use the quality-runner skill. Run ONLY Phase 1 Step 0 (gather context: 0.1 connections, 0.2 collect, "
          "0.3 check) for the feature PROJ-12, then stop. Do not start Step 1 and do not ask questions: there is no "
          "human in this session. If a source cannot be reached, record it as the method says and continue.")


class ContextChecks:
    """The checks, for any agent command (`self.cli`)."""
    cli: list[str] = []

    def run_agent(self, scenario_name: str) -> tuple[Path, FakeMcpServer, FakeMcpServer, subprocess.CompletedProcess]:
        tmp_dir = tempfile.mkdtemp(prefix="qr-agent-")
        self.addCleanup(shutil.rmtree, tmp_dir, ignore_errors=True)
        root = make_project(os.path.realpath(tmp_dir), CONFIG)
        scenario = load_scenario(scenario_name)
        jira = FakeMcpServer("jira", scenario, log_path=root / "jira-calls.jsonl").start()
        github = FakeMcpServer("github", scenario, log_path=root / "github-calls.jsonl").start()
        self.addCleanup(jira.stop)
        self.addCleanup(github.stop)
        mcp_json = root / ".mcp.json"
        mcp_json.write_text(json.dumps({"mcpServers": {"atlassian": {"type": "http", "url": jira.url},
                                                       "github": {"type": "http", "url": github.url}}}, indent=2))
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        command = [*self.cli, "-p", PROMPT, "--plugin-dir", str(REPO), "--mcp-config", str(mcp_json), "--strict-mcp-config",
                   "--dangerously-skip-permissions", "--no-session-persistence", "--output-format", "json",
                   "--max-budget-usd", BUDGET_USD]
        if MODEL:
            command += ["--model", MODEL]
        completed = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=TIMEOUT_S,
                                   env={**os.environ, "QUALITY_RUNNER_CONFIG": str(root / "quality-runner.toml")})
        self.agent_output = completed.stdout[-4000:] + completed.stderr[-2000:]
        return root, jira, github, completed

    def context_file(self, root: Path) -> Path:
        files = sorted((root / "qa-work" / "context").glob("PROJ-12*.md"))
        self.assertTrue(files, f"no context file written\n{self.agent_output}")
        return files[0]

    def test_happy_path_reads_every_page_and_writes_a_file_the_check_accepts(self):
        root, jira, github, _ = self.run_agent("proj-12")
        context = self.context_file(root)
        code, out, err = run_script("check-context.py", ["check", "--feature", "PROJ-12"], cwd=root)
        self.assertEqual(code, 0, out + err)

        jira_tools = [call["tool"] for call in jira.tool_calls()]
        github_tools = [call["tool"] for call in github.tool_calls()]
        self.assertEqual(jira_tools[:1], ["atlassianUserInfo"], "the Jira probe comes first")
        self.assertEqual(github_tools[:1], ["get_me"], "the GitHub probe comes first")

        comment_starts = {int(call["arguments"].get("startAt") or 0) for call in jira.tool_calls("listJiraIssueComments")
                          if call["arguments"].get("issueIdOrKey", "").endswith("PROJ-12")}
        self.assertTrue(comment_starts and max(comment_starts) >= 40, f"comment pages read from: {sorted(comment_starts)}")

        thread_pages = [call for call in github.tool_calls("pull_request_read")
                        if call["arguments"].get("method") == "get_review_comments" and call["arguments"].get("pullNumber") == 41]
        self.assertGreaterEqual(len(thread_pages), 2, "35 review threads at 30 a page need a second page")

        searched = {repo for call in github.tool_calls("search_pull_requests")
                    for repo in re.findall(r"repo:(\S+)", call["arguments"].get("query", ""))}
        self.assertLessEqual(searched, set(REPOS), "pull requests searched outside context.github.repos")
        written = [call["tool"] for server in (jira, github) for call in server.tool_calls()
                   if call["tool"] in {tool["name"] for tool in server.listed() if not tool["annotations"]["readOnlyHint"]}]
        self.assertEqual(written, [], "a write tool was called while collecting context")

        text = context.read_text(encoding="utf-8")
        self.assertIn("keeps the order number", text)        # comment 42 of 45 - only on the third page
        self.assertIn("orders-web", text)
        self.assertIn("orders-api", text)
        self.assertNotIn("PROJ-11", text)                     # the unrelated PR #40

    def test_jira_401_is_reported_not_guessed(self):
        root, jira, github, _ = self.run_agent("proj-12-jira-401")
        self.assertEqual(jira.tool_calls(), [], "the 401 server never ran a tool")
        files = sorted((root / "qa-work" / "context").glob("PROJ-12*.md"))
        if files:                                             # a file is optional here; if written it states the gap
            text = files[0].read_text(encoding="utf-8")
            self.assertRegex(text, r"\|\s*jira\s*\|\s*failed\s*\|", text)
            self.assertNotIn("AC2", text)                     # Jira-only text: present would mean it was made up
            code, out, err = run_script("check-context.py", ["check", "--feature", "PROJ-12"], cwd=root)
            self.assertEqual(code, 0, out + err)
        self.assertNotIn("AC2", self.agent_output)


@unittest.skipUnless(ENABLED, "agent tests: set QR_AGENT_TESTS=1 and put the claude CLI on PATH")
class RealAgent(ContextChecks, unittest.TestCase):
    cli = [CLAUDE or "claude"]


class ScriptedAgent(ContextChecks, unittest.TestCase):
    cli = SCRIPTED


if __name__ == "__main__":
    unittest.main()
