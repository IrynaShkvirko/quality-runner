"""The plan and case-to-test map of one feature (``automation.map``) against the cases' live verdicts.

The form is in ``skills/automate/references/plan.md``. Every case of the feature has exactly one row; a row's status
follows the selection (``_selection``): a case that was not chosen is never planned.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import _automation
import _common
import _md
import _selection
import _testtree

COLUMNS = ["Case", "Test file", "Status", "Data created", "Reason", "Level", "Why this level"]
LEVELS = ("api", "ui", "e2e")    # what each means: skills/automate/references/test-rules.md
HEADER = re.compile(r"^- (Repository|Folder|Language|Base|Branch|Approval):\s*(.*?)\s*$", re.M)
APPROVED = re.compile(r"approved \d{4}-\d{2}-\d{2}")
ALLOWED = {"chosen": ("automate", "left-out"), "expected_failure": ("expected-failure", "left-out"),
           "left_out": ("left-out",)}
SECTIONS = ("Cases", "Screens", "Differences from the profile", "New packages")
SCREEN_COLUMNS = ["Screen", "Address", "Elements", "Cases"]
SCREEN_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
NO_FILE = ("", "—", "-")


def _rows(body: str) -> list[dict]:
    return [dict(zip(COLUMNS, (cell.strip("`") for cell in row), strict=False)) | {"cells": len(row)}
            for row in _md.table_rows(body)]


def case_rows(path: Path) -> list[dict]:
    """The rows of `## Cases`."""
    return _rows(_md.section(path.read_text(encoding="utf-8"), "Cases"))


def _screens(body: str) -> list[dict]:
    """The rows of `## Screens`; a row with the wrong number of cells keeps only its name."""
    out = []
    for row in _md.table_rows(body):
        cells = [cell.strip("`") for cell in row]
        if len(cells) != len(SCREEN_COLUMNS):
            out.append({"screen": cells[0], "broken": True, "address": "", "elements": [], "cases": []})
            continue
        screen, address, elements, listed = cells
        out.append({"screen": screen, "broken": False, "address": "" if address in NO_FILE else address,
                    "elements": [item.strip() for item in elements.split(";") if item.strip() not in NO_FILE],
                    "cases": [item.strip() for item in listed.split(",") if item.strip()]})
    return out


def _screen_problems(screens: list[dict], planned: list[str]) -> list[str]:
    """Every planned case is on a screen (or `api`), and only planned cases are."""
    problems = []
    names = [screen["screen"] for screen in screens]
    problems += [f"screen {name}: listed twice" for name in sorted(set(names)) if names.count(name) > 1]
    for screen in screens:
        name = screen["screen"]
        if screen["broken"]:
            problems.append(f"screen {name}: a row needs {len(SCREEN_COLUMNS)} cells ({' | '.join(SCREEN_COLUMNS)})")
            continue
        if not SCREEN_NAME.fullmatch(name):
            problems.append(f"screen {name}: the name is lowercase letters, digits and hyphens")
        elif name != "api" and not (screen["address"] and screen["elements"]):
            problems.append(f"screen {name}: needs an address and the elements its tests use")
        problems += [f"screen {name}: {case} is not a planned case" for case in screen["cases"] if case not in planned]
    covered = {case for screen in screens for case in screen["cases"]}
    problems += [f"{case}: on no screen (an API case goes in the `api` row)" for case in planned if case not in covered]
    return problems


def _level_problems(rows: list[dict], screens: list[dict]) -> list[str]:
    """An `api` case opens no screen, so it is in the `api` row only; a `ui` or `e2e` case is on a screen."""
    on_api = {case for screen in screens if screen["screen"] == "api" for case in screen["cases"]}
    on_screen = {case for screen in screens if screen["screen"] != "api" for case in screen["cases"]}
    problems = []
    for row in rows:
        case, level = row.get("Case", ""), row.get("Level", "")
        if level == "api" and case in on_screen:
            problems.append(f"{case}: level `api`, so it belongs in the `api` screen row only")
        elif level in ("ui", "e2e") and case in on_api - on_screen:
            problems.append(f"{case}: level `{level}`, but it is only in the `api` screen row")
    return problems


def _test_file(row: dict, folder: str) -> str | None:
    """A problem with the row's test file path, or None. The path is relative to the repository, inside ``folder``."""
    path = PurePosixPath(row["Test file"])
    if row["Test file"] in NO_FILE:
        return "names no test file"
    if path.is_absolute() or ".." in path.parts or not path.is_relative_to(PurePosixPath(folder)):
        return f"test file `{path}` is not inside the test folder `{folder}`"
    return None


@dataclass
class Plan:
    """The map of one feature, read for the scripts that act on it."""
    path: Path
    files: list[Path]
    header: dict
    test_files: list[str]
    new_packages: bool
    screens: list[dict]
    file_cases: dict
    repository: Path
    base_refs: tuple[str, ...]


