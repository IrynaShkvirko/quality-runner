"""The record of the test review (`{feature}-review.md` beside the plan) and whether it lets a commit through."""
from __future__ import annotations

import re
from pathlib import Path

ROUNDS = 3
MARKER = re.compile(r"<!--\s*TEST-REVIEW\s+round=(\d+)\s+commit=([0-9a-f]{7,40})\s+verdict=(\w+)\s*-->")
MUST = re.compile(r"^\s*[-*]\s*Must\b.*$", re.M)
SHOULD = re.compile(r"^\s*[-*]\s*Should\b.*$", re.M)
COMPARED = re.compile(r"^\s*[-*]\s*compared\s+(?:[\w-]+/)?(TC-\d+(?:\.\d+)*)", re.M)


def rounds(text: str) -> list[dict]:
    """Each recorded round with the reviewer's lines written before its marker."""
    found, start = [], 0
    for match in MARKER.finditer(text):
        body = text[start:match.start()]
        found.append({"round": int(match.group(1)), "commit": match.group(2), "verdict": match.group(3),
                      "musts": [line.strip() for line in MUST.findall(body)],
                      "shoulds": [line.strip() for line in SHOULD.findall(body)], "compared": set(COMPARED.findall(body))})
        start = match.end()
    return found


def check(found: list[dict], commit: str, cases: list[str]) -> list[str]:
    if not found:
        return ["no review is recorded: launch the test-reviewer and record its verdict"]
    problems = []
    if [row["round"] for row in found] != list(range(1, len(found) + 1)) or len(found) > ROUNDS:
        problems.append(f"the rounds must run 1 to at most {ROUNDS}, one marker each")
    missed = sorted({case.split("/")[-1] for case in cases} - found[0]["compared"])
    if missed:
        problems.append(f"round 1 compares no test with {', '.join(missed)}")
    for row in found:
        if row["verdict"] == "PASS" and row["musts"]:
            problems.append(f"round {row['round']} is recorded as PASS and has {len(row['musts'])} Must finding(s)")
    last = found[-1]
    if not commit.startswith(last["commit"]):
        problems.append("the tests changed after the last review: check them and review the new commit")
    elif last["verdict"] == "EXHAUSTED":
        if len(found) < ROUNDS:
            problems.append(f"EXHAUSTED is only for round {ROUNDS}: fix the Must findings and review again")
    elif last["verdict"] != "PASS":
        problems.append("a Must is open: fix it and review again" if len(found) < ROUNDS else
                        "a Must is open after the last round: record EXHAUSTED and ask the human")
    return problems


def review_path(plan_path: Path) -> Path:
    return plan_path.with_name(f"{plan_path.stem}-review.md")


def gate(path: Path, commit: str, plan) -> tuple[list[str], list[dict]]:
    """(violations, recorded rounds) for ``commit``."""
    found = rounds(path.read_text(encoding="utf-8") if path.is_file() else "")
    return check(found, commit, [case for names in plan.file_cases.values() for case in names]), found


def open_findings(found: list[dict]) -> list[str]:
    """What the last round leaves for the human: its Should lines, and its Must lines when the rounds ran out."""
    if not found:
        return []
    return (found[-1]["musts"] if found[-1]["verdict"] == "EXHAUSTED" else []) + found[-1]["shoulds"]
