#!/usr/bin/env python3
"""Insert Phase 4 static verdicts into a test-case file — the mechanics by script, not by a sub-agent.

Measured before: a separate sub-agent did the insertion in four runs — 25-48 editor calls each, with no judgement.
Verdicts are produced by the main session or a verdict sub-agent (brief: references/roles/briefs.md, Phase 4); they
arrive here as a file where every verdict sits under the heading of its case:

    ### TC-1.2
    **Static verdict:** 🟡 Partly — the runtime part live
      • Why: …
      • Action: …

The verdict goes to the end of the case section `### TC-…` in the test-case file — before the `---` separator when
one closes the section. A case that already has `**Static verdict:**` is not touched (reported as "already had"); a
reference stub with `Deferred reason:` is not touched either (Phase 4 Step 1 leaves them as they are; the Phase 5
close-out check `check-tc-verdicts.py` counts them as closed too).

  insert-static-verdicts.py TC_FILE VERDICTS_FILE [VERDICTS_FILE ...] [--dry-run]

Prints (JSON): inserted · already had · deferred · verdicts without a case in the file (names) · cases without a
verdict after the insertion (names). A verdict without a case, a case without a verdict, or a verdict block that does
not start with `**Static verdict:**` is a violation (exit 2): completeness by names, not by a number.
The edit is idempotent: running it again inserts nothing.

Exit codes: 0 complete · 2 violation (see above) · 4 TC file or verdicts file missing · 64 usage error.
This script needs no config file.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common  # noqa: E402

HEAD = re.compile(r"^### (TC-[^\s:—]+)")
END = re.compile(r"^#{2,3} ")


def verdicts(paths):
    out, cur = {}, None
    for path in paths:
        for line in _common.read_text(path, "verdicts file").split("\n"):
            match = HEAD.match(line)
            if match:
                cur = match.group(1).rstrip(".")
                out[cur] = []
            elif END.match(line):
                cur = None
            elif cur:
                out[cur].append(line)
    # The `---` the verdict writer put between blocks already exists between cases in the TC file — do not duplicate.
    clean = lambda block: re.sub(r"(?:\n\s*---\s*)+$", "", "\n".join(block).strip()).strip()
    return {case_id: clean(block) for case_id, block in out.items() if clean(block)}


def main(argv):
    _, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("insert-static-verdicts.py", __doc__,
                             "insert-static-verdicts.py TC_FILE VERDICTS_FILE [VERDICTS_FILE ...] [--dry-run]")
    parser.add_argument("tc_file", metavar="TC_FILE")
    parser.add_argument("verdict_files", nargs="+", metavar="VERDICTS_FILE")
    parser.add_argument("--dry-run", action="store_true", help="report only; do not modify the file")
    args = parser.parse_args(argv)
    tc_path, vfiles = args.tc_file, args.verdict_files
    found = verdicts(vfiles)
    bad_form = [last for last, block in found.items() if not block.startswith("**Static verdict:**")]
    lines = _common.read_text(tc_path, "test-case file").split("\n")
    starts = [(i, HEAD.match(line).group(1).rstrip(".")) for i, line in enumerate(lines) if HEAD.match(line)]
    out, pos, done, had, without, deferred = [], 0, [], [], [], []
    for _index, (start, tid) in enumerate(starts):
        end = start + 1
        while end < len(lines) and not END.match(lines[end]):
            end += 1
        out += lines[pos:start]
        sec = lines[start:end]
        has = any("**Static verdict:**" in line for line in sec)
        if not has and any("Deferred reason:" in line for line in sec) and tid not in found:
            deferred.append(tid)
            out += sec
            pos = end
            continue
        if tid in found and not has and tid not in bad_form:
            stop = len(sec)
            while stop > 1 and not sec[stop - 1].strip():
                stop -= 1
            if stop > 1 and sec[stop - 1].strip() == "---":
                last = stop - 1
                while last > 1 and not sec[last - 1].strip():
                    last -= 1
                sec = sec[:last] + ["", "", found[tid], ""] + sec[stop - 1:]
            else:
                sec = sec[:stop] + ["", "", found[tid], ""] + sec[stop:]
            done.append(tid)
        elif has:
            had.append(tid)
        else:
            without.append(tid)
        out += sec
        pos = end
    out += lines[pos:]
    names = {case_id for _, case_id in starts}
    orphan = sorted(set(found) - names)
    violations = []
    if bad_form:
        violations.append(f"block does not start with `**Static verdict:**` (not inserted): {', '.join(sorted(bad_form))}")
    if orphan:
        violations.append(f"verdict without a case in the file: {', '.join(orphan)}")
    if without:
        violations.append(f"cases without a verdict: {', '.join(without)}")
    _common.info(f"source: `### TC-…` sections in {tc_path}; verdicts — `### TC-…` in {', '.join(vfiles)}")
    _common.info(f"inserted: {len(done)} · already had: {len(had)} · deferred (Deferred reason): {len(deferred)} "
                 f"· cases in file: {len(starts)}")
    if not args.dry_run and done:
        Path(tc_path).write_text("\n".join(out), encoding="utf-8")
    elif args.dry_run:
        _common.info("(--dry-run: the file was not changed)")
    return _common.verdict("insert-static-verdicts", violations, inserted=done, already_had=had, deferred=deferred,
                           cases=len(starts), dry_run=args.dry_run, file=tc_path)


if __name__ == "__main__":
    _common.run(main)
