"""The Claude Code adapter's commands: the agent-model guard's agent definitions, transcripts to replay."""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

import pytest
from helpers import DATA, REPO, data_text, write
from support.adapter import AdapterProject, HygieneProject, ModelGuardHome, json_lines, transcript

DEFINITIONS = DATA / "agent-model-guard"
SESSION = "aaaa1111-0000-0000-0000-000000000001"


@pytest.fixture
def model_guard(project, tmp_path):
    """agent-model-guard.py with require_agent_model on, and agent definitions in all three places:
    project (.claude/agents: Explore, nomodel, shadow, broken, nested, renamed-file -> byname, crlf), user (shadow with a
    model, useronly) and plugin (withmodel, nomodel). `old` is a transcript older than nested.md, newer than Explore.md."""
    tmp_root = tmp_path.resolve()
    root = project('\n[guards]\nrequire_agent_model = "yes"\n', name="p")
    home, plugin = tmp_root / "home", tmp_root / "plugin"
    shutil.copytree(DEFINITIONS / "user", home / ".claude/agents")
    shutil.copytree(DEFINITIONS / "plugin", plugin / "agents")
    (plugin / "skills").symlink_to(REPO / "skills")                # scripts are found through the plugin root
    project_agents = root / ".claude/agents"
    shutil.copytree(DEFINITIONS / "project", project_agents)
    write(project_agents / "crlf.md", "---\r\nname: crlf\r\ndescription: a # b\r\nmodel: sonnet\r\n---\r\n")
    guard = ModelGuardHome(root, home, plugin)
    guard.tmp_root = tmp_root
    guard.old = write(tmp_root / "old.jsonl", "")
    old_mtime = guard.old.stat().st_mtime
    os.utime(project_agents / "Explore.md", (old_mtime - 100, old_mtime - 100))
    os.utime(project_agents / "nested.md", (old_mtime + 100, old_mtime + 100))
    return guard


@dataclass
class TranscriptProject:
    root: Path
    runs: Path
    main: Path            # an editable copy of the session transcript (tests/data/claude)
    env: dict


@pytest.fixture
def transcript_project(project):
    """A project with an empty runs folder, an editable copy of the synthetic transcript (tests/data/claude) and the
    same transcript where the adapter looks for Claude Code's projects (QA_CLAUDE_PROJECTS)."""
    root = project()
    runs = root / "qa-work/quality-runner/runs"
    runs.mkdir(parents=True)
    shutil.copytree(DATA / "claude", root / "t")
    shutil.copytree(DATA / "claude", root / "projects" / "proj")
    return TranscriptProject(root, runs, root / "t" / f"{SESSION}.jsonl",
                             {"QA_CLAUDE_PROJECTS": str(root / "projects"), "QUALITY_RUNNER_HOME": str(root / "home")})


@pytest.fixture
def extracted(transcript_project):
    """The rows `transcript.py extract <main transcript>` prints."""
    code, out, err = transcript(["extract", str(transcript_project.main)], transcript_project.root, transcript_project.env)
    if code != 0:
        raise RuntimeError(f"transcript.py extract exited {code}: {err}")
    return json_lines(out)


BIG_TEXT = "\n".join(f"### TC-{number // 40}.{number % 40} line {number} " + "x" * 60 for number in range(800))


@pytest.fixture
def big_text() -> str:
    """800 case-heading lines (~60 KB): over the hygiene hook's whole-read limit."""
    return BIG_TEXT


@pytest.fixture
def hygiene(project, tmp_path, big_text):
    root = project(data_text("output-hygiene/project.toml"), name="proj")
    write(root / HygieneProject.BIG_CASES, big_text)
    write(root / "qa-work/test-cases/orders/small.md", "### TC-1.1 small\n")
    write(root / HygieneProject.NOTE, big_text)
    return HygieneProject(root, tmp_path.resolve() / "state", big_text)


@pytest.fixture
def adapter_project(project, tmp_path):
    return AdapterProject(project(name="proj"), tmp_path.resolve())
