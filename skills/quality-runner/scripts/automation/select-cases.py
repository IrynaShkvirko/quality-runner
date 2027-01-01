#!/usr/bin/env python3
"""List which test cases of a feature become automated tests, by their live verdicts.

  select-cases.py --feature F              the cases of the feature's test-case files (JSON on stdout)
  select-cases.py --feature F FILE ...     the cases of these files instead

`chosen`: passed live. `expected_failure`: failed live with a filed bug. `left_out`: every other case, with its
reason. Nothing is written. Exit codes: 0 listed · 2 the files hold no `### TC-` case · 4 no test-case file.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config
import _selection

GATE = "select-cases"


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("select-cases.py", __doc__,
                                 usage="select-cases.py [-h] [--config FILE] --feature FEATURE [FILE ...]")
    parser.add_argument("--feature", required=True, help="feature name: the file name of its feature note")
    parser.add_argument("files", nargs="*", metavar="FILE", help="test-case files (default: those linked to the note)")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    files = [Path(name) for name in args.files] or _selection.case_files(cfg, args.feature)
    if not files:
        raise _common.InputError(f"no test-case file under {cfg.rel(cfg.base_dir('qa.test_cases'))} has a **Note:** "
                                 f"line for {args.feature!r}; pass the files")
    for path in files:
        if not path.is_file():
            raise _common.InputError(f"test-case file {path} does not exist")
    result = _selection.select(cfg, args.feature, files)
    counts = {group: len(rows) for group, rows in result.items()}
    violations = [] if any(counts.values()) else ["no `### TC-` cases in the test-case files"]
    warnings = _selection.warnings(cfg, args.feature, result)
    for warning in warnings:
        _common.info(f"{GATE}: {warning}")
    return _common.verdict(GATE, violations, feature=args.feature, counts=counts, warnings=warnings, **result)


if __name__ == "__main__":
    _common.run(main)
