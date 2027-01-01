"""The checks of written tests that run them: the target's own type check and lint, repeat runs and the red check.

Each step returns ``(violations, note)``; the note says what was run or why it was skipped.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import _common
import _pyrun
import _redcheck
import _testrun
import _testtree
import _tsrules

LINT_CONFIGS = ("eslint.config.js", "eslint.config.mjs", "eslint.config.cjs", "eslint.config.ts", ".eslintrc",
                ".eslintrc.js", ".eslintrc.cjs", ".eslintrc.json", ".eslintrc.yml", ".eslintrc.yaml")
FAILED_ASSERTION = re.compile(r"\bexpect(\.\w+)*\(")
TSC_ERROR = re.compile(r"^(?P<file>[^\n(]+)\(\d+,\d+\): error ", re.M)


def _nearest(worktree: Path, folder: Path, names: tuple[str, ...]) -> Path | None:
    """The closest directory from ``folder`` up to the worktree root that has one of ``names``."""
    for directory in (folder, *folder.parents):
        if any((directory / name).is_file() for name in names):
            return directory
        if directory == worktree:
            return None
    return None


def types(cfg, worktree: Path, folder: Path, changed: list[str], variables: dict,
          language: str = "typescript") -> tuple[list[str], str]:
    if language == "python":
        return _pyrun.types(cfg, worktree, folder, changed, variables)
    project = _nearest(worktree, folder, ("tsconfig.json",))
    compiler = _testrun.installed(worktree, folder, "tsc")
    if not project or not compiler:
        return [], "skipped: no tsconfig.json or no installed TypeScript"
    code, out, err = _testrun.execute([str(compiler), "--noEmit", "--pretty", "false", "-p", str(project)], project,
                                      variables)
    if not code:
        return [], "tsc passed"
    files = [(project / match.group("file")).resolve() for match in TSC_ERROR.finditer(out)]
    ours = {(worktree / name).resolve(): name for name in changed}
    problems = sorted({f"types: {ours[path]} does not type-check" for path in files if path in ours})
    if problems or files:
        return problems, f"tsc: {len(files)} error(s), {len([path for path in files if path not in ours])} in files " \
                         "this branch did not change"
    return ["types: tsc failed: " + " | ".join(_testrun.scrub(cfg, out + err, variables)[-3:])], "tsc failed"


def lint(cfg, worktree: Path, folder: Path, changed: list[str], variables: dict,
         language: str = "typescript") -> tuple[list[str], str]:
    if language == "python":
        return _pyrun.lint(cfg, worktree, folder, changed, variables)
    project = _nearest(worktree, folder, LINT_CONFIGS)
    linter = _testrun.installed(worktree, folder, "eslint")
    files = [str(worktree / name) for name in changed
             if (worktree / name).is_file() and Path(name).suffix in _tsrules.SUFFIXES
             and project and (worktree / name).is_relative_to(project)]
    if not project or not linter or not files:
        return [], "skipped: no ESLint configuration, no installed ESLint or no file for it"
    code, out, err = _testrun.execute([str(linter), *files], project, variables)
    if not code:
        return [], "eslint passed"
    return ["lint: " + line for line in _testrun.scrub(cfg, out + err, variables)[-15:] if line.strip()], "eslint failed"


def report(out: str) -> tuple[dict[int, list[dict]], list[str]]:
    """({line of a test: each of its runs}, load errors) from Playwright's JSON report."""
    start, end = out.find("{"), out.rfind("}")
    try:
        data = json.loads(out[start:end + 1])
    except ValueError:
        return {}, ["the runner printed no JSON report"]
    found: dict[int, list[dict]] = {}

    def walk(suite: dict, name: str) -> None:
        for spec in suite.get("specs") or []:
            if Path(spec.get("file") or "").name == name:
                found.setdefault(spec.get("line"), []).extend(spec.get("tests") or [])
        for child in suite.get("suites") or []:
            walk(child, name)

    for suite in data.get("suites") or []:
        walk(suite, Path(suite.get("file") or suite.get("title") or "").name)
    return found, [str(error.get("message") or "")[:300] for error in data.get("errors") or []]


