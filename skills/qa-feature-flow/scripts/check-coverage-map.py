#!/usr/bin/env python3
"""Coverage map of a test-case file (Phase 3): every row is closed, nothing from the note is lost.

Completeness of Phase 3 - "every element -> `TC-X` / `excluded: reason` / `deferred(date, reason)`" - used to
rest on a human at the gate counting by hand. The map has a fixed form (`## Coverage map` in the test-case
template) and this script checks it.

In `## Coverage map` it checks:
  (a) every "Cases" cell / `**Case**` row of a decision table is `TC-X[, TC-Y]`, each with a `### TC-X` heading in
      the file; or `excluded: <reason>`; or `deferred(YYYY-MM-DD, <reason>)`;
  (b) boundary values - both "At boundary" and "Beyond boundary" are non-empty;
  (c) with a note (`--note`, or the map's `**Note:**` line): every rule `R-*` of the note has a row in "Rules"; every
      edge intent of its `edges:` field (`Edge Case #N`, or older `•` / `  - [` / `` `class` — `` forms) has a row
      `R-…/eK`; every lifecycle arc has a row in "Transitions" (`T*` when the note numbers its arcs, otherwise
      `From→To`, with at least as many rows with that key as arcs in the note);
  (d) nothing lost silently: a note is given but no rules were recognised; `edges:` is non-empty but no intents
      were parsed; lifecycle has a transitions table but 0 arcs; a map without a single "Cases" row is an error
      (format not recognised, not "nothing there").
`--summary` prints the figures line for the Phase 3 gate. Candidate bugs and the second-platform count are not
counted here.

RATCHET. Checked: test-case files that carry a `## Coverage map` heading exactly, or whose `Created:` header is on
or after `guards.ratchet_since` (unset = every file). A new file without a map is an error.

  check-coverage-map.py TC_FILE [--note NOTE] [--summary]
  check-coverage-map.py --all          every test-case file under the ratchet (searched under qa.test_cases)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import _common
import _config

# COMPAT: every document token has its canonical English form first and the Ukrainian wording of older notes second.
MAP_HEADINGS = ("Coverage map", "Карта покриття")
MAP_LINE = re.compile(r"^## (?:Coverage map|Карта покриття)\s*$", re.M)
CASES_COLS = ("cases", "кейси")
EDGE_LO = ("at boundary", "на межі")
EDGE_HI = ("beyond boundary", "за межею")
CASE_ROW = ("case", "кейс")
EXCLUDED = ("excluded", "виключено")
SUB_RULES = ("rules", "правила")
SUB_TRANS = ("transitions", "переходи")
SUB_SECOND = ("second platform", "друга платформа")
ARC_COL = ("arc", "дуга")
NOTE_FIELD = re.compile(r"\*\*(?:Note|Нота):\*\*\s*`([^`]+)`")
CREATED = re.compile(r"(?:Created|Створено):\s*(\d{4}-\d{2}-\d{2})")
NA_WORDS = r"(?:n/a|н/з)"
TC_RE = re.compile(r"TC-\d+(?:\.\d+)*[a-z]?")
RID_RE = r"R-[A-Z0-9]+(?:-[A-Z]+)*-\d+[a-z]?"
EXCL_RE = re.compile(r"^(?:excluded|виключено):\s*\S")
DEFER_RE = re.compile(r"^deferred\(\d{4}-\d{2}-\d{2},\s*[^)]*\S[^)]*\)$")
SEP_RE = re.compile(r"^\|[\s:|-]+\|\s*$")
TID_RE = re.compile(r"^T\d+[a-z]?$")


def starts(text: str, forms: tuple[str, ...]) -> bool:
    t = text.lower()
    return any(t.startswith(f) for f in forms)


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def map_section(text: str):
    m = MAP_LINE.search(text)
    if not m:
        return None
    rest = text[m.end():]
    m = re.search(r"^## ", rest, re.M)
    return rest[: m.start()] if m else rest


def tables(section: str):
    """[(### subheading, table header, [rows])] - tables that have a separator row."""
    out, sub, lines, i = [], "", section.split("\n"), 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("### "):
            sub = ln[4:].strip()
        if ln.startswith("|") and i + 1 < len(lines) and SEP_RE.match(lines[i + 1]):
            head, rows, i = cells(ln), [], i + 2
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(cells(lines[i]))
                i += 1
            out.append((sub, head, rows))
            continue
        i += 1
    return out


def check_cell(val: str, where: str, headings: set, problems: list) -> None:
    v = val.strip().strip("`")
    if not v or v in ("—", "-"):
        problems.append(f"{where}: empty cell - needs TC-X, `excluded: reason` or `deferred(date, reason)`")
        return
    if starts(v, EXCLUDED):
        if not EXCL_RE.match(v):
            problems.append(f"{where}: `excluded` without a reason")
        return
    if v.startswith("deferred"):
        if not DEFER_RE.match(v):
            problems.append(f"{where}: `{v}` - needs `deferred(YYYY-MM-DD, reason)`")
        return
    refs = TC_RE.findall(v)
    if not refs:
        problems.append(f"{where}: `{v}` - not a TC-X, not excluded, not deferred")
    for r in refs:
        if r not in headings:
            problems.append(f"{where}: {r} - the file has no `### {r}`")


def arc_norm(s: str) -> str:
    """Arc key: without `**` and backticks, spaces around the arrow removed."""
    s = s.replace("`", "").replace("**", "").replace("\\|", "|").replace("->", "→")
    return re.sub(r"\s*→\s*", "→", s).strip()


def edge_count(field: str):
    """Edge intents of the `edges:` field; None - the field is non-empty but no intents were parsed."""
    n = len(re.findall(r"Edge Case #\d+\s*—|(?:•|^\s+-)\s*\[|^\s*(?:-\s*)?`[\w/-]+`\s*[·—]"
                       r"|(?:^|;)\s*\[[a-z][\w/ -]*(?:·[^\]]*)?\]", field, re.M))
    rest = re.sub(NA_WORDS + r"[^·\n]*|_\(.*?\)_|[—·:\s-]", "", field)
    return n if n or not re.search(r"\w", rest) else None


def note_items(note_text: str):
    t = note_text
    rules, edges = [], {}
    for b in re.split(rf"^(?=#{{3,4}} {RID_RE})", t, flags=re.M)[1:]:
        rid = re.match(rf"#{{3,4}} ({RID_RE})", b).group(1)
        if rid in rules:
            continue
        rules.append(rid)
        m = re.search(r"^- \*{0,2}edges\b[^:\n]*:\*{0,2}(.*?)(?=^- |^#|\Z)", b, re.M | re.S)
        edges[rid] = edge_count(m.group(1)) if m else 0
    # Lifecycle arcs: a table with an arrow column ("From→To") or an "Arc" column. Key: TID when the table has them,
    # otherwise `From→To` with multiplicity.
    trans, tables_seen, lines, i = [], 0, t.split("\n"), 0
    while i < len(lines):
        h = re.match(r"^(#{2,3}) .*Lifecycle", lines[i])
        if not h:
            i += 1
            continue
        lvl, i = len(h.group(1)), i + 1
        while i < len(lines):
            g = re.match(r"^(#{1,6}) ", lines[i])
            if g and len(g.group(1)) <= lvl and "Lifecycle" not in lines[i]:
                break
            if lines[i].startswith("|") and i + 1 < len(lines) and SEP_RE.match(lines[i + 1]):
                head = [arc_norm(c).lower() for c in cells(lines[i])]
                col = next((j for j, c in enumerate(head) if "→" in c or c in ARC_COL), None)
                i += 2
                rows = []
                while i < len(lines) and lines[i].startswith("|"):
                    rows.append([arc_norm(c) for c in cells(lines[i])])
                    i += 1
                if col is None:
                    continue
                tables_seen += 1
                for r in rows:
                    tid = r[0] if r and TID_RE.match(r[0]) else None
                    arc = tid or (r[col] if col < len(r) and ("→" in r[col] or TID_RE.match(r[col])) else None)
                    if arc and (not tid or arc not in trans):
                        trans.append(arc)
                continue
            m = re.match(r"^\|\s*\**(T\d+[a-z]?)\**\s*\|", lines[i])
            if m and m.group(1) not in trans:
                trans.append(m.group(1))
                tables_seen += 1
            i += 1
    return rules, edges, trans, tables_seen


def check(path: Path, cfg, ratchet: str, note: Path | None = None, summary: bool = False):
    text = _common.read_text(path, "test-case file")
    sec = map_section(text)
    created = CREATED.search(text)
    if sec is None:
        if created and created.group(1) >= ratchet:
            return [f"{path}: no `## Coverage map` (file created {created.group(1)}, ratchet from {ratchet})"], None
        return [], None
    headings = set(re.findall(r"^### (TC-\d+(?:\.\d+)*[a-z]?)", text, re.M))
    problems, by_sub, n_rows, excl, defer = [], {}, 0, 0, 0
    for sub, head, rows in tables(sec):
        low = [h.lower() for h in head]
        k = next((j for j, h in enumerate(low) if h in CASES_COLS), None)
        if k is not None:
            for r in rows:
                key = r[0] if r else "?"
                val = r[k] if k < len(r) else ""
                check_cell(val, f"{sub or 'map'} · {key}", headings, problems)
                by_sub.setdefault(sub, []).append(key)
                if starts(sub, SUB_SECOND):      # reverse check of the second platform, not a coverage row
                    continue
                excl += starts(val.strip("` "), EXCLUDED)
                defer += val.strip("` ").startswith("deferred")
                n_rows += 1
            lo = next((j for j, h in enumerate(low) if h in EDGE_LO), None)
            hi = next((j for j, h in enumerate(low) if h in EDGE_HI), None)
            if lo is not None and hi is not None:
                for r in rows:
                    if max(lo, hi) >= len(r) or not r[lo].strip("`— -") or not r[hi].strip("`— -"):
                        problems.append(f"{sub} · {r[0]}: boundary value - both (at boundary and beyond boundary) required")
        for r in rows:
            if r and r[0].strip("* ").lower() in CASE_ROW:
                for j, v in enumerate(r[1:], 1):
                    check_cell(v, f"{sub} · decision table `{head[0]}` column {j}", headings, problems)
                    excl += starts(v.strip("` "), EXCLUDED)
    if note is None:
        m = NOTE_FIELD.search(sec)
        if m and "{" not in m.group(1):
            note = cfg.abs(m.group(1))
    if n_rows == 0:
        problems.append("map without a single row in a 'Cases' column - the map form of the test-case template")
    rules = []
    if note is not None:
        if not note.is_file():
            raise _common.InputError(f"note {note} does not exist")
        rules, edges, trans, n_tables = note_items(note.read_text(encoding="utf-8"))
        if not rules:
            problems.append(f"note `{note}`: no `R-*` rules recognised - format not recognised "
                            "(heading `#### R-XXX-NN` in the rules section), map not reconciled")
        keys = {k.split()[0] for sub, ks in by_sub.items() if starts(sub, SUB_RULES) for k in ks if k}
        for rid in rules:
            if rid not in keys:
                problems.append(f"Rules: {rid} from the note - no row in the map")
            if edges[rid] is None:
                problems.append(f"Rules: {rid} - `edges:` field present but no intents parsed "
                                "(expected `Edge Case #N — …`): map not reconciled with the intents")
            for e in range(1, (edges[rid] or 0) + 1):
                if f"{rid}/e{e}" not in keys:
                    problems.append(f"Rules: {rid}/e{e} (edge intent #{e} of the note) - no row in the map")
        if n_tables and not trans:
            problems.append("note lifecycle has a transitions table but no arcs were parsed - map not reconciled with arcs")
        arc_rows = [arc_norm(k) for sub, ks in by_sub.items() if starts(sub, SUB_TRANS) for k in ks]
        for tid in dict.fromkeys(trans):
            bound = rf"(?<![\w→]){re.escape(tid)}(?![\w→])"
            need, got = trans.count(tid), sum(bool(re.search(bound, k)) for k in arc_rows)
            if got < need:
                what = f"arc {tid}" if need == 1 else f"arcs {tid}: {need} in the note, {got} map rows"
                problems.append(f"Transitions: {what} from the note lifecycle - no row in the map")
    line = None
    if summary:
        n_ref = len(re.findall(r"^\**Deferred reason:", text, re.M))
        axes = " / ".join(f"{s.split()[0].lower()} {len(ks)}" for s, ks in by_sub.items() if not starts(s, SUB_SECOND))
        line = (f"`{len(headings)} cases · {n_ref} reference (Deferred reason) · map rows {n_rows} ({axes}) · "
                f"excluded {excl} · deferred {defer}" + (f" · note rules {len(rules)}" if note else "") + "`")
    return problems, line


def under_ratchet(text: str, ratchet: str) -> bool:
    if MAP_LINE.search(text):
        return True
    m = CREATED.search(text)
    return bool(m and m.group(1) >= ratchet)


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    p = _common.make_parser("check-coverage-map.py", __doc__)
    p.add_argument("--all", action="store_true", help="every test-case file under the ratchet")
    p.add_argument("--note", metavar="NOTE", help="feature note to reconcile the map with")
    p.add_argument("--summary", action="store_true", help="print the figures line for the gate")
    p.add_argument("tc", nargs="?", metavar="TC_FILE", help="test-case file")
    a = p.parse_args(argv)
    if not a.all and not a.tc:
        p.error("give TC_FILE or --all")
    cfg = _config.load(cfg_arg)
    ratchet = cfg.get("guards.ratchet_since")
    ratchet = ratchet if ratchet and ratchet != "none" else "0000-00-00"

    violations, summary_line = [], None
    if a.all:
        base = cfg.base_dir("qa.test_cases")
        if not base.is_dir():
            raise _common.InputError(f"test-case directory {base} (qa.test_cases) does not exist")
        files = [f for f in sorted(base.rglob("*.md"))
                 if not f.name.startswith("_") and f.name != "coverage-matrix.md"
                 and under_ratchet(f.read_text(encoding="utf-8"), ratchet)]
        for f in files:
            probs, _ = check(f, cfg, ratchet)
            violations += [f"{cfg.rel(f)}: {x}" for x in probs]
        _common.info(f"test-case files under the ratchet (from {ratchet} or with a map): {len(files)} · "
                     f"violations {len(violations)}")
        return _common.verdict("check-coverage-map", violations, files=len(files))
    path = Path(a.tc)
    text = _common.read_text(path, "test-case file")
    if not MAP_LINE.search(text):
        violations.append(f"{path}: no `## Coverage map` - the form is in the test-case template")
    else:
        probs, summary_line = check(path, cfg, ratchet, Path(a.note) if a.note else None, a.summary)
        violations += probs
    if summary_line:
        _common.info(summary_line)
    return _common.verdict("check-coverage-map", violations, file=str(path), summary=summary_line)


if __name__ == "__main__":
    _common.run(main)
