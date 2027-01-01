#!/usr/bin/env python3
"""Run one planned test file in the feature's worktree, without retries, and count its failed runs.

  run-test-file.py --feature F --file PATH [--env NAME]   run it (PATH as the plan names it; JSON on stdout)
  run-test-file.py --feature F --file PATH --reset        start the count again: the main session, on the human's word

After `automation.max_attempts` failed runs the file is not run again: stop and ask the human. A pass clears the count.
The run gets BASE_URL, API_URL, TEST_DATA_PREFIX and the role variables of the environment.
Exit codes: 0 passed · 2 failed or stopped · 3 config · 4 no worktree, file, runner or writable environment · 64 usage.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _automap
import _checkrun
import _config
import _pyrun
import _redcheck
import _testrun
import _testtree

GATE = "run-test-file"


def _run_python(runner: Path, folder: Path, target: str, variables: dict) -> tuple[bool, str]:
    """(passed, output). pytest exits 0 and prints only ``x`` for an expected failure, so the output also says where
    each one failed, and a setup or cleanup that broke under an xfail mark fails the run."""
    found, _, code, output = _pyrun.play(runner, folder, target, variables)
    passed, lines = code == 0, []
    for run in [run for runs in found.values() for run in runs]:
        error = run["results"][0]["error"]
        if not error:
            continue
        passed = passed and run["status"] != "unexpected"
        where = run["results"][0]["errorLocation"]
        label = "expected failure" if run["status"] == "expected" else "failure"
        place = f" at line {where['line']}" if where else ""
        lines.append(f"{label}{place}: {' | '.join(error['message'].splitlines()[:4])}")
    return passed, "\n".join([output.rstrip(), *lines])


def _run_typescript(runner: Path, folder: Path, target: str, variables: dict) -> tuple[bool, str]:
    """The line reporter says nothing about an expected failure and ``test.fail`` accepts any failure, so the JSON
    report tells where each one failed and fails the run when that cannot be the filed bug."""
    with tempfile.TemporaryDirectory() as temporary:
        report = Path(temporary) / "report.json"
        code, out, err = _testrun.execute([str(runner), "test", target, "--retries=0", "--reporter=line,json"], folder,
                                          {**variables, "PLAYWRIGHT_JSON_OUTPUT_NAME": str(report)})
        found = _checkrun.report(report.read_text(encoding="utf-8"))[0] if report.is_file() else {}
    passed, output = code == 0, out + err
    failures = [(line, run) for line, runs in found.items() for run in runs
                if run.get("status") == "expected" and any(entry.get("error") for entry in run.get("results") or [])]
    if not failures:
        return passed, output
    file = Path(target).name
    tests = {test.line: test for test in _redcheck.tests((folder / target).read_text(encoding="utf-8"), target)}
    lines = []
    for line, run in failures:
        why, shown = _checkrun.not_the_bug(run, tests[line], file) if line in tests else ("", None)
        passed = passed and not why
        first = (shown or run)["results"][0]
        place = (first.get("errorLocation") or {}).get("line")
        message = str((first.get("error") or {}).get("message") or "")
        lines.append(f"test at line {line}, {why or 'expected failure'}, at line {place}: "
                     f"{' | '.join(message.splitlines()[:4])}")
    return passed, "\n".join([output.rstrip(), *lines])


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("run-test-file.py", __doc__, usage="run-test-file.py [-h] [--config FILE] "
                                 "--feature FEATURE --file PATH [--env NAME] [--reset]")
    parser.add_argument("--feature", required=True, help="feature name: the file name of its feature note")
    parser.add_argument("--file", required=True, help="a test file of the plan, from the repository root")
    parser.add_argument("--env", default="", help="environment name (default: envs.default)")
    parser.add_argument("--reset", action="store_true", help="clear the count of failed runs")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    record = _testtree.find(cfg.root, args.feature)
    if not record or not Path(record["worktree"]).is_dir():
        raise _common.InputError(f"no test worktree for {args.feature!r}: run automation-worktree.py first")
    plan = _automap.load(cfg, args.feature)
    if args.file not in plan.test_files:
        raise _common.InputError(f"{args.file!r} is not a test file of the plan: {', '.join(plan.test_files)}")
    state = _testrun.state(record, args.file)
    if args.reset:
        _testrun.save(record, args.file, {"failed": 0, "passed": ""})
        return _common.verdict(GATE, [], file=args.file, attempts=0)
    limit = int(cfg.get("automation.max_attempts"))
    stop = f"{args.file}: {limit} failed runs. Stop: show the human what fails and ask how to go on."
    if state["failed"] >= limit:
        return _common.verdict(GATE, [stop], file=args.file, attempts=state["failed"], stop=True)
    worktree = Path(record["worktree"])
    folder = worktree / plan.header["Folder"]
    if not (worktree / args.file).is_file():
        raise _common.InputError(f"{args.file} is not written yet")
    variables = _testrun.environment(cfg, args.env)
    find = _pyrun.pytest if args.file.endswith(".py") else _testrun.playwright
    runner = find(worktree, folder)
    target = (worktree / args.file).relative_to(folder).as_posix()
    run = _run_python if args.file.endswith(".py") else _run_typescript
    passed, output = run(runner, folder, target, variables)
    failed = 0 if passed else state["failed"] + 1
    passing = _testrun.fingerprint(record, frozenset(plan.test_files) - {args.file}) if passed else ""
    _testrun.save(record, args.file, {"failed": failed, "passed": passing})
    problems = [] if passed else [f"{args.file}: the run failed ({failed} of {limit})"]
    if not passed and _testrun.RATE_LIMITED.search(output):
        problems.append(f"{args.file}: {_testrun.RATE_HINT}")
    if failed >= limit:
        problems.append(stop)
    return _common.verdict(GATE, problems, file=args.file, attempts=failed, stop=failed >= limit,
                           output=_testrun.scrub(cfg, output, variables))


if __name__ == "__main__":
    _common.run(main)
