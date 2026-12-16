"""Test-case files as data: where each case starts and ends (headings `### TC-N.M title`, fenced code ignored).
Used by cases/tc.py and cases/tc-export.py.

  cases(lines) -> [(id, title, start, end)]
"""
from __future__ import annotations

import re

HEAD = re.compile(r"^(#{3,4}) (TC-[0-9A-Z]+\.[0-9]+[a-z]?)\b\s*(.*)$")
ANY_HEAD = re.compile(r"^(#{1,4}) ")


def cases(lines):
    """[(id, title, start, end)] — 0-based indexes, end exclusive."""
    out, fence = [], False
    heads = []
    for i, line in enumerate(lines):
        if line.startswith("```"):
            fence = not fence
        if not fence and ANY_HEAD.match(line):
            heads.append(i)
    for k, i in enumerate(heads):
        m = HEAD.match(lines[i])
        if not m:
            continue
        lvl = len(m.group(1))
        end = len(lines)
        for j in heads[k + 1:]:
            if len(ANY_HEAD.match(lines[j]).group(1)) <= lvl or HEAD.match(lines[j]):
                end = j
                break
        out.append((m.group(2), m.group(3).strip(), i, end))
    return out
