#!/usr/bin/env python3
"""Check the Phase 6 writes file: every duplicate search recorded, every approved bug filed once, nothing written twice.

WHY. Phase 6 searches the tracker for duplicates and, after the human's OK on each draft, creates bugs and posts the
run summary on the feature ticket. A search that was not run reads later as "no duplicate"; a re-run of Phase 6 can
create the same bug twice. The writes file (`tracker.write_log`, form: references/markers.md "Writes file") records
each search and each write as it happens; this check holds it to that.

  check-writes.py (--feature KEY | --file PATH)
    * `## Duplicate search`: one row per finding (`BUG-n`); the Query is the JQL or `not searched: <reason>`; a JQL
      names the project (`tracker.project`, else `tracker.prefix`) and, when `tracker.dedup_window` is not `none`,
      the window (`created >= <window>`); Results is a number; Opened lists at most `tracker.dedup_open` keys (or `—`);
      Decision is `new-bug`, `duplicate of <KEY>`, `needs-info` or `not-a-bug`;
    * `## Bugs`: a row for every `new-bug`, with Ticket `<KEY>`, `human: <KEY>` or `not-filed: <reason>`; no key twice;
    * `## Writes`: a created ticket has exactly one `bug` write whose Result is that key; no finding has two `bug`
      writes; at most one `comment` write for `summary`; a `failed:` write leaves its bug `human:` or `not-filed:`;
    * no token-shaped text.

Exit codes: 0 pass · 2 violation · 3 config · 4 file missing · 64 usage · 1 internal error.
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

GATE = "check-writes"
KEY = r"[A-Z][A-Z0-9]+-\d+"
DECISION = re.compile(rf"^(new-bug|needs-info|not-a-bug|duplicate of {KEY})$")
TICKET = re.compile(rf"^(?:({KEY})|human:\s*({KEY})|not-filed:\s*\S.*)$")
KINDS = ("bug", "link", "comment", "publish")
TOKEN = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|ATATT[A-Za-z0-9_\-=]{20,}"
                   r"|glpat-[A-Za-z0-9_\-]{20,}|eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,})|Bearer\s+(?!\$\{)[A-Za-z0-9._~+/\-]{16,}")


sections = _md.sections
rows = _md.table_rows


def check(cfg, path: Path) -> tuple[list[str], dict]:
    text = _common.read_text(path, "writes file")
    sec = sections(text)
    probs: list[str] = []
    for name in ("Duplicate search", "Bugs", "Writes"):
        if name not in sec:
            probs.append(f"no `## {name}` section (write the table head even when it is empty)")
    project = str(cfg.get("tracker.project") or "none").strip()
    if project in ("", "none"):
        project = str(cfg.get("tracker.prefix") or "").strip().rstrip("-")
    window = str(cfg.get("tracker.dedup_window") or "none").strip()
    max_open = int(cfg.get("tracker.dedup_open", 3) or 0)

    decisions: dict[str, str] = {}
    searched = not_searched = 0
    for r in rows(sec.get("Duplicate search", "")):
        if len(r) < 5:
            probs.append(f"Duplicate search: row `{' | '.join(r)}` needs 5 cells")
            continue
        fid, query, results, opened, decision = r[:5]
        if not re.fullmatch(r"BUG-\d+", fid):
            probs.append(f"Duplicate search: finding `{fid}` is not a BUG-n id")
        if fid in decisions:
            probs.append(f"Duplicate search: {fid} has two rows")
        decisions[fid] = decision
        if query.lower().startswith("not searched:"):
            not_searched += 1
            if not query[13:].strip():
                probs.append(f"Duplicate search: {fid} `not searched:` without the reason")
        else:
            searched += 1
            low = query.lower()
            if project and project.lower() not in low:
                probs.append(f"Duplicate search: {fid} query does not name the project {project}")
            if window != "none" and not re.search(r"created\s*>=\s*" + re.escape(window.lower()), low):
                probs.append(f"Duplicate search: {fid} query has no window `created >= {window}` (tracker.dedup_window)")
            if not re.fullmatch(r"\d+", results):
                probs.append(f"Duplicate search: {fid} Results `{results}` is not a number")
            keys = re.findall(KEY, opened)
            if max_open and len(keys) > max_open:
                probs.append(f"Duplicate search: {fid} opened {len(keys)} candidates > tracker.dedup_open = {max_open}")
        if not DECISION.match(decision):
            probs.append(f"Duplicate search: {fid} decision `{decision}` is not new-bug / duplicate of KEY / needs-info / not-a-bug")

    bugs: dict[str, str] = {}
    created: dict[str, str] = {}
    for r in rows(sec.get("Bugs", "")):
        if len(r) < 3:
            probs.append(f"Bugs: row `{' | '.join(r)}` needs 3 cells")
            continue
        fid, ticket = r[0], r[2]
        bugs[fid] = ticket
        m = TICKET.match(ticket)
        if not m:
            probs.append(f"Bugs: {fid} ticket `{ticket}` is not KEY / human: KEY / not-filed: reason")
            continue
        key = m.group(1) or m.group(2)
        if key:
            if key in created.values():
                probs.append(f"Bugs: {key} is the ticket of two findings")
            created[fid] = key
        if decisions.get(fid) not in (None, "new-bug"):
            probs.append(f"Bugs: {fid} is filed, but its duplicate-search decision is `{decisions[fid]}`")
    for fid, d in decisions.items():
        if d == "new-bug" and fid not in bugs:
            probs.append(f"Bugs: {fid} is a new-bug with no row (a ticket, `human: KEY` or `not-filed: reason`)")

    bug_writes: dict[str, list[str]] = {}
    summary_comments = 0
    for r in rows(sec.get("Writes", "")):
        if len(r) < 5:
            probs.append(f"Writes: row `{' | '.join(r)}` needs 5 cells")
            continue
        kind, fid, result = r[1].lower(), r[3], r[4]
        if kind not in KINDS:
            probs.append(f"Writes: kind `{r[1]}` is not one of {', '.join(KINDS)}")
        if kind == "bug":
            bug_writes.setdefault(fid, []).append(result)
        if kind == "comment" and fid.lower() == "summary" and not result.lower().startswith("failed:"):
            summary_comments += 1
    for fid, results in bug_writes.items():
        ok = [x for x in results if not x.lower().startswith("failed:")]
        if len(ok) > 1:
            probs.append(f"Writes: {fid} was created twice ({', '.join(ok)}) — close the extra ticket and keep one row")
        ticket = bugs.get(fid, "")
        if not ok and ticket and TICKET.match(ticket) and TICKET.match(ticket).group(1):
            probs.append(f"Writes: {fid} has only failed writes, but Bugs says it was created as {ticket}")
    for fid, key in created.items():
        if bugs[fid].startswith("human:"):
            continue
        hits = [x for x in bug_writes.get(fid, []) if x == key]
        if len(hits) != 1:
            probs.append(f"Writes: {fid} → {key} has no `bug` write with that result (record each write when it happens)")
    if summary_comments > 1:
        probs.append(f"Writes: the summary comment was posted {summary_comments} times")
    for n, line in enumerate(text.splitlines(), 1):
        if TOKEN.search(line):
            probs.append(f"line {n}: token-shaped text — remove it (the value is not printed here)")

    summary = {"findings": len(decisions), "searched": searched, "not_searched": not_searched,
               "new_bugs": sum(1 for d in decisions.values() if d == "new-bug"),
               "filed": len([f for f in created if not bugs[f].startswith("human:")]),
               "filed_by_human": len([f for f in created if bugs[f].startswith("human:")]),
               "not_filed": len([b for b in bugs.values() if b.lower().startswith("not-filed:")]),
               "summary_comment": summary_comments}
    return probs, summary


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    p = _common.make_parser("check-writes.py", __doc__, "check-writes.py (--feature KEY | --file PATH)")
    p.add_argument("--feature", metavar="KEY")
    p.add_argument("--file", metavar="PATH")
    a = p.parse_args(argv)
    if bool(a.feature) == bool(a.file):
        raise _common.UsageError("give exactly one of --feature KEY or --file PATH")
    cfg = _config.load(cfg_arg)
    path = Path(a.file) if a.file else cfg.path("tracker.write_log", feature=a.feature)
    probs, s = check(cfg, path)
    _common.info(f"writes: findings {s['findings']} · searched {s['searched']} · not searched {s['not_searched']} · "
                 f"new bugs {s['new_bugs']} · filed {s['filed']} · by the human {s['filed_by_human']} · not filed "
                 f"{s['not_filed']} · summary comment {s['summary_comment']} · problems {len(probs)}")
    return _common.verdict(GATE, probs, file=cfg.rel(path), **s)


if __name__ == "__main__":
    _common.run(main)
