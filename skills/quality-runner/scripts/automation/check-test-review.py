#!/usr/bin/env python3
"""Check that the written tests of a feature passed an independent review of the commit that is checked out.

  check-test-review.py --feature F      JSON on stdout

The record is `{feature}-review.md` beside the plan: per round a `## Round k` section with the reviewer's lines and
`<!-- TEST-REVIEW round=k commit=SHA verdict=PASS|MUST|EXHAUSTED -->`. It passes when check-tests.py passed the
current commit, the rounds run 1 to at most 3, round 1 compares every planned case, and the last round is about that
commit with PASS and no Must, or EXHAUSTED in the last round (then the open findings are listed for the human).
Exit codes: 0 pass · 2 violation · 3 config · 4 no worktree or plan · 64 usage.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _automap
import _config
import _testreview
import _testrun
import _testtree

GATE = "check-test-review"


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("check-test-review.py", __doc__,
                                 usage="check-test-review.py [-h] [--config FILE] --feature FEATURE")
    parser.add_argument("--feature", required=True, help="feature name: the file name of its feature note")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    record = _testtree.find(cfg.root, args.feature)
    if not record or not Path(record["worktree"]).is_dir():
        raise _common.InputError(f"no test worktree for {args.feature!r}: run automation-worktree.py first")
    plan = _automap.load(cfg, args.feature)
    commit = _testtree.git(Path(record["worktree"]), "rev-parse", "HEAD").strip()
    path = _testreview.review_path(plan.path)
    checked = _testrun.load_check(record)
    if checked.get("commit") != commit or not checked.get("passed"):
        return _common.verdict(GATE, ["check-tests.py has not passed this commit: run it first"], commit=commit)
    problems, found = _testreview.gate(path, commit, plan)
    return _common.verdict(GATE, problems, feature=args.feature, commit=commit, review=cfg.rel(path),
                           rounds=len(found), open_findings=[] if problems else _testreview.open_findings(found))


if __name__ == "__main__":
    _common.run(main)
