#!/usr/bin/env python3
"""Coverage map of a test-case file (Phase 3): every row is closed, nothing from the note is lost.

Completeness of Phase 3 - "every element -> `TC-X` / `excluded: reason` / `deferred(date, reason, by: source)`" - used to
rest on a human at the gate counting by hand. The map has a fixed form (`## Coverage map` in the test-case
template) and this script checks it.

In `## Coverage map` it checks:
  (a) every "Cases" cell / `**Case**` row of a decision table is `TC-X[, TC-Y]`, each with a `### TC-X` heading in
      the file; or `excluded: <reason>`; or `deferred(YYYY-MM-DD, <reason>, by: <source>)`, where the source is who
      approved the cut (a ticket, a name, `P3 gate`); `by: pending` (proposed, not approved) passes only with `--gate`;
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

  check-coverage-map.py TC_FILE [--note NOTE] [--summary] [--gate]
  check-coverage-map.py --all          every test-case file under the ratchet (searched under qa.test_cases)
"""
from __future__ import annotations

import re
from pathlib import Path

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config
import _md

# Document tokens.
MAP_HEADINGS = ("Coverage map",)
MAP_LINE = re.compile(r"^## Coverage map\s*$", re.M)
CASES_COLS = ("cases",)
EDGE_LO = ("at boundary",)
EDGE_HI = ("beyond boundary",)
CASE_ROW = ("case",)
EXCLUDED = ("excluded",)
SUB_RULES = ("rules",)
SUB_TRANS = ("transitions",)
SUB_SECOND = ("second platform",)
ARC_COL = ("arc",)
NOTE_FIELD = re.compile(r"\*\*Note:\*\*\s*`([^`]+)`")
CREATED = re.compile(r"Created:\s*(\d{4}-\d{2}-\d{2})")
NA_WORDS = r"n/a"
TC_RE = re.compile(r"TC-\d+(?:\.\d+)*[a-z]?")
RID_RE = r"R-[A-Z0-9]+(?:-[A-Z]+)*-\d+[a-z]?"
EXCL_RE = re.compile(r"^excluded:\s*\S")
DEFER_RE = re.compile(r"^deferred\(\d{4}-\d{2}-\d{2},\s*[^)\s,][^)]*,\s*by:\s*(?P<by>[^),\s][^),]*)\)$")
DEFER_FORM = "deferred(YYYY-MM-DD, reason, by: source)"
PENDING = "pending"
SEP_RE = re.compile(r"^\|[\s:|-]+\|\s*$")
TID_RE = re.compile(r"^T\d+[a-z]?$")


