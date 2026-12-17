#!/usr/bin/env python3
"""Read a feature note by sections: a phase takes only its own sections, not the whole file.

A note grows with every phase (hundreds of lines) and is re-read often. This script prints exactly the sections
that are needed and NAMES the ones left out, so a skip is visible, never silent.

  note-section.py NOTE --toc              table of contents: `##` and `###` sections with line ranges and size
  note-section.py NOTE KEY [KEY ...]     sections by key: a number (`2`, `§3`) or the start of a heading,
                                         case-blind (`Anchors`, `System boundaries`, `Decision list`)
  note-section.py NOTE --phase P3        the note header + the sections the phase reads (`P1`..`P6`, or
                                         `dispatcher`)
  ... --ranges                           line ranges only (for a ranged Read) instead of content, when the
                                         sections are larger than a shell output

The phase -> keys map is one table, "Who | Reads from the note", in the skill's SKILL.md (section "Cross-cutting
objects"); the script reads it from there and prints where it took it from. Old notes keep the same section
numbers, so the script works on them (un-numbered `##` between numbered ones belong to the preceding section); a
section that is absent from the note is reported as "not in the note", never as silence.

Output: this is a reader, so stdout carries the requested text itself (not JSON); the "left out" and "not in the
note" lines come after it.

Exit codes: 0 printed · 2 nothing requested was found · 4 note file or the phase map is missing ·
64 usage error. This script needs no config file.
"""
from __future__ import annotations

import os
import re
import signal
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common  # noqa: E402

SKILL_DEFAULT = Path(__file__).resolve().parents[2] / "SKILL.md"
HEAD = re.compile(r"^(#{2,3})\s+(.*\S)\s*$")
MAP_HEADS = ("| Who | Reads from the note",)
ALIASES: dict[str, str] = {}


def norm(text):
    text = re.sub(r"[*`_«»\"']", "", text)
    text = re.sub(r"[^\w\s./§()-]", "", text)          # emoji and symbols
    return re.sub(r"\s+", " ", text).strip().lower()


def headings(lines):
    """[[level, section number|None, title, start, end]] — 1-based lines, end inclusive."""
    heads, fence = [], False
    for i, line in enumerate(lines, 1):
        if line.startswith("```"):
            fence = not fence
        heading_match = None if fence else HEAD.match(line)
        if heading_match:
            lvl = len(heading_match.group(1))
            num = re.match(r"(\d)\.\s", heading_match.group(2)) if lvl == 2 else None
            heads.append([lvl, int(num.group(1)) if num else None, heading_match.group(2), i, len(lines)])
    # A numbered section `## N.` runs to the next NUMBERED one: in older notes the decision list, the purpose and the
    # rules sit under un-numbered `##` inside section 3 — without this, section 3 would stop after a few lines and
    # hundreds of lines of rules would drop out silently.
    for index, head in enumerate(heads):
        for nxt in heads[index + 1:]:
            if nxt[0] < head[0] or (nxt[0] == head[0] and (nxt[1] is not None or head[1] is None)):
                head[4] = nxt[3] - 1
                break
    return heads


def match(heads, key):
    wanted = key.lstrip("§").strip()
    if wanted.isdigit():
        return [head for head in heads if head[0] == 2 and head[1] == int(wanted)]
    wanted_norm = norm(wanted)
    body = lambda title: norm(re.sub(r"^\d+(?:\.\d+)*[a-z]?\.?\s+", "", title))   # `3.`, `3.1`, `7a.`
    return [head for head in heads if body(head[2]).startswith(wanted_norm)]


def phase_arg(phase: str) -> str:
    """`P5`/`p5`/`5` -> `p5`."""
    phase_text = phase.strip()
    if re.fullmatch(r"[1-6]", phase_text):
        phase_text = "P" + phase_text
    return phase_text.lower()


