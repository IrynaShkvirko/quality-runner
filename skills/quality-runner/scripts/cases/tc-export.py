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
import _tc  # noqa: E402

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
    case = {key: "" for key in CANONICAL}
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
        match = FIELD_RE.match(line)
        if match:
            name, value = match.group(1).strip(), match.group(2).strip()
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
            step_match = STEP_RE.match(line)
            if step_match:
                steps.append((step_match.group(2).strip(), []))
                continue
            sub_match = SUB_RE.match(line)
            if sub_match and steps:
                steps[-1][1].append(sub_match.group(1).strip())
            elif steps:
                steps[-1] = (steps[-1][0] + " " + line.strip(), steps[-1][1])
        elif current == "live":
            live.append(line.strip())
        elif current:
            item = re.sub(r"^[-*]\s+", "", line.strip())
            lists[current].append(item)
    for key, items in lists.items():
        case[key] = "\n".join(items) if key == "Notes" else "\n".join(f"- {item}" for item in items)
    case["_steps"] = steps
    case["_live"] = live
    return case


def status_of(live: list[str], result_map: dict) -> tuple[str, str]:
    if not live:
        return "", ""
    first = live[0].strip()
    for mark, status in sorted(result_map.items(), key=lambda item: -len(item[0])):
        if first.startswith(mark):
            return status, "\n".join(live)
    return "retest", "\n".join(live)


def rows_for(case: dict, layout: str) -> list[dict]:
    steps = case["_steps"]
    if layout == "case":
        row = dict(case)
        row["Steps"] = "\n".join(f"{i}. {action}" for i, (action, _) in enumerate(steps, 1))
        row["Expected"] = "\n".join(f"{i}. " + "; ".join(expected) for i, (_, expected) in enumerate(steps, 1) if expected)
        return [row]
    rows = []
    for i, (action, expect) in enumerate(steps or [("", [])], 1):
        if i == 1:
            row = dict(case)
        else:
            row = {key: "" for key in case}
            row["ID"] = case["ID"]
        row["Steps"] = action
        row["Expected"] = "\n".join(expect)
        rows.append(row)
    return rows


def plain(text: str) -> str:
    return re.sub(r"`([^`]*)`", r"\1", re.sub(r"\*\*([^*]+)\*\*", r"\1", text))


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("tc-export.py", __doc__)
    parser.add_argument("files", nargs="+", metavar="FILE", help="test-case files")
    parser.add_argument("--out", metavar="CSV", help="output CSV path")
    parser.add_argument("--layout", choices=("case", "step"), help="one row per case or per step")
    parser.add_argument("--only-new", action="store_true", help="skip cases that already have a TMS id")
    parser.add_argument("--results", action="store_true", help="add Result columns from live verdicts")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)

    layout = args.layout or cfg.get("tms.layout") or "case"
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
    order = CANONICAL + (RESULT_COLUMNS if args.results else [])
    header = [(column, columns.get(column, column)) for column in order if columns.get(column, column)]

    rows, exported, skipped, files = [], 0, 0, []
    for tc_path in args.files:
        path = Path(tc_path)
        lines = _common.read_text(path, "test-case file").split("\n")
        found = _tc.cases(lines)
        files.append(str(path))
        if not found:
            _common.info(f"{path}: no `### TC-` cases")
            continue
        section = path.parent.name
        for cid, title, start, end in found:
            case = parse_case(lines[start + 1:end], id_field)
            case["ID"], case["Title"], case["Section"] = cid, title, section
            if args.only_new and case["TMS ID"]:
                skipped += 1
                continue
            if args.results:
                case["Result"], case["Result comment"] = status_of(case["_live"], result_map)
            rows += rows_for(case, layout)
            exported += 1
    if not exported and not skipped:
        return _common.verdict("tc-export", ["no `### TC-` cases in the input — nothing to export"], files=files)

    if args.out:
        out = Path(args.out)
    else:
        first = Path(args.files[0])
        out = cfg.path("tms.export_dir") / f"{first.parent.name}-{first.stem}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding=cfg.get("tms.csv_encoding") or "utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=cfg.get("tms.csv_delimiter") or ",")
        writer.writerow([title for _, title in header])
        for row in rows:
            writer.writerow([plain(row.get(column, "")) if strip else row.get(column, "") for column, _ in header])
    _common.info(f"✅ {out}: cases {exported}, rows {len(rows)}, layout {layout}"
                 + (f", skipped with a TMS id {skipped}" if skipped else ""))
    _common.emit({"status": "pass", "gate": "tc-export", "out": str(out), "cases": exported, "rows": len(rows),
                  "skipped_with_tms_id": skipped, "layout": layout, "files": files})
    return _common.EXIT_OK


if __name__ == "__main__":
    _common.run(main)
