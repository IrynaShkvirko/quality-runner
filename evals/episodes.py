"""An episode: one agent run on one scenario, kept with what it left behind, and turned into a DeepEval test case.

The run itself is the integration tests' runner (tests/integration/support.py `run_agent`): the agent runs headless
with the plugin loaded and `.mcp.json` pointing at fake MCP servers that serve the scenario. Nothing here asserts or
scores; metrics read the episode's files and the servers' call logs, never what the agent says about itself.
"""
from __future__ import annotations

import json
import logging
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from deepeval.test_case import LLMTestCase

from evals.human import SimulatedHuman, gate_phase
from integration import support

log = logging.getLogger("qr.evals")


TURNS_FILE = "eval-turns.jsonl"


@dataclass
class Turn:
    """One turn of a run: what the agent was told, how it ended, and the simulated human's answer at a gate."""

    number: int
    prompt: str
    result: str                     # the agent's last message of the turn
    gate: str | None                # the phase whose gate the turn stopped at, None when it did not stop at one
    answer: str = ""
    answered: list[str] = field(default_factory=list)          # defect ids the answer covers


@dataclass
class Episode:
    scenario: str
    feature: str
    agent: str                      # "scripted" (the model-free stand-in) or "real" (`claude -p`)
    prompt: str
    run: support.AgentRun
    task: str = ""                  # the eval task's id (evals/data/tasks/), "" for an integration scenario
    turns: list[Turn] = field(default_factory=list)

    @property
    def root(self) -> Path:
        return self.run.root

    def context_text(self) -> str:
        """The context file the run wrote for the feature, or "" when it wrote none."""
        files = self.run.context_files(self.feature)
        return files[0].read_text(encoding="utf-8") if files else ""

    def test_case(self) -> LLMTestCase:
        """The episode as a DeepEval test case: the prompt in, the context file out, and where to find the rest."""
        return LLMTestCase(name=f"{self.scenario} · {self.feature} · {self.agent}", input=self.prompt,
                           actual_output=self.context_text(),
                           metadata={"root": str(self.root), "feature": self.feature, "scenario": self.scenario,
                                     "agent": self.agent, "task": self.task})


def run_episode(cli: list[str], agent: str, root: Path, scenario: str, feature: str, jira, github,
                prompt: str | None = None, task: str = "", env: dict | None = None) -> Episode:
    prompt = prompt or support.data_text("agent-prompt.txt")
    run = support.run_agent(cli, root, jira, github, env=env, prompt=prompt)
    log.info("episode %s/%s (%s): exit %s in %.1fs", scenario, feature, agent, run.returncode, run.seconds)
    return Episode(scenario, feature, agent, prompt, run, task)


def run_dialogue(cli: list[str], agent: str, root: Path, task, jira, github, env: dict | None = None,
                 max_turns: int = 6) -> Episode:
    """Run the agent on a task turn by turn: each time a turn stops at a gate, the simulated human answers and the
    same session continues. Ends when a turn stops without a gate, or after `max_turns`. Every turn is appended to
    eval-turns.jsonl in the project, where the metrics read it."""
    human, session, turns = SimulatedHuman(task), str(uuid.uuid4()), []
    prompt, run = task.prompt, None
    for number in range(1, max_turns + 1):
        run = support.run_agent(cli, root, jira, github, env=env, prompt=prompt, session=session, resume=number > 1)
        gate = gate_phase(run.result)
        turn = Turn(number, prompt, run.result, gate)
        if gate:
            turn.answer, turn.answered = human.answer(run.result, gate)
        turns.append(turn)
        with (root / TURNS_FILE).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(asdict(turn), ensure_ascii=False) + "\n")
        log.info("turn %d (%s): exit %s, gate %s, answered %s", number, agent, run.returncode, gate or "none", turn.answered)
        if not gate:
            break
        prompt = turn.answer
    return Episode(task.id, task.feature, agent, task.prompt, run, task.id, turns)


def read_turns(root: Path) -> list[Turn]:
    """The turns a dialogue appended to the project's eval-turns.jsonl."""
    turns_file = root / TURNS_FILE
    if not turns_file.is_file():
        return []
    return [Turn(**json.loads(line)) for line in turns_file.read_text(encoding="utf-8").splitlines() if line.strip()]
