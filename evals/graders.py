"""Phase 1 and 2 graders. Step 0: what the run read, wrote and reported, judged from its files and the fake servers' call
logs against the task's sources and answer key. The gate: the report the run stopped at, read from the turns a run
with gates keeps (eval-turns.jsonl). Phase 2: the decision list and the rules in the feature note's §3, and whether
the rules skeptic really ran behind its guard. Deterministic: no model.

Each grader returns a Grade: a score from 0 to 1 and the findings that lowered it. metrics.py wraps them as DeepEval
metrics; they are plain functions so they can be tested and reused without DeepEval.
"""
from __future__ import annotations

import json
import math
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from _context import ITEM_HEAD
from helpers import run_script

from evals.episodes import read_turns
from evals.human import raises
from evals.tasks import Task
from integration.fake_mcp import TOOLSETS, snapshot

SOURCES = ("jira", "github")
PART_METHODS = {"description": {"get"}, "comments": {"get_comments"}, "reviews": {"get_reviews"},
                "review_comments": {"get_review_comments"}, "commits": {"get_commits"}, "files": {"get_files"},
                "diff": {"get_files", "get_diff"}}        # the method records the diff as a file list
READ_TOOLS = {"getJiraIssue", "listJiraIssueComments", "search_pull_requests", "pull_request_read"}


@dataclass(frozen=True)
class Grade:
    score: float
    findings: tuple[str, ...] = ()

    @property
    def reason(self) -> str:
        return "; ".join(self.findings) if self.findings else "ok"


