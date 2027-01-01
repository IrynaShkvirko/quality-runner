#!/usr/bin/env python3
"""Check the plan and case-to-test map of a feature against the cases' live verdicts.

  check-automation-map.py --feature F              every case has one row and an allowed status
  check-automation-map.py --feature F --approved   and the plan is approved (before anything is written)
  check-automation-map.py --feature F --written    and every listed test exists and carries its case id
  check-automation-map.py --feature F FILE ...     the cases of these test-case files instead

The map is `automation.map`; its form is in the automate skill, references/plan.md. Nothing is written.
Exit codes: 0 pass · 2 violation · 4 no map or no test-case file.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _automap
import _config

GATE = "check-automation-map"


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("check-automation-map.py", __doc__, usage="check-automation-map.py [-h] "
                                 "[--config FILE] --feature FEATURE [--approved] [--written] [FILE ...]")
    parser.add_argument("--feature", required=True, help="feature name: the file name of its feature note")
    parser.add_argument("--approved", action="store_true", help="require an approved plan")
    parser.add_argument("--written", action="store_true", help="require the listed tests to exist")
    parser.add_argument("files", nargs="*", metavar="FILE", help="test-case files (default: those linked to the note)")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    plan = _automap.load(cfg, args.feature, args.files)
    problems = _automap.check(cfg, args.feature, plan.files, plan.path, approved=args.approved, written=args.written)
    return _common.verdict(GATE, problems, feature=args.feature, map=cfg.rel(plan.path))


if __name__ == "__main__":
    _common.run(main)
