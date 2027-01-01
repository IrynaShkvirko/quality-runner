"""Running Python tests with the target's own pytest: results, the red check's copies, type check and lint.

  pytest(worktree, folder) · command(runner, test) · play(runner, folder, target, variables)
  tests(text, path) -> [_redcheck.Test] · types(...) · lint(...)
"""
from __future__ import annotations

import ast
import json
import re
import shutil
import tempfile
from pathlib import Path

import _common
import _pyrules
import _redcheck
import _testrun

VENVS = (".venv", "venv")
IMPOSSIBLE = b'raise AssertionError("qr-red-check")'
PLUGIN = "qr_report_plugin"
MYPY_ERROR = re.compile(r"^(?P<file>[^\n:]+):\d+:(?:\d+:)? error: ", re.M)


def installed(worktree: Path, folder: Path, name: str) -> Path | None:
    """The tool in the virtual environment of ``folder``, looked for up to the worktree root."""
    for directory in (folder, *folder.parents):
        for venv in VENVS:
            found = directory / venv / "bin" / name
            if found.is_file():
                return found
        if directory == worktree:
            break
    return None


def pytest(worktree: Path, folder: Path) -> Path:
    found = installed(worktree, folder, "pytest")
    if not found:
        raise _common.InputError(f"pytest is not installed for {folder}: create .venv there and install the folder's "
                                 "dependencies first")
    return found


def command(runner: Path, test: str) -> list[str]:
    """No cache folder is written: it would show as a change of the worktree."""
    return [str(runner), test, "-p", "no:cacheprovider"]


def environment(variables: dict) -> dict:
    return {**variables, "PYTHONDONTWRITEBYTECODE": "1"}


def tests(text: str, path: str) -> list[_redcheck.Test]:
    """The tests of a file and, for each assertion, the text with that statement made to fail."""
    try:
        tree = ast.parse(text)
    except SyntaxError as error:
        raise _common.InputError(f"{path} does not parse (line {error.lineno})") from error
    data = text.encode("utf-8")
    starts = [0]
    for line in data.split(b"\n"):
        starts.append(starts[-1] + len(line) + 1)
    out = []
    for name, function in _pyrules.test_functions(tree):
        first = min([function.lineno, *(node.lineno for node in function.decorator_list)])
        marked = any(_pyrules.dotted(node) == "pytest.mark.xfail" for node in function.decorator_list)
        found = _redcheck.Test(first, function.end_lineno, marked, name=name)
        for statement in _pyrules.assertion_statements(function):
            start = starts[statement.lineno - 1] + statement.col_offset
            end = starts[statement.end_lineno - 1] + statement.end_col_offset
            kept = b"\n" * data.count(b"\n", start, end)                       # the line numbers stay
            found.assertions.append((statement.lineno, (data[:start] + IMPOSSIBLE + kept + data[end:]).decode("utf-8")))
        out.append(found)
    return out


def play(runner: Path, folder: Path, target: str, variables: dict) -> tuple[dict, list[str], int, str]:
    """({line of a test: its runs}, load errors, exit code, output) of one pytest run of ``target``, with the runs in
    the form of Playwright's report."""
    file = target.split("::", 1)[0]
    lines = {test.name: test.line for test in tests((folder / file).read_text(encoding="utf-8"), file)}
    with tempfile.TemporaryDirectory() as temporary:
        shutil.copyfile(Path(__file__).with_name("_pyreport.py"), Path(temporary) / f"{PLUGIN}.py")
        report = Path(temporary) / "report.json"
        paths = [temporary, *filter(None, [variables.get("PYTHONPATH")])]
        code, out, err = _testrun.execute(
            [*command(runner, target), "-p", PLUGIN], folder,
            {**environment(variables), "PYTHONPATH": ":".join(paths), "QR_REPORT": str(report)})
        try:
            data = json.loads(report.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}, [(err or out).strip()[-300:] or "pytest wrote no report"], code, out + err
    found: dict[int, list[dict]] = {}
    for result in data["results"]:
        if result["name"] not in lines:
            continue
        error = {"message": result["message"]} if result["message"] else None
        run = {"status": result["status"], "assertion": result["assertion"],
               "results": [{"error": error, "errorLocation": {"line": result["line"]} if result["line"] else None}]}
        found.setdefault(lines[result["name"]], []).append(run)
    return found, data["errors"], code, out + err


def _configured(project: Path, files: tuple[str, ...], section: str) -> bool:
    if any((project / name).is_file() for name in files):
        return True
    return any((project / name).is_file() and section in (project / name).read_text(encoding="utf-8", errors="replace")
               for name in ("pyproject.toml", "setup.cfg", "tox.ini"))


def _project(worktree: Path, folder: Path, files: tuple[str, ...], section: str) -> Path | None:
    for directory in (folder, *folder.parents):
        if _configured(directory, files, section):
            return directory
        if directory == worktree:
            break
    return None


def _changed_python(worktree: Path, project: Path, changed: list[str]) -> list[str]:
    return [str(worktree / name) for name in changed
            if name.endswith(".py") and (worktree / name).is_file() and (worktree / name).is_relative_to(project)]


def types(cfg, worktree: Path, folder: Path, changed: list[str], variables: dict) -> tuple[list[str], str]:
    project = _project(worktree, folder, ("mypy.ini", ".mypy.ini"), "[tool.mypy") or \
        _project(worktree, folder, (), "[mypy")
    checker = installed(worktree, folder, "mypy")
    files = _changed_python(worktree, project, changed) if project else []
    if not project or not checker or not files:
        return [], "skipped: no mypy configuration, no installed mypy or no file for it"
    code, out, err = _testrun.execute([str(checker), "--no-incremental", "--cache-dir=/dev/null", *files], project,
                                      environment(variables))
    if not code:
        return [], "mypy passed"
    failing = [(project / match.group("file")).resolve() for match in MYPY_ERROR.finditer(out)]
    ours = {(worktree / name).resolve(): name for name in changed}
    problems = sorted({f"types: {ours[path]} does not type-check" for path in failing if path in ours})
    if problems or failing:
        return problems, f"mypy: {len(failing)} error(s), {len([path for path in failing if path not in ours])} in " \
                         "files this branch did not change"
    return ["types: mypy failed: " + " | ".join(_testrun.scrub(cfg, out + err, variables)[-3:])], "mypy failed"


def lint(cfg, worktree: Path, folder: Path, changed: list[str], variables: dict) -> tuple[list[str], str]:
    project = _project(worktree, folder, ("ruff.toml", ".ruff.toml"), "[tool.ruff")
    linter = installed(worktree, folder, "ruff")
    files = _changed_python(worktree, project, changed) if project else []
    if not project or not linter or not files:
        return [], "skipped: no ruff configuration, no installed ruff or no file for it"
    code, out, err = _testrun.execute([str(linter), "check", "--no-cache", "--output-format=concise", *files], project,
                                      environment(variables))
    if not code:
        return [], "ruff passed"
    return ["lint: " + line for line in _testrun.scrub(cfg, out + err, variables)[-15:] if line.strip()], "ruff failed"