def phase_keys(phase):
    """(keys, error). Error is set when the map or the row is missing."""
    SKILL = Path(os.environ.get("QUALITY_RUNNER_SKILL_MD") or SKILL_DEFAULT)   # env override: tests, custom skills
    try:
        text = SKILL.read_text(encoding="utf-8")
    except OSError:
        return None, f"{SKILL} does not exist (the phase map lives in the skill's SKILL.md)"
    head = next((heading for heading in MAP_HEADS if heading in text), None)
    if head is None:
        return None, "SKILL.md has no table with the head `| Who | Reads from the note`"
    rows = re.findall(r"^\|\s*([^|]+?)\s*\|\s*([^|]*`[^|]*)\|", text.split(head, 1)[-1], re.M)
    phase_label = phase_arg(phase)
    wants = {phase_label} | {alias_to for alias_from, alias_to in ALIASES.items() if phase_label == alias_from} | {alias_from for alias_from, alias_to in ALIASES.items() if phase_label == alias_to}
    for who, cell in rows:
        who_lower = who.strip().lower()
        if any(who_lower == want or re.match(re.escape(want) + r"(?![\d.])", who_lower) for want in wants):
            return re.findall(r"`([^`]+)`", cell.split("(")[0]), None       # in parentheses — explanation, not keys
    return None, f"the note-reading map has no row for {phase!r}"


def out(text=""):
    print(text)


def main(argv):
    _, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("note-section.py", __doc__, "note-section.py NOTE [--toc | KEY... | --phase P3] [--ranges]")
    if not argv or argv[0] in ("-h", "--help"):
        parser.print_help()
        return 0 if argv else _common.EXIT_USAGE
    path, rest = argv[0], argv[1:]
    if path.startswith("-"):
        raise _common.UsageError(f"first argument must be the note file, got {path!r}")
    ranges = "--ranges" in rest
    rest = [other for other in rest if other != "--ranges"]
    lines = _common.read_text(path, "note").split("\n")
    heads = headings(lines)
    if not rest or rest == ["--toc"]:
        out(f"contents: {path} · {len(lines)} lines · `##`/`###` headings (outside code blocks)")
        for lvl, _, title, start, end in heads:
            out(f"{'  ' if lvl == 3 else ''}{start:>5}-{end:<5} {end - start + 1:>4} lines  {title[:90]}")
        return 0
    if rest[0] == "--phase":
        if len(rest) < 2:
            raise _common.UsageError("--phase needs a phase: P1 … P6 or dispatcher")
        keys, err = phase_keys(rest[1])
        if keys is None:
            raise _common.InputError(err)
        out(f"source: map for {rest[1]!r} -> {' '.join(keys)} — SKILL.md section 'Cross-cutting objects'")
    else:
        keys = rest
    shown, missing = [], []
    first = heads[0][3] if heads else len(lines) + 1
    if rest[0] == "--phase" and first > 1:
        # The header (dates, status, run, link to the web note for mobile) is short and every phase needs it.
        if ranges:
            out(f"Read {path} offset=1 limit={first - 1}   # header")
        else:
            out(f"-- {path} · header · lines 1-{first - 1}")
            out("\n".join(lines[:first - 1]).rstrip("\n"))
    for key in keys:
        found = match(heads, key)
        if not found:
            missing.append(key)
        for head in found:
            if not any(start <= head[3] and head[4] <= end for _, _, _, start, end in shown):
                shown = [other for other in shown if not (head[3] <= other[3] and other[4] <= head[4])] + [head]
    for _lvl, _num, title, start, end in sorted(shown, key=lambda head: head[3]):
        if ranges:
            out(f"Read {path} offset={start} limit={end - start + 1}   # {title[:70]}")
            continue
        out(f"-- {path} · {title[:80]} · lines {start}-{end} ({end - start + 1})")
        out("\n".join(lines[start - 1:end]).rstrip("\n"))
    tops = [head for head in heads if head[0] == 2 and head[1]]
    left, part = [], []
    for head in tops:
        got = sum(min(end, head[4]) - max(start, head[3]) + 1 for _, _, _, start, end in shown if start <= head[4] and head[3] <= end)
        if got == 0:
            left.append(f"§{head[1]} ({head[4] - head[3] + 1} lines)")
        elif got < head[4] - head[3] + 1:
            part.append(f"§{head[1]} ({got} of {head[4] - head[3] + 1} lines)")
    if left or part:
        out("-- not printed (present in the note): " + " · ".join(left + [f"partly {part_title}" for part_title in part]))
    if missing:
        out("-- not in the note: " + " · ".join(missing))
    if not shown:
        _common.info("note-section: none of the requested sections exist in the note")
        return _common.EXIT_VIOLATION
    return 0


if __name__ == "__main__":
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)      # `| head` is not a traceback
    _common.run(main)
