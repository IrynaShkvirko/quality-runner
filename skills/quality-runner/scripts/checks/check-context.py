#!/usr/bin/env python3
"""Check the context file of Phase 1 Step 0, and that no secret leaked into the project.

WHY. Step 0 reads the ticket, its links and its pull requests through MCP servers or commands. Large outputs get cut,
a linked issue may be forbidden, a connection may be down — and a silently dropped item reads later as "the ticket says
nothing about it". This check makes every gap visible: each connection has a status, each item a read status, each
link an item or a stated reason, each configured Jira field and PR part an entry.

  check-context.py check (--feature KEY | --file PATH)
      The context file (`context.file`, form: references/markers.md "Context file"):
        * header line `> feature: … · fetched: … · store: …`; a run started from a pull request adds
          `entry: pr <owner/repo#n>` (that PR must be an item) and, when it has no ticket, `ticket: none (<why>)` —
          the missing ticket then heads the gaps line;
        * `## Connections`: a row for EVERY source (jira, github, figma), configured or not, status connected / failed /
          not-configured; `failed` and `not-configured` name a `fallback:` and what it means for the run;
        * `## Items`: every `### CTX-n · <kind> · <ref>` has Source, Status (complete / truncated / not-accessible /
          skipped); `truncated` has `**Truncated:**`, `not-accessible` has `**Error:**`, `skipped` has `**Reason:**`;
          read items have `**Updated:**` (a pr item: with `head <sha>`); a design item has `**Design:**`
          and `**Digest:**`, and at most `context.figma.max_frames` designs are read; issue items name every `context.jira.fields` row in `**Fields:**`; a pr item
          names every `context.github.parts` entry in `**Parts:**`;
        * `## Links`: every row's Item is an existing CTX-n or `skipped: …` / `not-accessible: …`; every issue read at
          a depth below `context.link_depth` states `**Links:** N`, and N rows come from it;
        * store mode: `links` keeps no quoted text, `excerpt` keeps at most `context.excerpt_chars` per item;
          at most `context.max_items` items; no token-shaped text and no diff hunks.
      Prints the read counts and one `Context gaps:` line — `none`, or every source that is not connected, every item
      that is not complete and every link that was not read, with the reason. The Phase 1 gate report and note §5
      "Knowledge limits" carry that line verbatim (check-gate-report.py requires it in a P1 report).

  check-context.py digest --file PATH [--file PATH ...]
      The content fingerprint of an issue item: the text of its configured fields and comments, written by the collector
      into scratch files in the order of `context.jira.fields`, whitespace-normalised and hashed (sha256, first 16 hex).
      Goes into the item as `**Digest:** sha256:…`; the freshness check compares it, so a status move or a reassignment
      (which changes Jira's update time) is not a change, and an edit of the text is.

  check-context.py fresh (--feature KEY | --file PATH) --current JSON [--note NOTE]
      The freshness check at the start of Phases 2–6 and before the first Phase 5 card. JSON (written by the agent from
      fresh metadata calls): `{"checked": "<time>", "phase": "P3", "items": {"CTX-1": {"digest": "sha256:…",
      "links": 3}, "CTX-3": {"head": "<sha>"}}, "new": [{"kind": "pr", "ref": "owner/repo#45"}],
      "not_checked": {"CTX-5": "<error>"}}`. Every item read before (complete / truncated) must be in `items` or in
      `not_checked`. A changed digest, a changed link count, a moved PR head or a new item is a change; for a moved head
      the changed files are listed from the local clone (`git diff --name-only old new`) when both commits are there.
      With `--note`, the Phase 2 rules (`#### R-…` blocks) that cite a changed item (`CTX-n`) are named. A change the
      human already accepted (`**Accepted:** <digest or head> · …` on the item) is reported as known, not as new.
      Prints one `Context freshness:` line for the gate report. Exit 2 when something changed (stop and ask the human:
      continue on the snapshot · refresh and re-check the affected rules or cases · go back to an earlier phase) or the
      input is incomplete; 0 when unchanged.

  check-context.py secrets [--file PATH ...]
      Every name in `context.secret_env` is set in the environment (names only are printed), and no project file
      carries a token: `.mcp.json`, the config, the context files, the writes files and the run journals (+ `--file`). A literal value
      of a `secret_env` variable, a token-shaped string, or an `Authorization` header in `.mcp.json` that is not a
      `${VAR}` reference is a violation; the value itself is never printed.

Exit codes: 0 pass · 2 violation · 3 config · 4 input missing · 64 usage · 1 internal error.
"""
from __future__ import annotations


