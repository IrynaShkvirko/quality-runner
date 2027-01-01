#!/usr/bin/env python3
"""Create the git worktree and branch the tests of an approved plan are written in.

  automation-worktree.py --feature F    under <project>/.worktrees/F (JSON on stdout)

The product's working copy is not switched. The plan must be approved (check-automation-map.py --approved). A second
run keeps the worktree and takes the writable paths from the plan again.
Exit codes: 0 ready · 2 the plan does not pass its check · 4 no map, no test-case file, or git refused.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _automap
import _config
import _testtree

GATE = "automation-worktree"


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("automation-worktree.py", __doc__,
                                 usage="automation-worktree.py [-h] [--config FILE] --feature FEATURE")
    parser.add_argument("--feature", required=True, help="feature name: the file name of its feature note")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    plan = _automap.load(cfg, args.feature)
    problems = _automap.check(cfg, args.feature, plan.files, plan.path, approved=True)
    if problems:
        return _common.verdict(GATE, problems, feature=args.feature)
    if not plan.test_files:
        return _common.verdict(GATE, ["the plan has no test to write"], feature=args.feature)
    record, new = _testtree.create(cfg.root, args.feature, plan.repository, plan.header["Branch"], plan.base_refs,
                                   _testtree.writable_paths(plan.header["Folder"], plan.test_files),
                                   named_base=bool(plan.header.get("Base")))
    return _common.verdict(GATE, [], feature=args.feature, created=new, worktree=record["worktree"],
                           branch=record["branch"], writable=record["writable"])


if __name__ == "__main__":
    _common.run(main)
