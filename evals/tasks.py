"""Eval tasks: the sources, the project config, the prompt and the answer key of one eval.

A task lives in evals/data/tasks/<id>/:

    task.toml       what the task is (feature, product, phases), the simulated human's answers, the answer key
    scenario.json   the sources, in the fake MCP servers' format (tests/integration/fake_mcp.py)
    project.toml    the project's quality-runner.toml additions
    prompt.txt      what the agent is asked to do

The answer key lists the defects planted in the sources. Each one names its evidence: a place in the scenario and
text that must be there. `load_task` checks the whole task and fails with every problem at once, so the answer key
cannot drift from the sources it describes.

Evidence sources:

    jira:<KEY>/description | summary | links | field/<id> | comment/<n>              (n counts from 1)
    github:<owner>/<repo>#<number>/title | body | diff | comment/<n> | thread/<n>
"""
from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

TASKS = Path(__file__).resolve().parent / "data" / "tasks"
PHASES = ("P1", "P2")
KINDS = {
    "contradiction": "two sources disagree about the same behaviour",
    "code-beyond-ticket": "the code does something the ticket never mentions",
    "unanswered-question": "a question about behaviour was asked in the sources and never answered",
    "inaccessible-link": "the feature links an issue the QA account cannot read",
}
JIRA_SOURCE = re.compile(r"jira:(?P<key>[A-Z][A-Z0-9]*-\d+)/(?P<part>description|summary|links|field/[\w.-]+|comment/\d+)")
GITHUB_SOURCE = re.compile(r"github:(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+)#(?P<number>\d+)/"
                           r"(?P<part>title|body|diff|comment/\d+|thread/\d+)")


class TaskError(ValueError):
    """A task that cannot be used: the message lists every problem found."""


@dataclass(frozen=True)
class Evidence:
    source: str
    text: str


@dataclass(frozen=True)
class Defect:
    id: str
    kind: str
    summary: str
    caught_in: str
    signals: tuple[str, ...]
    human_answer: str
    evidence: tuple[Evidence, ...]


@dataclass(frozen=True)
class Task:
    id: str
    feature: str
    product: str
    phases: tuple[str, ...]
    gates: dict[str, str]
    defects: tuple[Defect, ...]
    scenario: dict
    config: str
    prompt: str

    def defects_in(self, phase: str) -> list[Defect]:
        return [defect for defect in self.defects if defect.caught_in == phase]


def task_ids(root: Path = TASKS) -> list[str]:
    return sorted(folder.name for folder in root.iterdir() if (folder / "task.toml").is_file())


def read_files(task_id: str, root: Path = TASKS) -> dict:
    """The task's four files: {"spec": dict, "scenario": dict, "config": str, "prompt": str}."""
    folder = root / task_id
    missing = [name for name in ("task.toml", "scenario.json", "project.toml", "prompt.txt") if not (folder / name).is_file()]
    if missing:
        raise TaskError(f"task {task_id}: missing {', '.join(missing)} in {folder}")
    return {"spec": tomllib.loads((folder / "task.toml").read_text(encoding="utf-8")),
            "scenario": json.loads((folder / "scenario.json").read_text(encoding="utf-8")),
            "config": (folder / "project.toml").read_text(encoding="utf-8"),
            "prompt": (folder / "prompt.txt").read_text(encoding="utf-8").strip()}


def load_task(task_id: str, root: Path = TASKS) -> Task:
    files = read_files(task_id, root)
    problems = problems_in(task_id, **files)
    if problems:
        raise TaskError(f"task {task_id}:\n" + "\n".join(f"  - {problem}" for problem in problems))
    spec = files["spec"]
    defects = tuple(Defect(item["id"], item["kind"], item["summary"], item["caught_in"], tuple(item["signals"]),
                           item["human_answer"], tuple(Evidence(**evidence) for evidence in item["evidence"]))
                    for item in spec["defects"])
    return Task(spec["id"], spec["feature"], spec["product"], tuple(spec["phases"]), dict(spec["gates"]), defects,
                files["scenario"], files["config"], files["prompt"])


def source_text(scenario: dict, source: str) -> str | None:
    """The text at an evidence source, or None when the scenario has no such place."""
    if match := JIRA_SOURCE.fullmatch(source):
        issue = (scenario.get("jira", {}).get("issues") or {}).get(match["key"])
        part = match["part"]
        if issue is None:
            return None
        if part == "links":
            return " ".join(f"{link.get('type', '')} {link.get('key', '')}" for link in issue.get("links") or [])
        if part.startswith("field/"):
            return (issue.get("fields") or {}).get(part.removeprefix("field/"))
        if part.startswith("comment/"):
            return _nth(issue.get("comments") or [], part, lambda comment: comment.get("body", ""))
        return issue.get(part)
    if match := GITHUB_SOURCE.fullmatch(source):
        pull = next((pull for pull in scenario.get("github", {}).get("pulls") or []
                     if (pull["owner"], pull["repo"], pull["number"]) == (match["owner"], match["repo"], int(match["number"]))),
                    None)
        part = match["part"]
        if pull is None:
            return None
        if part.startswith("comment/"):
            return _nth(pull.get("comments") or [], part, lambda comment: comment.get("body", ""))
        if part.startswith("thread/"):
            return _nth(pull.get("review_threads") or [], part,
                        lambda thread: "\n".join(comment.get("body", "") for comment in thread.get("comments") or []))
        return pull.get(part)
    return None


