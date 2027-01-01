#!/usr/bin/env python3
"""Classify the run argument (a pull request, a ticket key or a module name) and find ticket keys in PR text.

WHY. A run can start from a pull request. The dispatcher must tell a PR reference from a ticket key without guessing,
and the ticket behind a PR must be found the same way every time: by the tracker's key pattern in the branch name,
title and body — not by the model's reading of them.

  pr-ref.py parse ARG
      ARG is the `{feature}` argument of the run. JSON: `kind` = pr | ticket | name.
        pr     — `https://<host>/<owner>/<repo>/pull/<n>[/…]` or `<owner>/<repo>#<n>`: host, owner, repo, number,
                 `ref` (owner/repo#n), `fallback_feature` (`<repo>-pr<n>`, the feature id when the PR has no ticket),
                 `local_repos` (the `[[repos.list]]` names whose git remote is owner/repo; [] when none matches).
        ticket — ARG matches the ticket key pattern (see below).
        name   — anything else: a module or feature name.
  pr-ref.py ticket --text TEXT [--text TEXT ...]
      Ticket keys found in the texts (branch name, title, body, Jira remote links …), in order of first appearance,
      without duplicates. `tickets: []` is an answer, not an error: the dispatcher then asks the human.

Ticket key pattern: `tracker.ticket_branch_pattern` when set; otherwise `tracker.prefix` followed by an optional `-` and
digits; otherwise the common form `ABC-123`.

Exit codes: 0 answer given · 3 config · 64 usage · 1 internal error.
"""
from __future__ import annotations

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config

from _prref import parse, tickets


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("pr-ref.py", __doc__, "pr-ref.py parse ARG | pr-ref.py ticket --text TEXT [--text TEXT ...]")
    parser.add_argument("mode", choices=["parse", "ticket"])
    parser.add_argument("arg", nargs="?", help="parse: the run's {feature} argument")
    parser.add_argument("--text", action="append", default=[], help="ticket: a text to search (repeatable)")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    if args.mode == "parse":
        if not args.arg:
            raise _common.UsageError("parse needs ARG")
        out = parse(cfg, args.arg)
        _common.info(f"pr-ref: {args.arg} -> {out['kind']}" + (f" {out['ref']}, local repos: "
                     f"{', '.join(out['local_repos']) or 'none matched'}" if out["kind"] == "pr" else ""))
        _common.emit(out)
        return _common.EXIT_OK
    if not args.text:
        raise _common.UsageError("ticket needs at least one --text")
    found = tickets(cfg, args.text)
    _common.info(f"pr-ref: ticket keys found: {', '.join(found) or 'none — ask the human for the ticket'}")
    _common.emit({"tickets": found})
    return _common.EXIT_OK


if __name__ == "__main__":
    _common.run(main)