from pathlib import Path

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config

from _context import GATE, check_file, check_secrets, digest_text, fresh  # the logic lives in _context.py (importable); this file is the CLI


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("check-context.py", __doc__, "check-context.py check|fresh (--feature KEY | --file PATH) "
                            "[--current JSON] [--note NOTE] | check-context.py digest --file PATH ... | "
                            "check-context.py secrets [--file PATH ...]")
    parser.add_argument("mode", choices=["check", "fresh", "digest", "secrets"])
    parser.add_argument("--current", metavar="JSON", help="fresh: the current observations")
    parser.add_argument("--note", metavar="NOTE", help="fresh: the feature note, to name the rules that cite a changed item")
    parser.add_argument("--feature", metavar="KEY", help="check: the feature (ticket key) whose context.file to check")
    parser.add_argument("--file", metavar="PATH", action="append", default=[],
                   help="check: the context file; secrets: an extra file to scan (repeatable)")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    if args.mode == "secrets":
        probs, extra = check_secrets(cfg, args.file)
        _common.info(f"secrets: {extra['files_scanned']} file(s) scanned · env names {len(extra['env_names'])}, "
                     f"missing {len(extra['env_missing'])} · problems {len(probs)}")
        return _common.verdict(GATE, probs, mode="secrets", **extra)
    if args.mode == "digest":
        if not args.file:
            raise _common.UsageError("digest needs --file PATH (one per field, in the order of context.jira.fields)")
        digest = digest_text([_common.read_text(field_file, "field text") for field_file in args.file])
        _common.info(f"digest: {digest}")
        _common.emit({"digest": digest, "files": len(args.file)})
        return _common.EXIT_OK
    if bool(args.feature) == bool(args.file):
        raise _common.UsageError(f"{args.mode} needs exactly one of --feature KEY or --file PATH")
    path = Path(args.file[0]) if args.file else cfg.path("context.file", feature=args.feature)
    if args.mode == "fresh":
        if not args.current:
            raise _common.UsageError("fresh needs --current JSON")
        probs, out = fresh(cfg, path, args.current, args.note)
        _common.info(out["freshness_line"])
        status = "violation" if probs else ("changed" if out["changes"] else "pass")
        _common.emit({"gate": GATE, "mode": "fresh", "status": status, "violations": probs, **out})
        for violation in probs:
            _common.info(violation)
        if out["changes"]:
            _common.info("changed: stop and ask the human — continue on the snapshot · refresh and re-check the "
                         "affected rules or cases · go back to an earlier phase")
        return _common.EXIT_VIOLATION if (probs or out["changes"]) else _common.EXIT_OK
    probs, summary = check_file(cfg, path)
    conn = ", ".join(f"{source} {status}" for source, status in summary["connections"].items()) or "none"
    _common.info(f"context: {summary['items']} items · complete {summary['complete']} · truncated "
                 f"{summary['truncated']} · not accessible {summary['not_accessible']} · skipped {summary['skipped']} "
                 f"· connections: {conn} · problems {len(probs)}")
    _common.info(summary["gaps_line"])
    return _common.verdict(GATE, probs, mode="check", file=cfg.rel(path), **summary)


if __name__ == "__main__":
    _common.run(main)
