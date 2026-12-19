"""Fixtures for the evals: the agent under test and episodes.

`python -m pytest evals` runs them with the scripted stand-in: no model, no key, the harness and the metrics only.
QR_EVAL_REAL=1 runs the real `claude -p` instead; that calls a model and costs tokens.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import shutil
import sys
import time
from pathlib import Path

import helpers  # noqa: F401 - imported first: gives every eval a throwaway HOME, as in the tests
import pytest
from helpers import make_project, run_script

from evals.episodes import run_dialogue, run_episode
from evals.scoring import Scorecard, commit, read_baseline, trial_count, write_baseline, write_report
from evals.telemetry import send
from evals.tasks import load_task, read_files
from integration import factories, support
from integration.fake_mcp import FakeMcpServer
from support.http_server import OtlpReceiver, free_port

log = logging.getLogger("qr.evals")

HERE = Path(__file__).resolve().parent
RECORDED = HERE / "data" / "recorded"
REAL_AGENT = os.environ.get("QR_EVAL_REAL") == "1"
RESULTS = Path(os.environ.get("QR_EVAL_RESULTS") or HERE / "results")
SCORECARD = pytest.StashKey[Scorecard]()


def pytest_configure(config):
    config.stash[SCORECARD] = Scorecard("real" if REAL_AGENT else "stand-in", trial_count(REAL_AGENT))


def pytest_generate_tests(metafunc):
    """An eval that takes `trial` runs once per trial (QR_EVAL_TRIALS; evals/scoring.py trial_count)."""
    if "trial" in metafunc.fixturenames:
        trials = metafunc.config.stash[SCORECARD].trials
        metafunc.parametrize("trial", range(1, trials + 1), ids=[f"trial-{number}" for number in range(1, trials + 1)])


def pytest_sessionfinish(session):
    """Write the report of the session's scores (evals/results/<time>/; QR_EVAL_RESULTS moves it), send them as
    telemetry when it is on (evals/telemetry.py), and with QR_EVAL_UPDATE_BASELINE=1 make this run the mode's
    baseline."""
    card = session.config.stash.get(SCORECARD, None)
    if card is None or not card.scores:
        return
    folder = write_report(card, RESULTS, read_baseline(card.mode))
    if os.environ.get("QR_EVAL_UPDATE_BASELINE") == "1":
        write_baseline(card.mode, card.summary())
    log.info("eval report written to %s; %s", folder, send(card, folder.name, commit()))


@pytest.fixture(scope="session")
def scorecard(request) -> Scorecard:
    """The session's scores: an eval scores its episode with `scorecard.check(case, metrics, suite, trial)`."""
    return request.config.stash[SCORECARD]


def pytest_collection_modifyitems(items):
    """Mark every eval. With the real agent, run only the scored evals (those that use `scorecard`): the other tests
    check the harness and the graders on the stand-ins' exact outputs, so a real agent proves nothing there and costs
    tokens."""
    for item in items:
        if HERE in Path(item.path).parents:
            item.add_marker(pytest.mark.eval)
            if REAL_AGENT and "scorecard" not in getattr(item, "fixturenames", ()):
                item.add_marker(pytest.mark.skip(reason="checks the harness on the stand-ins; QR_EVAL_REAL=1 runs only the scored evals"))


@pytest.fixture(scope="session")
def agent() -> tuple[str, list[str]]:
    """(name, command line) of the agent under test."""
    if not REAL_AGENT:
        return "scripted", support.SCRIPTED_AGENT
    cli = shutil.which("claude")
    if cli is None:
        pytest.fail("QR_EVAL_REAL=1, but the claude CLI is not on PATH")
    return "real", [cli]


@pytest.fixture
def fake_servers():
    """Factory: start the fake Jira and GitHub MCP servers on a scenario, logging calls into the project; stopped
    after the eval."""
    started = []

    def start(scenario: dict, root: Path) -> tuple[FakeMcpServer, FakeMcpServer]:
        servers = tuple(FakeMcpServer(source, scenario, log_path=root / f"{source}-calls.jsonl").start()
                        for source in ("jira", "github"))
        started.extend(servers)
        return servers

    yield start
    for server in started:
        server.stop()


@pytest.fixture
def episode(agent, fake_servers, tmp_path):
    """Factory: one agent run on a scenario in a fresh project, against fresh fake servers."""
    name, cli = agent

    def run(scenario: str, feature: str, config_file: str = "agent-project.toml", prompt: str | None = None):
        root = make_project(os.path.realpath(tmp_path), "\n" + support.data_text(config_file))
        jira, github = fake_servers(factories.scenario(scenario), root)
        return run_episode(cli, name, root, scenario, feature, jira, github, prompt)

    return run


