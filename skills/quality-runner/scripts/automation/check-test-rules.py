#!/usr/bin/env python3
"""Check generated TypeScript and Python tests against the rules that need no run (skills/automate/references/test-rules.md).

  check-test-rules.py --feature F       the lines added in the feature's test worktree (JSON on stdout)
  check-test-rules.py FILE ...          these files, whole
  check-test-rules.py --list            the rules, and which are on

Settings: `automation.extra_rules` turns the optional rules on, `automation.rules_off` turns rules off.
Exit codes: 0 pass · 2 violation · 3 config · 4 no worktree or file · 64 usage.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config
import _testchecks
import _testtree

GATE = "check-test-rules"


def targets(cfg, args) -> list[tuple[str, Path, set[int] | None]]:
    """(shown name, file, the lines to report; None means all)."""
    if args.files:
        missing = [name for name in args.files if not Path(name).is_file()]
        if missing:
            raise _common.InputError(f"no such file: {', '.join(missing)}")
        return [(name, Path(name), None) for name in args.files]
    record = _testtree.find(cfg.root, args.feature)
    if not record or not Path(record["worktree"]).is_dir():
        raise _common.InputError(f"no test worktree for {args.feature!r}: run automation-worktree.py first")
    return _testchecks.added_targets(record)


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("check-test-rules.py", __doc__, usage="check-test-rules.py [-h] [--config FILE] "
                                 "(--feature FEATURE | --list | FILE [FILE ...])")
    parser.add_argument("--feature", help="feature name: check what was added in its test worktree")
    parser.add_argument("--list", action="store_true", help="print the rules and which are on")
    parser.add_argument("files", nargs="*", help="files to check whole")
    args = parser.parse_args(argv)
    if sum((bool(args.feature), args.list, bool(args.files))) != 1:
        raise _common.UsageError("pass exactly one of --feature, --list or files")
    cfg = _config.load(cfg_arg)
    enabled = _testchecks.enabled_rules(cfg)
    if args.list:
        _common.emit({"gate": GATE, "status": "pass",
                      "rules": [{"rule": rule.name, "summary": rule.summary, "optional": rule.optional,
                                 "on": rule.name in enabled} for rule in _testchecks.all_rules()]})
        return _common.EXIT_OK
    problems, checked = _testchecks.rule_problems(cfg, targets(cfg, args))
    return _common.verdict(GATE, problems, checked=checked)


if __name__ == "__main__":
    _common.run(main)