def _statuses(runs: list[dict]) -> list[str]:
    return [run.get("status") for run in runs]


def _failed_on_assertion(run: dict) -> bool:
    """Whether an ``expect`` is what failed. A locator that matches nothing also fails a test, and would pass for the
    bug an expected failure is there to show."""
    if "assertion" in run:                                  # pytest says what was raised
        return run["assertion"]
    # not `errors`: their messages quote the source around the failing line, so a later `expect` would match
    messages = (str((result.get("error") or {}).get("message") or "") for result in run.get("results") or [])
    return any(FAILED_ASSERTION.search(_testrun.ANSI.sub("", message)) for message in messages)


def _outside(run: dict, test: _redcheck.Test, file: str) -> dict | None:
    """The first error of a Playwright run that was not thrown in the test's own body. ``test.fail`` takes a failed
    fixture, hook or cleanup for the expected failure too."""
    for result in run.get("results") or []:
        for error in result.get("errors") or []:
            place = error.get("location")
            if place and not (Path(place.get("file") or "").name == file
                              and test.line <= place.get("line", 0) <= test.end):
                return error
    return None


def not_the_bug(run: dict, test: _redcheck.Test, file: str) -> tuple[str, dict | None]:
    """(why, the error to show) when what failed in an expected failure cannot be the filed bug, else ("", None).
    ``file`` is the name of the test file."""
    error = _outside(run, test, file)
    if error:
        return "failed outside its own body", {"results": [{"error": error, "errorLocation": error.get("location")}]}
    if not _failed_on_assertion(run):
        return "failed before its assertion", run
    return "", None


def _failure(cfg, runs: list[dict], variables: dict) -> str:
    """The failing line and the start of the message of what a run failed on, scrubbed. A comparison of lists or
    objects shows what differs only well below its first lines."""
    for run in runs:
        for result in run.get("results") or []:
            error = result.get("error") or {}
            message = str(error.get("message") or "")
            if message:
                head = [line.strip() for line in _testrun.ANSI.sub("", message).split("\n") if line.strip()][:30]
                line = (result.get("errorLocation") or error.get("location") or {}).get("line")
                where = [f"line {line}"] if line else []
                return " | ".join(where + _testrun.scrub(cfg, "\n".join(head), variables))[:900]
    return ""


def new_tests(worktree: Path, record: dict, name: str) -> list[_redcheck.Test]:
    """The tests of ``name`` that have a line added by this branch."""
    path = worktree / name
    added = _testtree.added_lines(record, name)
    read = _pyrun.tests if path.suffix == ".py" else _redcheck.tests
    return [test for test in read(path.read_text(encoding="utf-8"), name)
            if added is None or added.intersection(range(test.line, test.end + 1))]


class Pacer:
    """Keeps ``seconds`` between two runs of the runner, for an app that limits how often it answers. ``limited`` is
    set when a run's output shows that limit."""

    def __init__(self, seconds: float = 0):
        self.seconds, self.runs, self.limited = seconds, 0, False

    def wait(self) -> None:
        if self.runs and self.seconds > 0:
            time.sleep(self.seconds)
        self.runs += 1


def _each(runner: Path, folder: Path, target: str, variables: dict, repeat: int,
          pacer: Pacer) -> tuple[dict, list[str]]:
    """``repeat`` runs of their own, added up."""
    found: dict[int, list[dict]] = {}
    errors: list[str] = []
    for _ in range(repeat):
        once, failed = _play(runner, folder, target, variables, 1, pacer)
        for line, runs in once.items():
            found.setdefault(line, []).extend(runs)
        errors += failed
    return found, errors