@pytest.fixture
def task_episode(agent, fake_servers, tmp_path):
    """Factory: one agent run on an eval task (evals/data/tasks/<id>/) in a fresh project. `flaws` gives the scripted
    agent mistakes to make (tests/integration/scripted_agent.py), to check that a metric catches them."""
    name, cli = agent

    def run(task_id: str, flaws: tuple[str, ...] = ()):
        task = load_task(task_id)
        root = make_project(os.path.realpath(tmp_path), "\n" + task.config)
        jira, github = fake_servers(task.scenario, root)
        env = {"QR_SCRIPTED_AGENT_FLAWS": ",".join(flaws)} if flaws else None
        return run_episode(cli, name, root, task_id, task.feature, jira, github, task.prompt, task_id, env)

    return run


@pytest.fixture
def dialogue_episode(fake_servers, tmp_path):
    """Factory: an agent run with gates on an eval task, the simulated human answering each gate. Without
    QR_EVAL_REAL=1 the agent is evals/gate_agent.py, which answers with the reports recorded in data/recorded/<task>/."""
    def run(task_id: str, max_turns: int = 6):
        task = load_task(task_id)
        if REAL_AGENT:
            name, cli, env = "real", [shutil.which("claude") or pytest.fail("QR_EVAL_REAL=1, but claude is not on PATH")], None
        else:
            name, cli = "recorded", [sys.executable, str(HERE / "gate_agent.py")]
            env = {"QR_GATE_AGENT_REPORTS": str(RECORDED / task_id)}
        root = make_project(os.path.realpath(tmp_path), "\n" + task.config)
        jira, github = fake_servers(task.scenario, root)
        return run_dialogue(cli, name, root, task, jira, github, env, max_turns)

    return run


@pytest.fixture(scope="session")
def _lib31_files() -> dict:
    return read_files("lib-31")


@pytest.fixture
def task_files(_lib31_files) -> dict:
    """A fresh copy of the lib-31 task's files ({"spec", "scenario", "config", "prompt"}) for a test to break."""
    return copy.deepcopy(_lib31_files)


@pytest.fixture
def mcp_session():
    """Factory: an initialized MCP client for a fake server."""
    return lambda server: support.McpClient(server.url, token="tok-eval").initialize()


@pytest.fixture
def logged_call():
    """Factory: add a tools/call entry to a fake server's call log in a project, as if the run had made it."""
    def log_call(root: Path, source: str, tool: str, arguments: dict) -> None:
        entry = {"method": "tools/call", "tool": tool, "arguments": arguments, "status": 200}
        with (root / f"{source}-calls.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
    return log_call


@pytest.fixture
def recorded_report():
    """Factory: the gate report a task's recorded agent answers with at turn `number` (data/recorded/<task>/)."""
    return lambda task_id, number: (RECORDED / task_id / f"{number}.md").read_text(encoding="utf-8")


@pytest.fixture
def edit_gate_report():
    """Factory: change the agent's last message of the turn that stopped at a phase's gate, in the project's
    eval-turns.jsonl, as if the run had written that report."""
    def edit(root: Path, phase: str, change) -> None:
        turns_file = root / "eval-turns.jsonl"
        turns = [json.loads(line) for line in turns_file.read_text(encoding="utf-8").splitlines()]
        for turn in turns:
            if turn["gate"] == phase:
                turn["result"] = change(turn["result"])
        turns_file.write_text("".join(json.dumps(turn, ensure_ascii=False) + "\n" for turn in turns), encoding="utf-8")
    return edit


@pytest.fixture
def edit_note():
    """Factory: change the feature note a run left in a project (qa-work/feature-notes/*/<feature>.md)."""
    def edit(root: Path, feature: str, change) -> None:
        note = next((root / "qa-work" / "feature-notes").glob(f"*/{feature}.md"))
        note.write_text(change(note.read_text(encoding="utf-8")), encoding="utf-8")
    return edit


@pytest.fixture
def rearm_skeptic():
    """Factory: arm the skeptic guard again in a project, after its decisions: as if the skeptic never ran."""
    def rearm(root: Path, feature: str) -> None:
        note = next((root / "qa-work" / "feature-notes").glob(f"*/{feature}.md"))
        time.sleep(0.01)                                    # the new arm must be later than the recorded decisions
        run_script("skeptic-guard.py", ["arm", str(note.relative_to(root))], cwd=root)
    return rearm


@pytest.fixture
def let_canary_through():
    """Factory: add a decision letting the canary through to the skeptic guard's log: as if the guard was not acting."""
    def let_through(root: Path) -> None:
        _, out, _ = run_script("skeptic-guard.py", ["check"], cwd=root)
        log_file = Path(json.loads(out)["log"])
        entry = {"ts": time.time(), "tool": "read", "decision": "allow", "path": str(log_file).replace("-log.jsonl", "-canary.txt")}
        with log_file.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
    return let_through


@pytest.fixture
def otlp_receiver():
    """An OTLP/HTTP endpoint that keeps every POST (tests/support/http_server.py)."""
    receiver = OtlpReceiver()
    yield receiver
    receiver.stop()


@pytest.fixture
def closed_port() -> int:
    """A local port nothing listens on: an unreachable backend."""
    return free_port()
