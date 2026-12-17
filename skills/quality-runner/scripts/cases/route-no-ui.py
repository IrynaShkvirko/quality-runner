#!/usr/bin/env python3
"""Route a finding that is reachable only without the UI, by the project setting ``qa.no_ui_findings``.

A "no-UI finding" is one the role can reach only by a direct request under its own credentials (curl, DevTools, the
API) - no screen offers the action. Whether it is a bug of the feature or a security-backlog entry is a project
decision, not a fixed rule of the method, so it lives in the config and every phase asks this script (or reads the
same table in references/config.md) instead of deciding in prose:

  qa.no_ui_findings          oracle states the limit       no oracle
  bug-with-oracle (default)  new-bug (quote the oracle)     security-backlog
  ui-only-bug-in-security    security-backlog               security-backlog
  always-bug                 new-bug (quote the oracle)     new-bug, expectation "from code, to confirm"
  ask                        ask (the human, Phase 6 gate)  ask (the human, Phase 6 gate)

"Oracle" = the ticket, the documentation or the permission matrix states the refusal / limit the server breaks.
Whatever the value, a finding routed to the security backlog is listed in the Phase 6 report, and the human may move
it to the bugs at the gate.

  route-no-ui.py --oracle yes|no      the disposition of one finding (JSON on stdout)
  route-no-ui.py                      the project's setting and the whole table (JSON on stdout)

An unknown value of ``qa.no_ui_findings`` is a config error (exit 3).
"""
from __future__ import annotations

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config

GATE = "route-no-ui"

# setting -> (disposition with an oracle, disposition without one)
TABLE = {
    "bug-with-oracle": ("new-bug", "security-backlog"),
    "ui-only-bug-in-security": ("security-backlog", "security-backlog"),
    "always-bug": ("new-bug", "new-bug"),
    "ask": ("ask", "ask"),
}
EXPECTED = {
    "new-bug": "quote the oracle with its source under Expected",
    "security-backlog": "record the channel and the threat model in qa.security_backlog; list it in the Phase 6 report",
    "ask": "show it at the Phase 6 gate with the evidence; the human decides bug or security backlog",
}
RISK = {
    "bug-with-oracle": "a server hole that no source documents waits in the security backlog until someone reads it",
    "ui-only-bug-in-security": "a refusal the product promises but the server does not enforce is not filed as a bug "
                               "unless someone triages the security backlog",
    "always-bug": "tickets may carry expectations taken from the code alone; developers may push back on them",
    "ask": "every such finding costs a decision at the Phase 6 gate",
}


def route(setting: str, oracle: bool) -> dict:
    disp = TABLE[setting][0 if oracle else 1]
    expected = EXPECTED[disp]
    if disp == "new-bug" and not oracle:
        expected = "no oracle: mark the expectation 'from code, to confirm' (Basis: team decision, level code-only)"
    return {"setting": setting, "oracle": oracle, "disposition": disp, "expected": expected}


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("route-no-ui.py", __doc__,
                              usage="route-no-ui.py [-h] [--config FILE] [--oracle {yes,no}]")
    parser.add_argument("--oracle", choices=["yes", "no"],
                   help="does the ticket / documentation / permission matrix state the limit the server breaks?")
    args = parser.parse_args(argv)
    setting = _config.load(cfg_arg).no_ui_findings()
    if args.oracle:
        out = route(setting, args.oracle == "yes")
        _common.info(f"qa.no_ui_findings = {setting}; oracle: {args.oracle} -> {out['disposition']}")
        _common.emit({"gate": GATE, "status": "pass", **out})
    else:
        _common.emit({"gate": GATE, "status": "pass", "setting": setting, "risk": RISK[setting],
                      "table": {situation: {"oracle": routes[0], "no_oracle": routes[1]} for situation, routes in TABLE.items()}})
    return _common.EXIT_OK


if __name__ == "__main__":
    _common.run(main)