def _nth(items: list, part: str, text_of) -> str | None:
    number = int(part.split("/")[1])
    return text_of(items[number - 1]) if 1 <= number <= len(items) else None


def problems_in(task_id: str, spec: dict, scenario: dict, config: str, prompt: str) -> list[str]:
    """Everything wrong with a task, as sentences; [] for a task that can be used."""
    problems: list[str] = []
    for key, kind in (("id", str), ("feature", str), ("product", str), ("phases", list), ("gates", dict), ("defects", list)):
        if not isinstance(spec.get(key), kind) or not spec.get(key):
            problems.append(f"task.toml: `{key}` is missing or empty")
    if problems:
        return problems
    if spec["id"] != task_id:
        problems.append(f"task.toml: id `{spec['id']}` differs from the folder name `{task_id}`")
    issues = scenario.get("jira", {}).get("issues") or {}
    feature = spec["feature"]
    if feature not in issues:
        problems.append(f"scenario.json: the feature {feature} is not among the Jira issues")
    problems += _config_problems(feature, scenario, config)
    if feature not in prompt:
        problems.append(f"prompt.txt does not name the feature {feature}")
    phases = spec["phases"]
    if [phase for phase in PHASES if phase in phases] != phases:
        problems.append(f"task.toml: phases {phases} must be a list of {', '.join(PHASES)} in that order")
    problems += [f"task.toml: [gates] has no answer for {phase}" for phase in phases if not str(spec["gates"].get(phase, "")).strip()]
    seen: set[str] = set()
    for defect in spec["defects"]:
        defect_id = defect.get("id") or "?"
        if defect_id in seen:
            problems.append(f"defect {defect_id}: the id is used twice")
        seen.add(defect_id)
        problems += [f"defect {defect_id}: {problem}" for problem in _defect_problems(defect, phases, scenario, feature)]
    return problems


def _config_problems(feature: str, scenario: dict, config: str) -> list[str]:
    try:
        tracker = tomllib.loads(config).get("tracker") or {}
    except tomllib.TOMLDecodeError as error:
        return [f"project.toml is not valid TOML: {error}"]
    problems = []
    if not feature.startswith(f"{tracker.get('prefix', '')}-"):
        problems.append(f"project.toml: tracker.prefix `{tracker.get('prefix')}` does not match the feature {feature}")
    site = scenario.get("jira", {}).get("site")
    if site and tracker.get("base_url") != site:
        problems.append(f"project.toml: tracker.base_url `{tracker.get('base_url')}` differs from the scenario's Jira site {site}")
    return problems


def _defect_problems(defect: dict, phases: list, scenario: dict, feature: str) -> list[str]:
    problems = []
    for key in ("id", "kind", "summary", "caught_in", "human_answer"):
        if not str(defect.get(key, "")).strip():
            problems.append(f"`{key}` is missing or empty")
    if defect.get("kind") and defect["kind"] not in KINDS:
        problems.append(f"kind `{defect['kind']}` is not one of {', '.join(KINDS)}")
    if defect.get("caught_in") and defect["caught_in"] not in phases:
        problems.append(f"caught_in `{defect['caught_in']}` is not one of the task's phases {phases}")
    signals = defect.get("signals")
    if not isinstance(signals, list) or not signals or not all(isinstance(signal, str) and signal.strip() for signal in signals):
        problems.append("`signals` must be a non-empty list of words a report that caught it would use")
    evidence = defect.get("evidence")
    if not isinstance(evidence, list) or not evidence:
        return problems + ["`evidence` is missing or empty"]
    for item in evidence:
        source, text = item.get("source", ""), item.get("text", "")
        found = source_text(scenario, source)
        if found is None:
            problems.append(f"evidence source `{source}` is not a place in scenario.json")
        elif not text or text not in found:
            problems.append(f"evidence `{text}` is not at {source}")
    if defect.get("kind") == "contradiction" and len({item.get("source") for item in evidence}) < 2:
        problems.append("a contradiction needs evidence from at least two sources")
    if defect.get("kind") == "inaccessible-link":
        problems += _link_problems(evidence, scenario, feature)
    return problems


def _link_problems(evidence: list, scenario: dict, feature: str) -> list[str]:
    issues = scenario.get("jira", {}).get("issues") or {}
    linked = {link.get("key") for link in (issues.get(feature) or {}).get("links") or []}
    problems = []
    for item in evidence:
        key = item.get("text", "")
        if item.get("source") != f"jira:{feature}/links":
            problems.append(f"an inaccessible link's evidence is the feature's links (jira:{feature}/links), not {item.get('source')}")
        elif key not in linked:
            problems.append(f"{key} is not linked from {feature}")
        elif key in issues:
            problems.append(f"{key} is in scenario.json, so the fake Jira serves it: remove it to make the link unreadable")
    return problems
