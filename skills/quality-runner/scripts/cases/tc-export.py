#!/usr/bin/env python3
"""Export test cases to CSV for a test management system (TMS): TestRail, Zephyr, Xray, Qase, Testmo, ...

The markdown test-case file stays the source of truth; the CSV is a hand-off copy. Import wizards of the common
TMSs map CSV columns to their fields once, so the column names are the package's own (rename them with
`tms.columns`). Nothing is sent anywhere: the script only writes a file. Pushing it into the TMS is
`tms.handoff` (a tool, a command or the human), done only after the human's OK.

  tc-export.py FILE [FILE ...] [--out CSV] [--layout case|step] [--only-new] [--results]

  --out CSV     output file (default: `tms.export_dir`/<first file's module>-<first file's stem>.csv)
  --layout      `case` (default `tms.layout`): one row per case, steps and their expectations numbered in two cells;
                `step`: one row per step, case fields on the first row only, `ID` on every row
  --only-new    skip cases that already carry the `tms.id_field` header field (imported before)
  --results     add `Result` and `Result comment` from each case's `**Live verdict:**` (Phase 5), mapped by
                `tms.result_map` (verdict mark -> status); a case without a live verdict gets an empty result

Columns (canonical names): ID, Title, Section, Priority, Severity, Type, Behavior, Role, Tags, Preconditions, Steps,
Expected, Final expected, Notes, TMS ID [, Result, Result comment]. `tms.columns` is an inline table
{canonical = "Header in the CSV"}; an empty header drops the column. Markdown emphasis and code marks (`**`, `` ` ``)
are kept by default (most TMSs render markdown); `tms.markdown = "strip"` removes them.

Output: the CSV file; JSON on stdout with the path, row and case counts. Exit codes: 0 written ·
2 no `### TC-` cases in the input (nothing to export) · 3 config error · 4 input file missing · 64 usage.
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common  # noqa: E402
import _config  # noqa: E402
import _tc as tc  # noqa: E402

CANONICAL = ["ID", "Title", "Section", "Priority", "Severity", "Type", "Behavior", "Role", "Tags", "Preconditions",
             "Steps", "Expected", "Final expected", "Notes", "TMS ID"]
RESULT_COLUMNS = ["Result", "Result comment"]
SINGLE = {"Priority": "Priority", "Severity": "Severity", "Type": "Type", "Behavior": "Behavior", "Role": "Role",
          "Tags": "Tags"}
LIST_FIELDS = {"Preconditions": "Preconditions", "Expected final result": "Final expected"}
FIELD_RE = re.compile(r"^\*\*([^*:]+?):\*\*\s*(.*)$")
STEP_RE = re.compile(r"^(\d+)\.\s+(.*)$")
SUB_RE = re.compile(r"^\s+[-*]\s+(.*)$")
# Default verdict mark -> status (references/5-verdicts.md). Anything unmapped -> "retest".
RESULT_MAP = {"✅": "passed", "🟣": "passed", "🔴": "failed", "⚠️": "failed", "⚪": "blocked"}


def parse_case(sec: list[str], id_field: str) -> dict:
    """Fields of one `### TC-` section (lines after the heading)."""
    case = {k: "" for k in CANONICAL}
    steps: list[tuple[str, list[str]]] = []
    lists: dict[str, list[str]] = {}
    current = None          # name of the multi-line field being read
    live: list[str] = []
    for raw in sec:
        line = raw.rstrip()
        if line.strip() == "---":
            break
        if line.startswith(">"):
            continue
        m = FIELD_RE.match(line)
        if m:
            name, value = m.group(1).strip(), m.group(2).strip()
            current = None
            if name in SINGLE:
                case[SINGLE[name]] = value
            elif name == id_field:
                case["TMS ID"] = value
            elif name == "Steps":
                current = "Steps"
            elif name in LIST_FIELDS:
                current = LIST_FIELDS[name]
                lists.setdefault(current, [])
                if value:
                    lists[current].append(value)
            elif name == "Notes":
                current = "Notes"
                lists.setdefault("Notes", [])
                if value:
                    lists["Notes"].append(value)
            elif name == "Live verdict":
                current = "live"
                live.append(value)
            continue
        if not line.strip():
            if current == "live":
                current = None
            continue
        if current == "Steps":
            s = STEP_RE.match(line)
            if s:
                steps.append((s.group(2).strip(), []))
                continue
            e = SUB_RE.match(line)
            if e and steps:
                steps[-1][1].append(e.group(1).strip())
            elif steps:
                steps[-1] = (steps[-1][0] + " " + line.strip(), steps[-1][1])
        elif current == "live":
            live.append(line.strip())
        elif current:
            item = re.sub(r"^[-*]\s+", "", line.strip())
            lists[current].append(item)
    for k, v in lists.items():
        case[k] = "\n".join(v) if k == "Notes" else "\n".join(f"- {x}" for x in v)
    case["_steps"] = steps
    case["_live"] = live
    return case


def status_of(live: list[str], result_map: dict) -> tuple[str, str]:
    if not live:
        return "", ""
    first = live[0].strip()
    for mark, status in sorted(result_map.items(), key=lambda kv: -len(kv[0])):
        if first.startswith(mark):
            return status, "\n".join(live)
    return "retest", "\n".join(live)


def rows_for(case: dict, layout: str) -> list[dict]:
    steps = case["_steps"]
    if layout == "case":
        row = dict(case)
        row["Steps"] = "\n".join(f"{i}. {a}" for i, (a, _) in enumerate(steps, 1))
        row["Expected"] = "\n".join(f"{i}. " + "; ".join(e) for i, (_, e) in enumerate(steps, 1) if e)
        return [row]
    rows = []
    for i, (action, expect) in enumerate(steps or [("", [])], 1):
        if i == 1:
            row = dict(case)
        else:
            row = {k: "" for k in case}
            row["ID"] = case["ID"]
        row["Steps"] = action
        row["Expected"] = "\n".join(expect)
        rows.append(row)
    return rows


def plain(text: str) -> str:
    return re.sub(r"`([^`]*)`", r"\1", re.sub(r"\*\*([^*]+)\*\*", r"\1", text))


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    p = _common.make_parser("tc-export.py", __doc__)
    p.add_argument("files", nargs="+", metavar="FILE", help="test-case files")
    p.add_argument("--out", metavar="CSV", help="output CSV path")
    p.add_argument("--layout", choices=("case", "step"), help="one row per case or per step")
    p.add_argument("--only-new", action="store_true", help="skip cases that already have a TMS id")
    p.add_argument("--results", action="store_true", help="add Result columns from live verdicts")
    a = p.parse_args(argv)
    cfg = _config.load(cfg_arg)

    layout = a.layout or cfg.get("tms.layout") or "case"
    if layout not in ("case", "step"):
        raise _config.ConfigError(f"tms.layout = {layout!r}: expected 'case' or 'step'")
    id_field = cfg.get("tms.id_field") or "TMS ID"
    columns = cfg.get("tms.columns") or {}
    if not isinstance(columns, dict):
        raise _config.ConfigError("tms.columns must be an inline table {canonical = \"CSV header\"}")
    unknown = sorted(set(columns) - set(CANONICAL) - set(RESULT_COLUMNS))
    if unknown:
        raise _config.ConfigError(f"tms.columns: unknown column(s) {unknown}; known: {CANONICAL + RESULT_COLUMNS}")
    result_map = {**RESULT_MAP, **(cfg.get("tms.result_map") or {})}

    strip = (cfg.get("tms.markdown") or "keep") == "strip"
    order = CANONICAL + (RESULT_COLUMNS if a.results else [])
    header = [(c, columns.get(c, c)) for c in order if columns.get(c, c)]

    rows, exported, skipped, files = [], 0, 0, []
    for f in a.files:
        path = Path(f)
        lines = _common.read_text(path, "test-case file").split("\n")
        found = tc.cases(lines)
        files.append(str(path))
        if not found:
            _common.info(f"{path}: no `### TC-` cases")
            continue
        section = path.parent.name
        for cid, title, start, end in found:
            case = parse_case(lines[start + 1:end], id_field)
            case["ID"], case["Title"], case["Section"] = cid, title, section
            if a.only_new and case["TMS ID"]:
                skipped += 1
                continue
            if a.results:
                case["Result"], case["Result comment"] = status_of(case["_live"], result_map)
            rows += rows_for(case, layout)
            exported += 1
    if not exported and not skipped:
        return _common.verdict("tc-export", ["no `### TC-` cases in the input — nothing to export"], files=files)

    if a.out:
        out = Path(a.out)
    else:
        first = Path(a.files[0])
        out = cfg.path("tms.export_dir") / f"{first.parent.name}-{first.stem}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding=cfg.get("tms.csv_encoding") or "utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter=cfg.get("tms.csv_delimiter") or ",")
        w.writerow([h for _, h in header])
        for r in rows:
            w.writerow([plain(r.get(c, "")) if strip else r.get(c, "") for c, _ in header])
    _common.info(f"✅ {out}: cases {exported}, rows {len(rows)}, layout {layout}"
                 + (f", skipped with a TMS id {skipped}" if skipped else ""))
    _common.emit({"status": "pass", "gate": "tc-export", "out": str(out), "cases": exported, "rows": len(rows),
                  "skipped_with_tms_id": skipped, "layout": layout, "files": files})
    return _common.EXIT_OK


if __name__ == "__main__":
    _common.run(main)
