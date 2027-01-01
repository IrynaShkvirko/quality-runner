#!/usr/bin/env python3
"""Commit a test file and what it uses in the feature's worktree, only when what is there now has passed.

  commit-test-file.py --feature F --file PATH    after run-test-file.py passed (JSON on stdout)

The plan's other test files are left for their own commit.
Refused: a change since the passing run, a case id missing from the file, anything check-owned-paths.py or
check-test-rules.py names, a locator that no locator file of the feature records, an edit of lines in a shared file
without a new passing run of each test file committed earlier, and run output or installed packages that are not ignored. It never pushes.
Exit codes: 0 committed · 2 refused · 4 no worktree or file, or git refused.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path, PurePosixPath

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _automap
import _config
import _testchecks
import _testrun
import _testtree

GATE = "commit-test-file"
NOT_COMMITTED = {"node_modules", "test-results", "playwright-report", "blob-report", ".auth", ".venv", "venv",
                 "__pycache__", ".pytest_cache"}


def _not_run_again(record: dict, plan, name: str) -> list[str]:
    """Test files committed earlier may use a line of a shared file that was edited since: each needs a passing run of
    the files as they are now. Lines that are only added are left to check-tests.py, which runs every test."""
    worktree, others = Path(record["worktree"]), set(plan.test_files) - {name}
    changes = [line.split("\t") for line in
               _testtree.git(worktree, "diff", "HEAD", "--numstat", "--no-renames").splitlines()]
    edited = [path for _, removed, path in changes if removed != "0" and path not in plan.test_files]
    if not edited or not others:
        return []
    committed = _testtree.git(worktree, "ls-tree", "-r", "--name-only", "HEAD", "--", *sorted(others)).splitlines()
    return [f"{other}: lines of {', '.join(edited)} changed since it was committed: run it again (run-test-file.py)"
            for other in committed
            if _testrun.state(record, other)["passed"] != _testrun.fingerprint(record,
                                                                              frozenset(plan.test_files) - {other})]


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("commit-test-file.py", __doc__,
                                 usage="commit-test-file.py [-h] [--config FILE] --feature FEATURE --file PATH")
    parser.add_argument("--feature", required=True, help="feature name: the file name of its feature note")
    parser.add_argument("--file", required=True, help="a test file of the plan, from the repository root")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    record = _testtree.find(cfg.root, args.feature)
    if not record or not Path(record["worktree"]).is_dir():
        raise _common.InputError(f"no test worktree for {args.feature!r}: run automation-worktree.py first")
    plan = _automap.load(cfg, args.feature)
    worktree = Path(record["worktree"])
    if args.file not in plan.test_files or not (worktree / args.file).is_file():
        raise _common.InputError(f"{args.file!r} is not a written test file of the plan")
    others = frozenset(plan.test_files) - {args.file}
    problems, changed = _testchecks.owned_problems(cfg, args.feature, record, plan)
    targets = [target for target in _testchecks.added_targets(record) if target[0] not in others]
    problems += _testchecks.rule_problems(cfg, targets)[0]
    problems += _testchecks.locator_problems(cfg, args.feature, plan, targets)
    problems += [f"{name}: run output or installed packages: add it to .gitignore"
                 for name in changed if NOT_COMMITTED & set(PurePosixPath(name).parts)]
    text = (worktree / args.file).read_text(encoding="utf-8", errors="replace")
    problems += [f"{case}: no test in {args.file} carries this id" for case in plan.file_cases[args.file]
                 if not re.search(re.escape(case) + r"(?![0-9a-z])", text)]
    if _testrun.state(record, args.file)["passed"] != _testrun.fingerprint(record, others):
        problems.append(f"{args.file}: no passing run of the files as they are now (run-test-file.py)")
    problems += _not_run_again(record, plan, args.file)
    if problems:
        return _common.verdict(GATE, problems, file=args.file)
    _testtree.git(worktree, "add", "-A", "--", *record["writable"],
                  *(f":(exclude,literal){name}" for name in sorted(others)))
    staged = _testtree.git(worktree, "diff", "--cached", "--name-only").split()
    if not staged:
        return _common.verdict(GATE, [], file=args.file, committed=[])
    fix = "fix " if _testtree.git(worktree, "ls-tree", "--name-only", "HEAD", "--", args.file).strip() else ""
    _testtree.git(worktree, "commit", "-q", "-m", f"test({args.feature}): {fix}{PurePosixPath(args.file).name}")
    return _common.verdict(GATE, [], file=args.file, committed=staged,
                           commit=_testtree.git(worktree, "rev-parse", "--short", "HEAD").strip())


if __name__ == "__main__":
    _common.run(main)