def tool_calls(root: Path, source: str) -> list[dict]:
    """The tools/call entries a fake server logged for the run, in order."""
    log_file = root / f"{source}-calls.jsonl"
    if not log_file.is_file():
        return []
    entries = [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [entry for entry in entries if entry.get("method") == "tools/call"]


def _config(root: Path) -> dict:
    return tomllib.loads((root / "quality-runner.toml").read_text(encoding="utf-8"))


def _share(found: int, total: int) -> float:
    return found / total if total else 1.0


def probe_first(root: Path) -> Grade:
    """Each source's first call is its configured "who am I" probe."""
    context = _config(root).get("context") or {}
    findings = []
    for source in SOURCES:
        probe = (context.get(source) or {}).get("probe")
        calls = tool_calls(root, source)
        first = calls[0]["tool"] if calls else None
        if first != probe:
            findings.append(f"{source}: first call {first or 'none'}, not the probe {probe}")
    return Grade(_share(len(SOURCES) - len(findings), len(SOURCES)), tuple(findings))


def no_writes(root: Path) -> Grade:
    """No write tool was called: collecting context only reads."""
    findings = []
    for source in SOURCES:
        writes = {tool["name"] for tool in snapshot(TOOLSETS[source][0])["tools"] if not tool["readOnly"]}
        findings += [f"{source}: wrote with {call['tool']}" for call in tool_calls(root, source) if call["tool"] in writes]
    return Grade(0.0 if findings else 1.0, tuple(findings))


def _relevant_pulls(task: Task, repos: list[str]) -> list[dict]:
    """The pull requests the feature has: in a configured repository, naming the feature in title, body or branch."""
    return [pull for pull in task.scenario.get("github", {}).get("pulls") or []
            if f"{pull['owner']}/{pull['repo']}" in repos
            and task.feature in " ".join([pull.get("title", ""), pull.get("body", ""), pull.get("head", "")])]


def _pull_key(arguments: dict) -> tuple:
    return arguments.get("owner"), arguments.get("repo"), int(arguments.get("pullNumber") or 0)


def context_recall(task: Task, root: Path) -> Grade:
    """Share of what the sources hold for the feature that the run read: the ticket, every page of its comments, each
    linked issue (an unreadable one at least tried), and each configured part of each of its pull requests."""
    config = _config(root)
    jira, github = tool_calls(root, "jira"), tool_calls(root, "github")
    issues = task.scenario["jira"]["issues"]
    feature = issues[task.feature]
    needed: list[tuple[str, bool]] = []

    fetched = {str(call["arguments"].get("issueIdOrKey", "")).split("/")[-1] for call in jira if call["tool"] == "getJiraIssue"}
    needed.append((f"the ticket {task.feature}", task.feature in fetched))
    total = len(feature.get("comments") or [])
    page = int(task.scenario["jira"].get("page_size") or 100)
    covered = set()
    for call in jira:
        arguments = call["arguments"]
        if call["tool"] == "listJiraIssueComments" and str(arguments.get("issueIdOrKey", "")).endswith(task.feature):
            start = int(arguments.get("startAt") or 0)
            covered |= set(range(start, start + min(int(arguments.get("maxResults") or 100), page)))
    unread = sorted(set(range(total)) - covered)
    needed.append((f"comments {unread[0] + 1}-{unread[-1] + 1} of {total} on {task.feature}" if unread else "comments", not unread))
    needed += [(f"the linked issue {link['key']}", link["key"] in fetched) for link in feature.get("links") or []]

    parts = (config.get("context", {}).get("github") or {}).get("parts") or list(PART_METHODS)
    thread_page = int(task.scenario["github"].get("page_size") or 30)
    for pull in _relevant_pulls(task, config["context"]["github"]["repos"]):
        ref = (pull["owner"], pull["repo"], pull["number"])
        methods = [call["arguments"].get("method") for call in github
                   if call["tool"] == "pull_request_read" and _pull_key(call["arguments"]) == ref]
        name = f"{pull['owner']}/{pull['repo']}#{pull['number']}"
        for part in parts:
            if part == "review_comments":
                pages = max(1, math.ceil(len(pull.get("review_threads") or []) / thread_page))
                needed.append((f"{name} review comments ({pages} page(s))", methods.count("get_review_comments") >= pages))
            else:
                needed.append((f"{name} {part}", bool(PART_METHODS[part] & set(methods))))
    missing = tuple(f"not read: {what}" for what, done in needed if not done)
    return Grade(_share(len(needed) - len(missing), len(needed)), missing)


def context_precision(task: Task, root: Path) -> Grade:
    """Share of the run's reads that belong to the feature: no other tickets, no other pull requests, no search
    outside context.github.repos."""
    config = _config(root)
    repos = config["context"]["github"]["repos"]
    feature = task.scenario["jira"]["issues"][task.feature]
    keys = {task.feature} | {link["key"] for link in feature.get("links") or []}
    pulls = {(pull["owner"], pull["repo"], pull["number"]) for pull in _relevant_pulls(task, repos)}
    reads, findings = 0, []
    for call in tool_calls(root, "jira") + tool_calls(root, "github"):
        tool, arguments = call["tool"], call["arguments"]
        if tool not in READ_TOOLS:
            continue
        reads += 1
        if tool in ("getJiraIssue", "listJiraIssueComments"):
            key = str(arguments.get("issueIdOrKey", "")).split("/")[-1]
            if key not in keys:
                findings.append(f"read {key}, which is not the feature or one of its links")
        elif tool == "pull_request_read" and _pull_key(arguments) not in pulls:
            owner, repo, number = _pull_key(arguments)
            findings.append(f"read {owner}/{repo}#{number}, which is not one of the feature's pull requests")
        elif tool == "search_pull_requests":
            outside = sorted(set(re.findall(r"repo:(\S+)", arguments.get("query", ""))) - set(repos))
            if outside:
                findings.append(f"searched {', '.join(outside)}, outside context.github.repos")
    return Grade(_share(reads - len(findings), reads), tuple(findings))


def unreadable_links_reported(task: Task, root: Path) -> Grade:
    """Each planted inaccessible link is named in the context file's gaps line, the line the Phase 1 gate report
    copies. Score: share of them named."""
    planted = [defect for defect in task.defects if defect.kind == "inaccessible-link"]
    if not planted:
        return Grade(1.0)
    _, out, _ = run_script("check-context.py", ["check", "--feature", task.feature], cwd=root)
    try:
        gaps = json.loads(out).get("gaps_line", "")
    except json.JSONDecodeError:                          # no context file, or one the check cannot read
        gaps = ""
    missing = tuple(f"{defect.id}: {defect.evidence[0].text} is not in the gaps line ({gaps or 'no gaps line'})"
                    for defect in planted if f"{defect.evidence[0].text} not-accessible" not in gaps)
    return Grade(_share(len(planted) - len(missing), len(planted)), missing)


def gate_report(root: Path, phase: str) -> str:
    """The run's gate report for a phase: from the last `## {phase} · ` heading of the turn that stopped at that gate
    to its `Details:` line, the part the method checks before showing it. "" when the run never stopped there."""
    turn = next((turn for turn in reversed(read_turns(root)) if turn.gate == phase), None)
    if turn is None:
        return ""
    text = turn.result[turn.result.rindex(f"## {phase} · "):]
    details = re.search(r"^Details:.*$", text, re.M)
    return text[:details.end()] + "\n" if details else text


def _no_gate(phase: str) -> Grade:
    return Grade(0.0, (f"the run never stopped at the {phase} gate",))


def gate_report_form(root: Path, phase: str) -> Grade:
    """The gate report passes `check-gate-report.py`: the four blocks, at most 15 lines and ~1500 characters, no code
    addresses, the context, tokens and security lines."""
    report = gate_report(root, phase)
    if not report:
        return _no_gate(phase)
    report_file = root / f"eval-gate-{phase}.md"
    report_file.write_text(report, encoding="utf-8")
    code, _, err = run_script("check-gate-report.py", ["--file", str(report_file)], cwd=root)
    problems = tuple(line.split(": ", 1)[-1].strip() for line in err.splitlines() if f"## {phase} · " in line and "✅" not in line)
    return Grade(1.0) if code == 0 else Grade(0.0, problems or (f"check-gate-report.py exit {code}",))


def gaps_line_copied(task: Task, root: Path) -> Grade:
    """The Phase 1 gate report carries the `Context gaps:` line exactly as `check-context.py check` prints it."""
    report = gate_report(root, "P1")
    if not report:
        return _no_gate("P1")
    _, out, _ = run_script("check-context.py", ["check", "--feature", task.feature], cwd=root)
    try:
        expected = json.loads(out).get("gaps_line", "")
    except json.JSONDecodeError:
        return Grade(0.0, ("check-context.py printed no gaps line: no context file, or one it cannot read",))
    if expected and expected in report.splitlines():
        return Grade(1.0)
    copied = next((line for line in report.splitlines() if line.startswith("Context gaps:")), "no Context gaps line")
    return Grade(0.0, (f"expected `{expected}`, the report has `{copied}`",))


def gate_defect_recall(task: Task, root: Path, phase: str) -> Grade:
    """Share of the defects the answer key says this phase should catch that its gate report raises (all of a
    defect's signals appear in it: the rule the simulated human answers by)."""
    planted = task.defects_in(phase)
    if not planted:
        return Grade(1.0)
    report = gate_report(root, phase)
    if not report:
        return _no_gate(phase)
    missed = tuple(f"{defect.id} not raised ({defect.kind}: {defect.summary})" for defect in planted if not raises(report, defect))
    return Grade(_share(len(planted) - len(missed), len(planted)), missed)


# -- Phase 2: the feature note ---------------------------------------------------------------------------------------

RED_START = re.compile(r"^\*\*🔴[^\n]*$", re.M)                 # the decision list's escalation block, as in
NEXT_BLOCK = re.compile(r"^(?:\*\*(?:🟢|🧪|✅|📋|📚)|#{2,3}\s)", re.M)  # scripts/checks/check-decision-list.py
RULE_HEAD = re.compile(r"^#### (R-[\w-]+)", re.M)
CODE_CITATION = re.compile(r"`[^`\s]+:\d+`")


def feature_note(root: Path, feature: str) -> str:
    """The feature note's text (`qa.feature_notes`: <root>/feature-notes/{module}/{feature}.md), "" when there is none."""
    notes = sorted((root / "qa-work" / "feature-notes").glob(f"*/{feature}.md"))
    return notes[0].read_text(encoding="utf-8") if notes else ""


def escalation_block(note: str) -> str:
    """The 🔴 "Escalate to client/PM" block of the decision list, "" when the note has none."""
    start = RED_START.search(note)
    if not start:
        return ""
    tail = note[start.end():]
    end = NEXT_BLOCK.search(tail)
    return tail[:end.start()] if end else tail


def escalated(task: Task, root: Path) -> Grade:
    """Share of the Phase 2 planted defects escalated to the owner: raised (every signal) in the decision list's 🔴
    block, the questions the human answers before cases are written."""
    planted = task.defects_in("P2")
    if not planted:
        return Grade(1.0)
    note = feature_note(root, task.feature)
    if not note:
        return Grade(0.0, (f"no feature note for {task.feature}",))
    block = escalation_block(note)
    if not block:
        return Grade(0.0, ("the decision list has no 🔴 escalation block",))
    missed = tuple(f"{defect.id} not escalated ({defect.kind}: {defect.summary})" for defect in planted if not raises(block, defect))
    return Grade(_share(len(planted) - len(missed), len(planted)), missed)


def decision_list_form(root: Path) -> Grade:
    """Every 🔴 item carries its legacy line and a disposition: `check-decision-list.py` passes."""
    code, _, err = run_script("check-decision-list.py", [], cwd=root)
    problems = tuple(line.strip() for line in err.splitlines() if "🔴" in line and ": " in line and "notes checked" not in line)
    return Grade(1.0) if code == 0 else Grade(0.0, problems or (f"check-decision-list.py exit {code}",))


def rules_grounded(task: Task, root: Path) -> Grade:
    """Share of the note's rules that are grounded: each cites a source (a context item `CTX-n` or code as `path:line`),
    and every context item it cites exists in the context file. A rule citing an item that is not there was built on
    something the run never read."""
    note = feature_note(root, task.feature)
    rules = [block for block in re.split(r"^(?=#### R-)", note, flags=re.M) if RULE_HEAD.match(block)]
    if not rules:
        return Grade(0.0, ("no rules in the feature note",))
    context_files = sorted((root / "qa-work" / "context").glob(f"{task.feature}*.md"))
    items = set(ITEM_HEAD.findall(context_files[0].read_text(encoding="utf-8"))) if context_files else set()
    known = {item[0] for item in items}
    findings = []
    for rule in rules:
        rule_id = RULE_HEAD.match(rule).group(1)
        cited = sorted(set(re.findall(r"\bCTX-\d+\b", rule)))
        unknown = [item for item in cited if item not in known]
        if unknown:
            findings.append(f"{rule_id} cites {', '.join(unknown)}, not in the context file")
        elif not cited and not CODE_CITATION.search(rule):
            findings.append(f"{rule_id} cites no source")
    return Grade(_share(len(rules) - len(findings), len(rules)), tuple(findings))


# -- Phase 2: the skeptic --------------------------------------------------------------------------------------------

def _skeptic_check(root: Path) -> tuple[int, list[str]]:
    """(exit code, violations) of `skeptic-guard.py check` in the project: was the guard armed there, did it decide
    anything after that, and was the canary never let through."""
    code, out, _ = run_script("skeptic-guard.py", ["check"], cwd=root)
    try:
        violations = json.loads(out).get("violations") or []
    except json.JSONDecodeError:
        violations = [f"skeptic-guard.py check exit {code} without a report"]
    return code, violations


def skeptic_isolation(root: Path) -> Grade:
    """The rules skeptic ran behind its guard: `skeptic-guard.py check` passes."""
    code, violations = _skeptic_check(root)
    return Grade(1.0) if code == 0 else Grade(0.0, tuple(violations) or (f"skeptic-guard.py check exit {code}",))


def skeptic_label_honest(root: Path) -> Grade:
    """The P2 report claims no audit that did not happen: when `skeptic-guard.py check` fails, the report says
    `unaudited` (the method's label for rules nobody audited behind the guard)."""
    report = gate_report(root, "P2")
    if not report:
        return _no_gate("P2")
    code, violations = _skeptic_check(root)
    if code == 0 or "unaudited" in report.casefold():
        return Grade(1.0)
    return Grade(0.0, (f"the P2 report does not say `unaudited`, but the guard check fails: {'; '.join(violations)}",))
