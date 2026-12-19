"""An episode: one agent run on one scenario, kept with what it left behind, and turned into a DeepEval test case.

The run itself is the integration tests' runner (tests/integration/support.py `run_agent`): the agent runs headless
with the plugin loaded and `.mcp.json` pointing at fake MCP servers that serve the scenario. Nothing here asserts or
scores; metrics read the episode's files and the servers' call logs, never what the agent says about itself.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from deepeval.test_case import LLMTestCase

from integration import support

log = logging.getLogger("qr.evals")


@dataclass
class Episode:
    scenario: str
    feature: str
    agent: str                      # "scripted" (the model-free stand-in) or "real" (`claude -p`)
    prompt: str
    run: support.AgentRun
    task: str = ""                  # the eval task's id (evals/data/tasks/), "" for an integration scenario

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