def _play(runner: Path, folder: Path, target: str, variables: dict, repeat: int,
          pacer: Pacer) -> tuple[dict, list[str]]:
    # with a pause, each repeat is a run of its own, so the pause falls between them
    if pacer.seconds > 0 and repeat > 1:
        return _each(runner, folder, target, variables, repeat, pacer)
    pacer.wait()
    if target.split("::", 1)[0].endswith(".py"):
        if repeat > 1:                                      # pytest has no repeat of its own
            return _each(runner, folder, target, variables, repeat, pacer)
        found, errors, code, out = _pyrun.play(runner, folder, target, variables)
        err = ""
    else:
        code, out, err = _testrun.execute([str(runner), "test", target, "--retries=0", f"--repeat-each={repeat}",
                                           "--reporter=json"], folder, variables)
        found, errors = report(out)
    failures = [run for runs in found.values() for run in runs if run.get("status") != "expected"]
    if code and _testrun.RATE_LIMITED.search(json.dumps(failures) + " ".join(errors) + err):
        pacer.limited = True
    if code and not found and not errors:
        errors = [(err or out).strip()[-300:]]
    return found, errors


def repeats(cfg, runner: Path, folder: Path, worktree: Path, name: str, chosen: list[_redcheck.Test],
            variables: dict, repeat: int, pacer: Pacer) -> tuple[list[str], list[dict]]:
    """(violations, one row per new test) from ``repeat`` runs without retries."""
    found, errors = _play(runner, folder, (worktree / name).relative_to(folder).as_posix(), variables, repeat,
                          pacer)
    problems, rows = [], []
    for test in chosen:
        runs = found.get(test.line, [])
        statuses = _statuses(runs)
        passed = statuses.count("expected")
        shown = runs
        if len(statuses) < repeat:
            result = "did not run"
        elif "skipped" in statuses:
            result = "skipped"
        elif passed == len(statuses):
            # a run with an error is an expected failure, however it was declared
            found_wrong = [not_the_bug(run, test, Path(name).name) for run in runs
                           if test.expected_failure or any(entry.get("error") for entry in run.get("results") or [])]
            result, wrong_run = next((pair for pair in found_wrong if pair[0]), ("passed", None))
            shown = [wrong_run] if wrong_run else runs
        else:
            result = "flaky" if passed else "failed"
        rows.append({"file": name, "line": test.line, "result": result, "runs": len(statuses), "passed": passed})
        if test.expected_failure or shown is not runs:
            rows[-1]["failed_on"] = _failure(cfg, shown, variables)
        if result != "passed":
            problems.append(f"{name}:{test.line}: {result} ({passed} of {len(statuses)} runs passed)")
    if problems and errors:
        problems += [f"{name}: {line}" for line in _testrun.scrub(cfg, "\n".join(errors), variables)[-5:]]
    return problems, rows


def red_check(runner: Path, folder: Path, worktree: Path, name: str, chosen: list[_redcheck.Test],
              variables: dict, pacer: Pacer) -> tuple[list[str], int, list[str]]:
    """(violations, assertions checked, expected failures that cannot be checked). The spec is not touched: a copy
    beside it carries the broken assertion and is removed."""
    path = worktree / name
    stem, dot, suffix = path.name.rpartition(".spec.")
    if not dot:
        stem, dot, suffix = path.name.rpartition(".test.")
    if path.suffix == ".py":
        copy = path.with_name(f"test_qr_red_{path.name}")
    elif dot:
        copy = path.with_name(f"{stem}.qr-red{dot}{suffix}")
    else:
        raise _common.InputError(f"{name}: a test file ends in .spec.*, .test.* or .py")
    problems, checked, unchecked = [], 0, []
    try:
        for test in chosen:
            if test.expected_failure:
                unchecked.append(f"{name}:{test.line}")
                continue
            if not test.assertions:
                problems.append(f"{name}:{test.line}: no assertion in the test itself")
            for line, broken in test.assertions:
                copy.write_text(broken, encoding="utf-8")
                chosen_one = f"::{test.name}" if path.suffix == ".py" else f":{test.line}"
                found, _ = _play(runner, folder, f"{copy.relative_to(folder).as_posix()}{chosen_one}", variables, 1,
                                 pacer)
                statuses = _statuses(found.get(test.line, []))
                checked += 1
                if not statuses:
                    problems.append(f"{name}:{line}: the red check did not run")
                elif all(status == "expected" for status in statuses):
                    problems.append(f"{name}:{line}: the test passes with this assertion made impossible: it never runs")
    finally:
        copy.unlink(missing_ok=True)
    return problems, checked, unchecked
