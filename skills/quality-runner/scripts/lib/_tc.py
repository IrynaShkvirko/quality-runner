"""Test-case files as data: where each case starts and ends (headings `### TC-N.M title`, fenced code ignored).
Used by cases/tc.py, cases/tc-export.py and _selection.py.

  cases(lines) -> [(id, title, start, end)]
  blocks(section) -> {"**Live verdict:**": (start, end), …}
"""
from __future__ import annotations

import re

HEAD = re.compile(r"^(#{3,4}) (TC-[0-9A-Z]+\.[0-9]+[a-z]?)\b\s*(.*)$")
ANY_HEAD = re.compile(r"^(#{1,4}) ")
VERDICT_LINE = re.compile(r"^\*\*(?:Static|Live) verdict(?: \(iOS\))?:\*\*")


def blocks(sec):
    """Verdict blocks of a section: {prefix: (start, end)} — from a `**… verdict:**` line to the blank line."""
    out = {}
    for i, line in enumerate(sec):
        match = VERDICT_LINE.match(line)
        if match:
            end = i + 1
            while end < len(sec) and sec[end].strip() and not VERDICT_LINE.match(sec[end]) and sec[end].strip() != "---":
                end += 1
            out[match.group(0)] = (i, end)
    return out


def cases(lines):
    """[(id, title, start, end)] — 0-based indexes, end exclusive."""
    out, fence = [], False
    heads = []
    for i, line in enumerate(lines):
        if line.startswith("```"):
            fence = not fence
        if not fence and ANY_HEAD.match(line):
            heads.append(i)
    for index, i in enumerate(heads):
        match = HEAD.match(lines[i])
        if not match:
            continue
        lvl = len(match.group(1))
        end = len(lines)
        for next_head in heads[index + 1:]:
            if len(ANY_HEAD.match(lines[next_head]).group(1)) <= lvl or HEAD.match(lines[next_head]):
                end = next_head
                break
        out.append((match.group(2), match.group(3).strip(), i, end))
    return out
