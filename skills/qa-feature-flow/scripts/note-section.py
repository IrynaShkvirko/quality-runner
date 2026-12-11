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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common  # noqa: E402
import _config  # noqa: E402

SKILL_DEFAULT = Path(__file__).resolve().parents[1] / "SKILL.md"
HEAD = re.compile(r"^(#{2,3})\s+(.*\S)\s*$")
MAP_HEADS = ("| Who | Reads from the note", "| Хто | Читає з ноти")      # COMPAT: Ukrainian table head
ALIASES = {"диспетчер": "dispatcher"}                                    # COMPAT: Ukrainian role word


def norm(s):
    s = re.sub(r"[*`_«»\"']", "", s)
    s = re.sub(r"[^\w\s./§()-]", "", s)          # emoji and symbols
    return re.sub(r"\s+", " ", s).strip().lower()


def headings(lines):
    """[[level, section number|None, title, start, end]] — 1-based lines, end inclusive."""
    hs, fence = [], False
    for i, line in enumerate(lines, 1):
        if line.startswith("```"):
            fence = not fence
        m = None if fence else HEAD.match(line)
        if m:
            lvl = len(m.group(1))
            num = re.match(r"(\d)\.\s", m.group(2)) if lvl == 2 else None
            hs.append([lvl, int(num.group(1)) if num else None, m.group(2), i, len(lines)])
    # A numbered section `## N.` runs to the next NUMBERED one: in older notes the decision list, the purpose and the
    # rules sit under un-numbered `##` inside section 3 — without this, section 3 would stop after a few lines and
    # hundreds of lines of rules would drop out silently.
    for k, h in enumerate(hs):
        for nxt in hs[k + 1:]:
            if nxt[0] < h[0] or (nxt[0] == h[0] and (nxt[1] is not None or h[1] is None)):
                h[4] = nxt[3] - 1
                break
    return hs


def match(hs, key):
    k = key.lstrip("§").strip()
    if k.isdigit():
        return [h for h in hs if h[0] == 2 and h[1] == int(k)]
    nk = norm(k)
    body = lambda t: norm(re.sub(r"^\d+(?:\.\d+)*[a-zа-я]?\.?\s+", "", t))   # `3.`, `3.1`, `7a.` (COMPAT: Cyrillic suffix а-я)
    return [h for h in hs if body(h[2]).startswith(nk)]


def phase_arg(phase: str) -> str:
    """COMPAT: accept the old Cyrillic phase numbers and map them to P1..P6; `P5`/`p5`/`5` -> `p5`."""
    p = phase.strip()
    if p in _config.LEGACY_PHASE:
        p = _config.LEGACY_PHASE[p]
    if re.fullmatch(r"[1-6]", p):
        p = "P" + p
    return p.lower()


def phase_keys(phase):
    """(keys, error). Error is set when the map or the row is missing."""
    SKILL = Path(os.environ.get("QA_FEATURE_FLOW_SKILL_MD") or SKILL_DEFAULT)   # env override: tests, custom skills
    try:
        text = SKILL.read_text(encoding="utf-8")
    except OSError:
        return None, f"{SKILL} does not exist (the phase map lives in the skill's SKILL.md)"
    head = next((h for h in MAP_HEADS if h in text), None)
    if head is None:
        return None, "SKILL.md has no table with the head `| Who | Reads from the note`"
    rows = re.findall(r"^\|\s*([^|]+?)\s*\|\s*([^|]*`[^|]*)\|", text.split(head, 1)[-1], re.M)
    p = phase_arg(phase)
    wants = {p} | {a for k, a in ALIASES.items() if p == k} | {k for k, a in ALIASES.items() if p == a}
    for who, cell in rows:
        w = who.strip().lower()
        if any(w == want or re.match(re.escape(want) + r"(?![\d.])", w) for want in wants):
            return re.findall(r"`([^`]+)`", cell.split("(")[0]), None       # in parentheses — explanation, not keys
    return None, f"the note-reading map has no row for {phase!r}"


def out(s=""):
    print(s)


def main(argv):
    _, argv = _common.split_config_arg(argv)
    ap = _common.make_parser("note-section.py", __doc__, "note-section.py NOTE [--toc | KEY... | --phase P3] [--ranges]")
    if not argv or argv[0] in ("-h", "--help"):
        ap.print_help()
        return 0 if argv else _common.EXIT_USAGE
    path, rest = argv[0], argv[1:]
    if path.startswith("-"):
        raise _common.UsageError(f"first argument must be the note file, got {path!r}")
    ranges = "--ranges" in rest
    rest = [x for x in rest if x != "--ranges"]
    lines = _common.read_text(path, "note").split("\n")
    hs = headings(lines)
    if not rest or rest == ["--toc"]:
        out(f"contents: {path} · {len(lines)} lines · `##`/`###` headings (outside code blocks)")
        for lvl, _, title, s, e in hs:
            out(f"{'  ' if lvl == 3 else ''}{s:>5}-{e:<5} {e - s + 1:>4} lines  {title[:90]}")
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
    first = hs[0][3] if hs else len(lines) + 1
    if rest[0] == "--phase" and first > 1:
        # The header (dates, status, run, link to the web note for mobile) is short and every phase needs it.
        if ranges:
            out(f"Read {path} offset=1 limit={first - 1}   # header")
        else:
            out(f"-- {path} · header · lines 1-{first - 1}")
            out("\n".join(lines[:first - 1]).rstrip("\n"))
    for key in keys:
        found = match(hs, key)
        if not found:
            missing.append(key)
        for h in found:
            if not any(s <= h[3] and h[4] <= e for _, _, _, s, e in shown):
                shown = [x for x in shown if not (h[3] <= x[3] and x[4] <= h[4])] + [h]
    for lvl, num, title, s, e in sorted(shown, key=lambda h: h[3]):
        if ranges:
            out(f"Read {path} offset={s} limit={e - s + 1}   # {title[:70]}")
            continue
        out(f"-- {path} · {title[:80]} · lines {s}-{e} ({e - s + 1})")
        out("\n".join(lines[s - 1:e]).rstrip("\n"))
    tops = [h for h in hs if h[0] == 2 and h[1]]
    left, part = [], []
    for h in tops:
        got = sum(min(e, h[4]) - max(s, h[3]) + 1 for _, _, _, s, e in shown if s <= h[4] and h[3] <= e)
        if got == 0:
            left.append(f"§{h[1]} ({h[4] - h[3] + 1} lines)")
        elif got < h[4] - h[3] + 1:
            part.append(f"§{h[1]} ({got} of {h[4] - h[3] + 1} lines)")
    if left or part:
        out("-- not printed (present in the note): " + " · ".join(left + [f"partly {p}" for p in part]))
    if missing:
        out("-- not in the note: " + " · ".join(missing))
    if not shown:
        _common.info("note-section: none of the requested sections exist in the note")
        return _common.EXIT_VIOLATION
    return 0


if __name__ == "__main__":
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)      # `| head` is not a traceback
    _common.run(main)
