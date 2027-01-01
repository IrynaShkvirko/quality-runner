"""Where generated tests go (``[automation]``): the repository, the folder in it and the language.

``repo = "product"`` picks the product repository that already has Playwright tests; if none has, the ``frontend`` or
``monorepo`` row of ``repos.list``; with no such row, the ``backend`` row. Several matches are returned as candidates
for the human to choose from, never picked silently. Settings and defaults: references/config.md.
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

import _config

LANGUAGES = ("typescript", "python")
NEW_FOLDER = "e2e"
SEARCH_DEPTH = 3
TYPESCRIPT_MARKERS = tuple(f"playwright.config.{suffix}" for suffix in ("ts", "js", "mts", "mjs", "cts", "cjs"))
PYTHON_MARKERS = ("pyproject.toml", "Pipfile", "setup.py", "setup.cfg")


@dataclass(frozen=True)
class Suite:
    """One existing Playwright setup: its folder (relative to the repository) and language."""
    folder: str
    language: str


def _declares_pytest_playwright(path: Path) -> bool:
    name = path.name
    if not (name in PYTHON_MARKERS or (name.startswith("requirements") and name.endswith(".txt"))):
        return False
    try:
        return "pytest-playwright" in path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def suites(repository: Path) -> list[Suite]:
    """Playwright setups found in ``repository``, down to SEARCH_DEPTH folders; hidden and vendored folders skipped."""
    found = set()
    for folder, subfolders, files in os.walk(repository):
        relative = Path(folder).relative_to(repository)
        subfolders[:] = sorted(name for name in subfolders
                               if len(relative.parts) < SEARCH_DEPTH
                               and not name.startswith(".") and name not in _config.SKIP_DIRS)
        if any(name in TYPESCRIPT_MARKERS for name in files):
            found.add(Suite(relative.as_posix(), "typescript"))
        if any(_declares_pytest_playwright(Path(folder) / name) for name in files):
            found.add(Suite(relative.as_posix(), "python"))
    return sorted(found, key=lambda suite: (suite.folder, suite.language))


def _rows(cfg: _config.Config) -> list[dict]:
    return [row for row in (cfg.get("repos.list") or []) if row.get("name") and row.get("path")]


def named_repository(cfg: _config.Config, setting: str) -> tuple[str, Path]:
    """A repository given as a name from repos.list or as a path."""
    for row in _rows(cfg):
        if row["name"] == setting:
            return row["name"], cfg.abs(row["path"])
    path = cfg.abs(setting)
    return path.name, path


def _product(cfg: _config.Config, language: str | None) -> list[tuple[str, Path]]:
    """Candidate product repositories: those with tests (in ``language``, if given), else by role."""
    rows = [row for row in _rows(cfg) if row.get("role") != "docs"]
    tested = [row for row in rows
              if any(language in (None, suite.language) for suite in suites(cfg.abs(row["path"])))]
    chosen = (tested
              or [row for row in rows if row.get("role") in ("frontend", "monorepo")]
              or [row for row in rows if row.get("role") == "backend"])
    if not chosen:
        raise _config.ConfigError('automation.repo = "product" needs a [[repos.list]] row with a frontend, monorepo '
                                  "or backend role; or set automation.repo to a name or a path")
    return [(row["name"], cfg.abs(row["path"])) for row in chosen]


def _count(cfg: _config.Config, key: str) -> int:
    value = cfg.get(key)
    if type(value) is not int or value < 1:
        raise _config.ConfigError(f"{key} = {value!r}: expected a whole number of 1 or more")
    return value


def _inside(repository: Path, folder: str) -> str:
    target = (repository / folder).resolve()
    if not target.is_relative_to(repository.resolve()):
        raise _config.ConfigError(f"automation.folder = {folder!r}: outside the repository {repository}")
    return target.relative_to(repository.resolve()).as_posix()


def _git(repository: Path, *arguments: str) -> str:
    """The output of a git command in ``repository``; empty when it is no git repository or the command fails."""
    done = subprocess.run(["git", "-C", str(repository), *arguments], capture_output=True, text=True, check=False)
    return "" if done.returncode else done.stdout.strip()


def resolve(cfg: _config.Config, repo: str | None = None, language: str | None = None) -> dict:
    """The target of one run. ``repo`` and ``language`` override the settings.

    Returns ``{"status": "pass", ...}``, or ``{"status": "ask", "question": …, "candidates": [...]}`` when there is
    more than one answer.
    """
    repo = repo or str(cfg.get("automation.repo"))
    language = language or str(cfg.get("automation.language"))
    if language not in ("auto", *LANGUAGES):
        raise _config.ConfigError(f"automation.language = {language!r}: expected auto, {' or '.join(LANGUAGES)}")
    wanted = None if language == "auto" else language
    branch = str(cfg.get("automation.branch_pattern"))
    if "{feature}" not in branch:
        raise _config.ConfigError(f"automation.branch_pattern = {branch!r}: expected {{feature}} in it")
    limits = {"repeat": _count(cfg, "automation.repeat"), "max_attempts": _count(cfg, "automation.max_attempts"),
              "branch_pattern": branch}

    matches = _product(cfg, wanted) if repo == "product" else [named_repository(cfg, repo)]
    if len(matches) > 1:
        return {"status": "ask", "question": "which repository gets the tests? (--repo NAME)",
                "candidates": [{"repo": name, "path": cfg.rel(path)} for name, path in matches]}
    name, repository = matches[0]
    if not repository.is_dir():
        raise _config.ConfigError(f"automation target {repo!r}: {repository} is not a folder")

    found = [suite for suite in suites(repository) if wanted in (None, suite.language)]
    folder = str(cfg.get("automation.folder"))
    if folder != "auto":
        folder = _inside(repository, folder)
        found = [suite for suite in found if suite.folder == folder]
    if len(found) > 1:
        return {"status": "ask", "question": "which test folder gets the tests? (automation.folder, --lang)",
                "candidates": [{"repo": name, "folder": suite.folder, "language": suite.language} for suite in found]}
    existing = found[0] if found else None
    if folder == "auto":
        folder = existing.folder if existing else NEW_FOLDER
    # the test worktree is a checkout of the whole git repository, so a product in a subfolder of it keeps that path
    prefix = _git(repository, "rev-parse", "--show-prefix")
    if prefix:
        folder = (Path(prefix) / folder).as_posix()
    return {"status": "pass", "repo": name, "path": cfg.rel(repository), "folder": folder,
            "base": _git(repository, "branch", "--show-current"),
            "language": existing.language if existing else wanted or LANGUAGES[0],
            "existing_tests": existing is not None, **limits}
