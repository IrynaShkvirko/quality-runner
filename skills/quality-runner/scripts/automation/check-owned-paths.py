#!/usr/bin/env python3
"""Check that the files changed in a feature's test worktree are the ones its plan allows. Run it before each commit.

  check-owned-paths.py --feature F    every change since the base commit, however it was made (JSON on stdout)

A violation: a change outside the writable paths, a test file the plan does not name, a changed dependency file
while the plan lists no new package, or a test file whose screen has no explored locators (check-locators.py).
Exit codes: 0 pass · 2 violation · 4 no worktree, map or test-case file.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _automap
import _config
import _testchecks
import _testtree

GATE = "check-owned-paths"

def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("check-owned-paths.py", __doc__,
                                 usage="check-owned-paths.py [-h] [--config FILE] --feature FEATURE")
    parser.add_argument("--feature", required=True, help="feature name: the file name of its feature note")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    record = _testtree.find(cfg.root, args.feature)
    if not record or not Path(record["worktree"]).is_dir():
        raise _common.InputError(f"no test worktree for {args.feature!r}: run automation-worktree.py first")
    plan = _automap.load(cfg, args.feature)
    problems, changed = _testchecks.owned_problems(cfg, args.feature, record, plan)
    return _common.verdict(GATE, problems, feature=args.feature, worktree=record["worktree"], changed=changed)


if __name__ == "__main__":
    _common.run(main)
