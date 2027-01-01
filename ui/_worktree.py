"""A git worktree of its own for each run started from the web app, when the server runs more than one at a time
(``--parallel``): two sessions in one folder would commit each other's files. The server makes it and never removes or
merges it: what the run committed is on its branch, ``qa-run/<id>``.
"""
from __future__ import annotations

import subprocess

import _config
import _repo
import _runs

TIMEOUT = 120.0    # a large repository takes a while to check out


class Refused(Exception):
    pass


def problem(cfg: _config.Config) -> str:
    """Why this project cannot give each run a worktree, or ''."""
    if not _runs.uses_worktrees(cfg):
        return 'set git.worktree_per_session = "yes" in the project\'s config'
    top = _repo.git(cfg, "rev-parse", "--show-toplevel")
    if not top or cfg.root.resolve() != type(cfg.root)(top).resolve():
        return "the project folder must be the top folder of a git repository"
    if not (cfg.file and _repo.git(cfg, "ls-files", "--", str(cfg.file))):
        return "commit the config file: a new worktree has only committed files"
    return ""


def add(cfg: _config.Config, name: str) -> _config.Config:
    """A new worktree on a new branch from the current commit, and the config that reads it."""
    folder = cfg.root / _runs.WORKTREES / f"qa-run-{name}"
    try:
        done = subprocess.run(["git", "worktree", "add", "-b", f"qa-run/{name}", str(folder), "HEAD"], cwd=cfg.root,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Refused(f"the run's worktree could not be made: {error}") from error
    if done.returncode:
        said = done.stderr.strip().splitlines()
        raise Refused(f"the run's worktree could not be made: {said[-1] if said else 'git failed'}")
    return _runs.checkout(cfg, folder)