def starts(text: str, forms: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(lowered.startswith(form) for form in forms)


cells = _md.cells


def map_section(text: str):
    match = MAP_LINE.search(text)
    if not match:
        return None
    rest = text[match.end():]
    match = re.search(r"^## ", rest, re.M)
    return rest[: match.start()] if match else rest


def tables(section: str):
    """[(### subheading, table header, [rows])] - tables that have a separator row."""
    out, sub, lines, i = [], "", section.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("### "):
            sub = line[4:].strip()
        if line.startswith("|") and i + 1 < len(lines) and SEP_RE.match(lines[i + 1]):
            head, rows, i = cells(line), [], i + 2
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(cells(lines[i]))
                i += 1
            out.append((sub, head, rows))
            continue
        i += 1
    return out


def check_cell(val: str, where: str, headings: set, problems: list, waiting: list, gate: bool) -> None:
    value = val.strip().strip("`")
    if not value or value in ("—", "-"):
        problems.append(f"{where}: empty cell - needs TC-X, `excluded: reason` or `{DEFER_FORM}`")
        return
    if starts(value, EXCLUDED):
        if not EXCL_RE.match(value):
            problems.append(f"{where}: `excluded` without a reason")
        return
    if value.startswith("deferred"):
        match = DEFER_RE.match(value)
        if not match:
            problems.append(f"{where}: `{value}` - needs `{DEFER_FORM}`")
        elif match.group("by").strip().lower() == PENDING:
            if gate:
                waiting.append(where)
            else:
                problems.append(f"{where}: `{value}` - nobody approved this cut: ask, then name the source in `by:`")
        return
    refs = TC_RE.findall(value)
    if not refs:
        problems.append(f"{where}: `{value}` - not a TC-X, not excluded, not deferred")
    for ref in refs:
        if ref not in headings:
            problems.append(f"{where}: {ref} - the file has no `### {ref}`")


def arc_norm(text: str) -> str:
    """Arc key: without `**` and backticks, spaces around the arrow removed."""
    text = text.replace("`", "").replace("**", "").replace("\\|", "|").replace("->", "→")
    return re.sub(r"\s*→\s*", "→", text).strip()


def edge_count(field: str):
    """Edge intents of the `edges:` field; None - the field is non-empty but no intents were parsed."""
    count = len(re.findall(r"Edge Case #\d+\s*—|(?:•|^\s+-)\s*\[|^\s*(?:-\s*)?`[\w/-]+`\s*[·—]"
                       r"|(?:^|;)\s*\[[a-z][\w/ -]*(?:·[^\]]*)?\]", field, re.M))
    rest = re.sub(NA_WORDS + r"[^·\n]*|_\(.*?\)_|[—·:\s-]", "", field)
    return count if count or not re.search(r"\w", rest) else None


def note_items(note_text: str):
    text = note_text
    rules, edges = [], {}
    for block in re.split(rf"^(?=#{{3,4}} {RID_RE})", text, flags=re.M)[1:]:
        rid = re.match(rf"#{{3,4}} ({RID_RE})", block).group(1)
        if rid in rules:
            continue
        rules.append(rid)
        match = re.search(r"^- \*{0,2}edges\b[^:\n]*:\*{0,2}(.*?)(?=^- |^#|\Z)", block, re.M | re.S)
        edges[rid] = edge_count(match.group(1)) if match else 0
    # Lifecycle arcs: a table with an arrow column ("From→To") or an "Arc" column. Key: TID when the table has them,
    # otherwise `From→To` with multiplicity.
    trans, tables_seen, lines, i = [], 0, text.split("\n"), 0
    while i < len(lines):
        lifecycle_match = re.match(r"^(#{2,3}) .*Lifecycle", lines[i])
        if not lifecycle_match:
            i += 1
            continue
        lvl, i = len(lifecycle_match.group(1)), i + 1
        while i < len(lines):
            heading_match = re.match(r"^(#{1,6}) ", lines[i])
            if heading_match and len(heading_match.group(1)) <= lvl and "Lifecycle" not in lines[i]:
                break
            if lines[i].startswith("|") and i + 1 < len(lines) and SEP_RE.match(lines[i + 1]):
                head = [arc_norm(cell).lower() for cell in cells(lines[i])]
                col = next((index for index, cell in enumerate(head) if "→" in cell or cell in ARC_COL), None)
                i += 2
                rows = []
                while i < len(lines) and lines[i].startswith("|"):
                    rows.append([arc_norm(cell) for cell in cells(lines[i])])
                    i += 1
                if col is None:
                    continue
                tables_seen += 1
                for row in rows:
                    tid = row[0] if row and TID_RE.match(row[0]) else None
                    arc = tid or (row[col] if col < len(row) and ("→" in row[col] or TID_RE.match(row[col])) else None)
                    if arc and (not tid or arc not in trans):
                        trans.append(arc)
                continue
            match = re.match(r"^\|\s*\**(T\d+[a-z]?)\**\s*\|", lines[i])
            if match and match.group(1) not in trans:
                trans.append(match.group(1))
                tables_seen += 1
            i += 1
    return rules, edges, trans, tables_seen


def check(path: Path, cfg, ratchet: str, note: Path | None = None, summary: bool = False,
          gate: bool = False):
    text = _common.read_text(path, "test-case file")
    sec = map_section(text)
    created = CREATED.search(text)
    if sec is None:
        if created and created.group(1) >= ratchet:
            return [f"{path}: no `## Coverage map` (file created {created.group(1)}, ratchet from {ratchet})"], None
        return [], None
    headings = set(re.findall(r"^### (TC-\d+(?:\.\d+)*[a-z]?)", text, re.M))
    problems, by_sub, n_rows, excl, defer = [], {}, 0, 0, 0
    waiting: list = []
    for sub, head, rows in tables(sec):
        low = [header.lower() for header in head]
        cases_col = next((index for index, header in enumerate(low) if header in CASES_COLS), None)
        if cases_col is not None:
            for row in rows:
                key = row[0] if row else "?"
                val = row[cases_col] if cases_col < len(row) else ""
                check_cell(val, f"{sub or 'map'} · {key}", headings, problems, waiting, gate)
                by_sub.setdefault(sub, []).append(key)
                if starts(sub, SUB_SECOND):      # reverse check of the second platform, not a coverage row
                    continue
                excl += starts(val.strip("` "), EXCLUDED)
                defer += val.strip("` ").startswith("deferred")
                n_rows += 1
            edge_lo = next((index for index, header in enumerate(low) if header in EDGE_LO), None)
            edge_hi = next((index for index, header in enumerate(low) if header in EDGE_HI), None)
            if edge_lo is not None and edge_hi is not None:
                for row in rows:
                    if max(edge_lo, edge_hi) >= len(row) or not row[edge_lo].strip("`— -") or not row[edge_hi].strip("`— -"):
                        problems.append(f"{sub} · {row[0]}: boundary value - both (at boundary and beyond boundary) required")
        for row in rows:
            if row and row[0].strip("* ").lower() in CASE_ROW:
                for index, value in enumerate(row[1:], 1):
                    check_cell(value, f"{sub} · decision table `{head[0]}` column {index}", headings, problems,
                               waiting, gate)
                    excl += starts(value.strip("` "), EXCLUDED)
    if note is None:
        match = NOTE_FIELD.search(sec)
        if match and "{" not in match.group(1):
            note = cfg.abs(match.group(1))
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
        keys = {cases_col.split()[0] for sub, keys in by_sub.items() if starts(sub, SUB_RULES) for cases_col in keys if cases_col}
        for rid in rules:
            if rid not in keys:
                problems.append(f"Rules: {rid} from the note - no row in the map")
            if edges[rid] is None:
                problems.append(f"Rules: {rid} - `edges:` field present but no intents parsed "
                                "(expected `Edge Case #N — …`): map not reconciled with the intents")
            for edge_no in range(1, (edges[rid] or 0) + 1):
                if f"{rid}/e{edge_no}" not in keys:
                    problems.append(f"Rules: {rid}/e{edge_no} (edge intent #{edge_no} of the note) - no row in the map")
        if n_tables and not trans:
            problems.append("note lifecycle has a transitions table but no arcs were parsed - map not reconciled with arcs")
        arc_rows = [arc_norm(cases_col) for sub, keys in by_sub.items() if starts(sub, SUB_TRANS) for cases_col in keys]
        for tid in dict.fromkeys(trans):
            bound = rf"(?<![\w→]){re.escape(tid)}(?![\w→])"
            need, got = trans.count(tid), sum(bool(re.search(bound, cases_col)) for cases_col in arc_rows)
            if got < need:
                what = f"arc {tid}" if need == 1 else f"arcs {tid}: {need} in the note, {got} map rows"
                problems.append(f"Transitions: {what} from the note lifecycle - no row in the map")
    line = None
    if summary:
        n_ref = len(re.findall(r"^\**Deferred reason:", text, re.M))
        axes = " / ".join(f"{sub.split()[0].lower()} {len(keys)}" for sub, keys in by_sub.items() if not starts(sub, SUB_SECOND))
        line = (f"`{len(headings)} cases · {n_ref} reference (Deferred reason) · map rows {n_rows} ({axes}) · "
                f"excluded {excl} · deferred {defer}" + (f" · note rules {len(rules)}" if note else "") + "`")
    if waiting:
        _common.info(f"deferrals waiting for approval: {len(waiting)}\n" + "\n".join(f"  {where}" for where in waiting))
    return problems, line


def under_ratchet(text: str, ratchet: str) -> bool:
    if MAP_LINE.search(text):
        return True
    match = CREATED.search(text)
    return bool(match and match.group(1) >= ratchet)


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("check-coverage-map.py", __doc__)
    parser.add_argument("--all", action="store_true", help="every test-case file under the ratchet")
    parser.add_argument("--gate", action="store_true",
                        help="the check before the Phase 3 gate: accept `by: pending` and list those rows")
    parser.add_argument("--note", metavar="NOTE", help="feature note to reconcile the map with")
    parser.add_argument("--summary", action="store_true", help="print the figures line for the gate")
    parser.add_argument("tc", nargs="?", metavar="TC_FILE", help="test-case file")
    args = parser.parse_args(argv)
    if not args.all and not args.tc:
        parser.error("give TC_FILE or --all")
    if args.all and args.gate:
        parser.error("--gate checks one file before its gate, not --all")
    cfg = _config.load(cfg_arg)
    ratchet = cfg.date_floor("guards.ratchet_since")

    violations, summary_line = [], None
    if args.all:
        base = cfg.base_dir("qa.test_cases")
        if not base.is_dir():
            raise _common.InputError(f"test-case directory {base} (qa.test_cases) does not exist")
        files = [tc_path for tc_path in sorted(base.rglob("*.md"))
                 if not tc_path.name.startswith("_") and tc_path.name != "coverage-matrix.md"
                 and under_ratchet(tc_path.read_text(encoding="utf-8"), ratchet)]
        for tc_path in files:
            probs, _ = check(tc_path, cfg, ratchet)
            violations += [f"{cfg.rel(tc_path)}: {problem}" for problem in probs]
        _common.info(f"test-case files under the ratchet (from {ratchet} or with a map): {len(files)} · "
                     f"violations {len(violations)}")
        return _common.verdict("check-coverage-map", violations, files=len(files))
    path = Path(args.tc)
    text = _common.read_text(path, "test-case file")
    if not MAP_LINE.search(text):
        violations.append(f"{path}: no `## Coverage map` - the form is in the test-case template")
    else:
        probs, summary_line = check(path, cfg, ratchet, Path(args.note) if args.note else None, args.summary,
                                    args.gate)
        violations += probs
    if summary_line:
        _common.info(summary_line)
    return _common.verdict("check-coverage-map", violations, file=str(path), summary=summary_line)


if __name__ == "__main__":
    _common.run(main)
