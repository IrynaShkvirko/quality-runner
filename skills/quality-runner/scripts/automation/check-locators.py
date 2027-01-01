#!/usr/bin/env python3
"""Check that every element the plan needs on a screen has a locator explored in the live app.

  check-locators.py --feature F    every screen of the plan except `api` (JSON on stdout)

Run it before a test is written. `requests` lists the elements with no role, label or test id: the developers are
asked for one, product code is not edited.
Exit codes: 0 pass · 2 a screen or element is not explored · 4 no map or no test-case file.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _automap
import _config
import _locators

GATE = "check-locators"


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("check-locators.py", __doc__,
                                 usage="check-locators.py [-h] [--config FILE] --feature FEATURE")
    parser.add_argument("--feature", required=True, help="feature name: the file name of its feature note")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    plan = _automap.load(cfg, args.feature)
    problems = _automap.check(cfg, args.feature, plan.files, plan.path)
    if problems:
        return _common.verdict(GATE, problems, feature=args.feature)
    problems, requests = _locators.check(cfg, args.feature, plan.screens)
    return _common.verdict(GATE, problems, feature=args.feature, requests=requests,
                           screens=[screen["screen"] for screen in plan.screens if screen["screen"] != "api"])


if __name__ == "__main__":
    _common.run(main)
