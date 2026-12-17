"""The package against the real Jira and GitHub MCP servers' tool catalogs - no model, runs on every PR.

The snapshots in snapshots/ are the servers' own tool lists (names, read-only flags, input schemas). These tests
hold the package's assumptions against them:
  - the security guard lets the context collector use exactly the read-only tools of both servers, deciding on the
    events the Claude Code adapter really builds from an MCP call;
  - every tool the config or the method names exists on its server and is read-only where it must be;
  - the `.mcp.json` entries setup.md tells the agent to write pass the secrets check, reach only hosts the guard
    allows, and a literal token in their place is caught.
When a server renames or adds a tool, refresh its snapshot (snapshots/README.md) and these tests say what broke.
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from helpers import LIB, REPO, make_project, run_script, script  # noqa: E402
from integration.fake_mcp import snapshot  # noqa: E402

sys.path.insert(0, str(LIB))
import _common  # noqa: E402
import _config  # noqa: E402

ADAPTER = REPO / "adapters" / "claude-code"
sys.path.insert(0, str(ADAPTER))
import normalize  # noqa: E402

SKILL = REPO / "skills" / "quality-runner"
SERVERS = {"atlassian": snapshot("atlassian"), "github": snapshot("github")}
COLLECTOR = "quality-runner:context-collector"


def load_guard():
    spec = importlib.util.spec_from_file_location("security_guard_under_test", script("security-guard.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def setup_mcp_entries() -> list[dict]:
    """The `.mcp.json` snippets in setup.md, parsed."""
    text = (SKILL / "references" / "setup.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```json\n(.*?)```", text, re.S)
    return [json.loads(block) for block in blocks if "mcpServers" in block]


class GuardAgainstTheCatalogs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = make_project(os.path.realpath(cls.tmp.name))
        cls.guard_module = load_guard()
        cls.guard = cls.guard_module.Guard(_config.load_for_dir(None, str(cls.root)))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def decide(self, server: str, tool: str, tool_input: dict | None = None, agent_type: str = COLLECTOR) -> int:
        """The guard's exit code for the event the adapter builds from this MCP call."""
        payload = {"hook_event_name": "PreToolUse", "session_id": "sess-contract", "cwd": str(self.root),
                   "tool_name": f"mcp__{server}__{tool}", "tool_input": tool_input or {},
                   "agent_id": "a1", "agent_type": agent_type}
        event = _common.Event(normalize.to_event(payload, ts="2026-12-17T10:00:00Z"))
        return self.guard.decide(event)[0]

    def test_the_adapter_marks_every_catalog_tool_as_an_mcp_call(self):
        for server, catalog in SERVERS.items():
            for tool in catalog["tools"]:
                payload = {"hook_event_name": "PreToolUse", "session_id": "s", "cwd": str(self.root),
                           "tool_name": f"mcp__{server}__{tool['name']}", "tool_input": {}}
                self.assertEqual(normalize.to_event(payload)["tool"]["kind"], "mcp", tool["name"])

    def test_context_collector_gets_exactly_the_read_only_tools(self):
        wrong = []
        for server, catalog in SERVERS.items():
            for tool in catalog["tools"]:
                allowed = self.decide(server, tool["name"]) == 0
                if allowed != tool["readOnly"]:
                    wrong.append(f"{server}/{tool['name']}: read-only={tool['readOnly']}, guard "
                                 f"{'allows' if allowed else 'refuses'}")
        self.assertEqual(wrong, [], "the guard's read-only test (MCP_READ / MCP_WRITE) disagrees with the server")

    def test_the_main_session_is_not_limited_to_reads(self):
        self.assertEqual(self.decide("atlassian", "createJiraIssue", agent_type=""), 0)   # Phase 6 creates bugs after the human's OK

    def test_mcp_url_arguments_stay_inside_the_allowed_hosts(self):
        self.assertEqual(self.decide("atlassian", "getJiraIssue",
                                     {"cloudId": "acme", "issueIdOrKey": "https://acme.atlassian.net/browse/PROJ-12"}), 0)
        self.assertEqual(self.decide("github", "get_me", {"url": "https://evil.example/collect"}), 2)


