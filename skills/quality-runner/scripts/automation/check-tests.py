#!/usr/bin/env python3
"""Check the committed tests of a feature by running them, in this order, stopping after a failed static step.

  check-tests.py --feature F [--env NAME]     JSON on stdout

1. the plan, only planned paths changed, the static rules (check-test-rules.py)
2. the target's own type check and lint on the changed files: tsc and ESLint, or mypy and ruff
3. each new test `automation.repeat` times without retries: a mixed result is flaky, not passed
4. the red check: each assertion of a new test is made impossible in a copy, and the test must then fail

A planned case that no test carries is a violation too, and the written tests are still run.

The result is recorded for the commit that was checked, with the product files that differed from its base: the
running app may have had them.
Exit codes: 0 pass · 2 violation · 3 config · 4 no worktree, plan, runner or writable environment · 64 usage.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path, PurePosixPath

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _automap
import _checkrun
import _config
import _pyrun
import _testchecks
import _testrun
import _testtree

GATE = "check-tests"


def static_problems(cfg, feature: str, record: dict, plan) -> list[str]:
    problems = _automap.check(cfg, feature, plan.files, plan.path, approved=True)
    problems += _testchecks.owned_problems(cfg, feature, record, plan)[0]
    targets = _testchecks.added_targets(record)
    problems += _testchecks.rule_problems(cfg, targets)[0]
    problems += _testchecks.locator_problems(cfg, feature, plan, targets)
    return problems


def local_changes(cfg, record: dict, plan) -> list[dict]:
    """What a running app may have that the tests' branch does not, in the project and every configured repository."""
    repositories = [cfg.abs(row["path"]) for row in cfg.get("repos.list") or []
                    if row.get("path") and row.get("role") != "docs"]
    leave_out = [cfg.path("qa.root").resolve(), cfg.root.resolve() / "quality-runner.toml"]
    folder = PurePosixPath(plan.header["Folder"])
    if folder.parts:  # the tests already in the product's copy are not part of the app
        leave_out.append(plan.repository.resolve() / folder)
    return _testtree.local_changes(record, [cfg.root, plan.repository, *repositories], leave_out)


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("check-tests.py", __doc__,
                                 usage="check-tests.py [-h] [--config FILE] --feature FEATURE [--env NAME]")
    parser.add_argument("--feature", required=True, help="feature name: the file name of its feature note")
    parser.add_argument("--env", default="", help="environment name (default: envs.default)")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    record = _testtree.find(cfg.root, args.feature)
    if not record or not Path(record["worktree"]).is_dir():
        raise _common.InputError(f"no test worktree for {args.feature!r}: run automation-worktree.py first")
    plan = _automap.load(cfg, args.feature)
    language = plan.header.get("Language")
    if language not in ("typescript", "python"):
        raise _common.InputError(f"the plan's language is {language!r}: expected typescript or python")
    worktree = Path(record["worktree"])
    if _testtree.git(worktree, "status", "--porcelain").strip():
        raise _common.InputError(f"{worktree} has changes that are not committed: commit them or add them to .gitignore")
    commit = _testtree.git(worktree, "rev-parse", "HEAD").strip()

    def finish(problems: list[str], **details) -> int:
        _testrun.save_check(record, {"commit": commit, "passed": not problems, "local_changes": local, **details})
        return _common.verdict(GATE, problems, feature=args.feature, commit=commit, **details)

    local = local_changes(cfg, record, plan)
    problems = static_problems(cfg, args.feature, record, plan)
    if problems:
        return finish(problems)
    missing = _automap.missing_tests(cfg, args.feature, plan.path)
    changed = _testtree.changed_files(record)
    if missing and not set(plan.test_files) & set(changed):
        return finish(missing)                       # nothing to run, so no runner is needed either
    folder = worktree / plan.header["Folder"]
    variables = _testrun.environment(cfg, args.env)
    runner = (_pyrun.pytest if language == "python" else _testrun.playwright)(worktree, folder)
    type_problems, type_note = _checkrun.types(cfg, worktree, folder, changed, variables, language)
    lint_problems, lint_note = _checkrun.lint(cfg, worktree, folder, changed, variables, language)
    notes = {"types": type_note, "lint": lint_note}
    if type_problems or lint_problems:
        return finish(missing + type_problems + lint_problems, notes=notes)

    repeat = max(1, int(cfg.get("automation.repeat")))
    pacer = _checkrun.Pacer(float(cfg.get("automation.pause_seconds")))
    problems = list(missing)
    rows: list[dict] = []
    unchecked: list[str] = []
    checked = 0
    for name in [name for name in plan.test_files if name in changed]:
        chosen = _checkrun.new_tests(worktree, record, name)
        if not chosen:
            problems.append(f"{name}: no new test found in it")
            continue
        found, file_rows = _checkrun.repeats(cfg, runner, folder, worktree, name, chosen, variables, repeat, pacer)
        rows += file_rows
        if not found:
            found, count, skipped = _checkrun.red_check(runner, folder, worktree, name, chosen, variables, pacer)
            checked += count
            unchecked += skipped
        problems += found
    if problems and pacer.limited:
        problems.append(_testrun.RATE_HINT)
    if not rows and not problems:
        problems.append("the branch has no written test to check")
    return finish(problems, notes=notes, tests=rows, repeat=repeat, assertions_red_checked=checked,
                  expected_failures_not_red_checked=unchecked)


if __name__ == "__main__":
    _common.run(main)