def load(cfg, feature: str, files: list[str] | None = None) -> Plan:
    """The plan of ``feature`` and its test-case files; a missing map or file is an input error."""
    path = cfg.path("automation.map", feature=feature)
    if not path.is_file():
        raise _common.InputError(f"no automation map at {cfg.rel(path)}")
    found = [Path(name) for name in files or []] or _selection.case_files(cfg, feature)
    if not found or not all(file.is_file() for file in found):
        raise _common.InputError(f"no test-case file for {feature!r}; pass existing files")
    text = path.read_text(encoding="utf-8")
    header = dict(HEADER.findall(text))
    file_cases: dict[str, list[str]] = {}
    for row in _rows(_md.section(text, "Cases")):
        if row.get("Status") != "left-out" and row.get("Test file", "") not in NO_FILE:
            file_cases.setdefault(row["Test file"], []).append(row["Case"])
    packages = [line.strip("-* ").strip().lower() for line in _md.section(text, "New packages").splitlines()]
    repository = _automation.named_repository(cfg, header.get("Repository", ""))[1]
    row = next((row for row in cfg.get("repos.list") or [] if row.get("name") == header.get("Repository")), {})
    main_branch = str(row.get("main_branch") or cfg.get("git.main_branch"))
    named = header.get("Base", "")
    # a named base is where the cases were run, so the local branch comes first; the main branch is taken fresh
    refs = (named, f"origin/{named}") if named else (f"origin/{main_branch}", main_branch)
    return Plan(path, found, header, sorted(file_cases), any(line not in ("", "none") for line in packages),
                _screens(_md.section(text, "Screens")), file_cases, repository, refs)


def check(cfg, feature: str, files: list[Path], path: Path, approved: bool = False, written: bool = False) -> list[str]:
    """Violations of the map at ``path``; an empty list means it matches the cases."""
    text = path.read_text(encoding="utf-8")
    header = dict(HEADER.findall(text))
    problems = [f"the header has no `- {name}: …` line"
                for name in ("Repository", "Folder", "Language", "Branch", "Approval") if not header.get(name)]
    problems += [f"section `## {name}` is missing" for name in SECTIONS if not _md.section(text, name).strip()]
    if problems:
        return problems
    if approved and not APPROVED.fullmatch(header["Approval"]):
        problems.append(f"not approved: `- Approval: {header['Approval']}`")

    selection = _selection.select(cfg, feature, files)
    groups = {row["case"]: (group, row) for group, rows in selection.items() for row in rows}
    if len(groups) != sum(len(rows) for rows in selection.values()):
        problems.append("two test cases have the same id: the map cannot tell them apart")
    rows = _rows(_md.section(text, "Cases"))
    listed = [row.get("Case", "") for row in rows]
    problems += [f"{case}: missing from the map" for case in groups if case not in listed]
    problems += [f"{case}: listed twice" for case in sorted(set(listed)) if listed.count(case) > 1]

    for row in rows:
        case = row.get("Case", "")
        # a plan approved before plans had levels keeps its five cells
        old = row["cells"] == len(COLUMNS) - 2 and APPROVED.fullmatch(header["Approval"])
        if row["cells"] != len(COLUMNS) and not old:
            problems.append(f"{case}: a row needs {len(COLUMNS)} cells ({' | '.join(COLUMNS)})")
            continue
        if case not in groups:
            problems.append(f"{case}: not a case of {feature}")
            continue
        group, selected = groups[case]
        status = row["Status"]
        if status not in ALLOWED[group]:
            why = selected.get("reason", group.replace("_", " "))
            problems.append(f"{case}: status `{status}`, but this case allows {' or '.join(ALLOWED[group])} ({why})")
        elif status == "left-out":
            if not row["Reason"]:
                problems.append(f"{case}: left out without a reason")
        else:
            if not old and row["Level"] not in LEVELS:
                problems.append(f"{case}: level `{row['Level']}`, but a planned case is {' or '.join(LEVELS)}")
            elif not old and not row["Why this level"]:
                problems.append(f"{case}: say why it is `{row['Level']}`")
            problem = _test_file(row, header["Folder"])
            if problem:
                problems.append(f"{case}: {problem}")
            elif status == "expected-failure" and not any(key in row["Reason"] for key in selected["tickets"]):
                problems.append(f"{case}: the reason must name the ticket ({', '.join(selected['tickets'])})")

    planned = [row["Case"] for row in rows if row.get("Case") in groups and row.get("Status") != "left-out"]
    screens = _screens(_md.section(text, "Screens"))
    problems += _screen_problems(screens, planned)
    problems += _level_problems([row for row in rows if row.get("Case") in planned], screens)

    if written and not problems:
        problems += missing_tests(cfg, feature, path)
    return problems


def missing_tests(cfg, feature: str, path: Path) -> list[str]:
    """The planned cases of the map at ``path`` that no test carries. The tests are looked for in the feature's test
    worktree, and in the repository when there is none."""
    text = path.read_text(encoding="utf-8")
    repository, rows = dict(HEADER.findall(text))["Repository"], _rows(_md.section(text, "Cases"))
    record = _testtree.find(cfg.root, feature)
    root = Path(record["worktree"]) if record else _automation.named_repository(cfg, repository)[1]
    problems = []
    for row in rows:
        if row["Status"] == "left-out":
            continue
        test = root / row["Test file"]
        if not test.is_file():
            problems.append(f"{row['Case']}: {row['Test file']} does not exist in {cfg.rel(root)}")
        elif not re.search(re.escape(row["Case"]) + r"(?![0-9a-z])", test.read_text(encoding="utf-8")):
            problems.append(f"{row['Case']}: no test in {row['Test file']} carries this id")
    return problems