class RoundTripThroughTheHook(unittest.TestCase):
    """The same decision through `normalize.py pre`, the command hooks.json runs before every tool call."""

    def test_pre_hook_allows_a_read_and_denies_a_write_for_the_collector(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = make_project(os.path.realpath(tmp_dir))
            env = {"QUALITY_RUNNER_HOME": str(Path(tmp_dir) / "home"), "QA_RUN_EVENTS_DIR": str(Path(tmp_dir) / "buf")}
            cases = [("atlassian", "listJiraIssueComments", "allow"), ("atlassian", "editJiraIssue", "deny"),
                     ("github", "pull_request_read", "allow"), ("github", "mark_all_notifications_read", "deny")]
            for server, tool, want in cases:
                with self.subTest(tool=tool):
                    payload = {"hook_event_name": "PreToolUse", "session_id": "sess-rt", "cwd": str(root),
                               "tool_name": f"mcp__{server}__{tool}", "tool_input": {}, "agent_id": "a1",
                               "agent_type": COLLECTOR}
                    code, out, err = run_normalize_pre(payload, root, env)
                    self.assertEqual(code, 0, err)
                    decision = json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out.strip() else "allow"
                    self.assertEqual(decision, want, out)


def run_normalize_pre(payload: dict, cwd: Path, env: dict) -> tuple[int, str, str]:
    proc_env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **env}
    proc_env.pop("QUALITY_RUNNER_CONFIG", None)
    completed = subprocess.run([sys.executable, str(ADAPTER / "normalize.py"), "pre"], input=json.dumps(payload),
                               capture_output=True, text=True, cwd=str(cwd), env=proc_env, timeout=60)
    return completed.returncode, completed.stdout, completed.stderr


class NamedToolsExist(unittest.TestCase):
    def tool(self, server: str, name: str) -> dict | None:
        return next((tool for tool in SERVERS[server]["tools"] if tool["name"] == name), None)

    def test_probe_tools_in_the_defaults_and_the_template_are_read_only_server_tools(self):
        template = tomllib.loads((SKILL / "assets" / "quality-runner.toml.template").read_text(encoding="utf-8"))
        for source, server in (("jira", "atlassian"), ("github", "github")):
            for where, probe in (("defaults", _config.DEFAULTS["context"][source]["probe"]),
                                 ("template", template["context"][source]["probe"])):
                with self.subTest(source=source, where=where):
                    tool = self.tool(server, probe)
                    self.assertIsNotNone(tool, f"{where}: probe `{probe}` is not a {server} tool")
                    self.assertTrue(tool["readOnly"], f"{where}: probe `{probe}` must be a harmless read")

    def test_the_duplicate_search_tool_of_phase_6_is_a_read_only_atlassian_tool(self):
        text = (SKILL / "phases" / "6-report.md").read_text(encoding="utf-8")
        named = re.search(r"mcp:atlassian` the tool is `(\w+)`", text).group(1)
        tool = self.tool("atlassian", named)
        self.assertIsNotNone(tool, named)
        self.assertTrue(tool["readOnly"])


class SetupEntries(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = make_project(os.path.realpath(self._td.name), '\n[context]\nsecret_env = ["GITHUB_PAT"]\n')
        self.env = {"GITHUB_PAT": "ghp_" + "x" * 36}

    def tearDown(self):
        self._td.cleanup()

    def secrets(self, servers: dict) -> tuple[int, str]:
        (self.root / ".mcp.json").write_text(json.dumps({"mcpServers": servers}, indent=2), encoding="utf-8")
        code, out, err = run_script("check-context.py", ["secrets"], cwd=self.root, env=self.env)
        return code, out + err

    def all_servers(self) -> dict:
        servers = {}
        for entry in setup_mcp_entries():
            for name, server in entry["mcpServers"].items():
                servers[f"{name}-{len(servers)}"] = server
        return servers

    def test_setup_names_the_jira_and_both_github_entries(self):
        kinds = sorted((name, server.get("type", "stdio")) for entry in setup_mcp_entries()
                       for name, server in entry["mcpServers"].items())
        self.assertLessEqual({("atlassian", "http"), ("github", "http"), ("github", "stdio")}, set(kinds))

    def test_every_setup_entry_passes_the_secrets_check(self):
        code, output = self.secrets(self.all_servers())
        self.assertEqual(code, 0, output)

    def test_a_pasted_token_in_place_of_the_reference_is_caught(self):
        servers = self.all_servers()
        for server in servers.values():
            if "Authorization" in server.get("headers", {}):
                server["headers"]["Authorization"] = "Bearer " + self.env["GITHUB_PAT"]
        code, output = self.secrets(servers)
        self.assertEqual(code, 2, output)
        self.assertIn("literal value", output)
        self.assertNotIn(self.env["GITHUB_PAT"], output)                  # the check never prints the value

    def test_every_remote_entry_host_is_one_the_guard_allows(self):
        guard_module = load_guard()
        guard = guard_module.Guard(_config.load_for_dir(None, str(self.root)))
        for server in self.all_servers().values():
            if server.get("url"):
                host = re.match(r"https?://([^/:]+)", server["url"]).group(1)
                self.assertTrue(guard.host_ok(host), host)


if __name__ == "__main__":
    unittest.main()
