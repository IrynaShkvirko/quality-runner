"""Fixtures for the integration tests: projects, fake MCP servers, clients, the guard, agent runs."""
from __future__ import annotations

import logging
import os
import shutil
import tomllib

import helpers  # noqa: F401 - imported first: gives every test a throwaway HOME, as in the unit tests
import pytest
from helpers import make_project

from integration import factories, support
from integration.fake_mcp import FakeMcpServer

log = logging.getLogger("qr.integration")

AGENT_CLIS = {
    "scripted": support.SCRIPTED_AGENT,
    "real": [shutil.which("claude") or "claude"],
}
REAL_AGENT_ENABLED = os.environ.get("QR_AGENT_TESTS") == "1" and shutil.which("claude") is not None


@pytest.fixture
def project(tmp_path):
    """Factory: a project folder with quality-runner.toml, plus the named data/ config file if given."""
    def build(config_file: str | None = None):
        extra = "\n" + support.data_text(config_file) if config_file else ""
        root = make_project(os.path.realpath(tmp_path), extra)
        log.info("project %s (%s)", root, config_file or "base config")
        return root
    return build


@pytest.fixture(scope="session")
def agent_config() -> dict:
    return tomllib.loads(support.data_text("agent-project.toml"))


@pytest.fixture
def fake_server():
    """Factory: start a fake MCP server for 'jira' or 'github' on a scenario; stopped after the test."""
    started = []

    def start(source: str, scenario: dict | None = None, log_path=None) -> FakeMcpServer:
        server = FakeMcpServer(source, scenario or factories.scenario(), log_path=log_path).start()
        started.append(server)
        log.info("fake %s MCP server at %s", source, server.url)
        return server

    yield start
    for server in started:
        server.stop()


@pytest.fixture
def mcp_client():
    """Factory: an initialized MCP client for a fake server."""
    def connect(server: FakeMcpServer, token: str = "tok-test", initialize: bool = True) -> support.McpClient:
        client = support.McpClient(server.url, token=token)
        return client.initialize() if initialize else client
    return connect


@pytest.fixture(scope="session")
def guard(tmp_path_factory) -> support.GuardHarness:
    root = make_project(os.path.realpath(tmp_path_factory.mktemp("guard")))
    return support.GuardHarness(root)


@pytest.fixture
def hook_env(tmp_path) -> dict:
    return {"QUALITY_RUNNER_HOME": str(tmp_path / "home"), "QA_RUN_EVENTS_DIR": str(tmp_path / "buffer")}


@pytest.fixture
def secrets_project(project):
    return project("secrets-project.toml")


@pytest.fixture
def secrets_env() -> dict:
    return {"GITHUB_PAT": factories.github_pat()}


@pytest.fixture(params=[
    "scripted",
    pytest.param("real", marks=pytest.mark.skipif(not REAL_AGENT_ENABLED,
                                                  reason="real agent: set QR_AGENT_TESTS=1 and put the claude CLI on PATH")),
])
def agent_cli(request) -> list[str]:
    """The agent under test: the scripted stand-in on every run, the real `claude -p` when enabled."""
    return AGENT_CLIS[request.param]


@pytest.fixture
def agent_run(agent_cli, project, fake_server):
    """Factory: run the agent on a scenario against fresh fake servers in a fresh project."""
    def run(scenario_name: str, env: dict | None = None) -> support.AgentRun:
        root = project("agent-project.toml")
        scenario = factories.scenario(scenario_name)
        jira = fake_server("jira", scenario, log_path=root / "jira-calls.jsonl")
        github = fake_server("github", scenario, log_path=root / "github-calls.jsonl")
        return support.run_agent(agent_cli, root, jira, github, env)
    return run
