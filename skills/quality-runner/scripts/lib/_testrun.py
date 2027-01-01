"""One run of one planned test file, the count of failed runs, and what passed.

The counts live beside the worktree records in the machine-local state, which the agent's file tools cannot write.
A pass is remembered as a fingerprint of every changed file, so a later edit needs a new run before a commit.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

import _common
import _envs
import _injection
import _testtree

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
TAIL = 60
TIMEOUT = 900


def _file(record: dict, name: str) -> Path:
    key = hashlib.sha256(f"{record['worktree']}\0{name}".encode()).hexdigest()[:16]
    return _testtree.state_dir() / "runs" / f"{key}.json"


def state(record: dict, name: str) -> dict:
    try:
        return json.loads(_file(record, name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"failed": 0, "passed": ""}


def save(record: dict, name: str, value: dict) -> None:
    _file(record, name).parent.mkdir(parents=True, exist_ok=True)
    _file(record, name).write_text(json.dumps(value), encoding="utf-8")


RATE_LIMITED = re.compile(r"\b429\b|too many requests", re.I)
RATE_HINT = ("the output shows a rate limit (429): raise the limit in the test environment, or set "
             "`automation.pause_seconds`")


def fingerprint(record: dict, leave_out: frozenset[str] = frozenset()) -> str:
    """Of every changed file but ``leave_out``: the plan's other test files, which have runs and commits of their own."""
    digest = hashlib.sha256()
    for name in _testtree.changed_files(record):
        if name in leave_out:
            continue
        path = Path(record["worktree"]) / name
        digest.update(f"{name}\0".encode())
        digest.update(path.read_bytes() if path.is_file() else b"\0deleted")
        digest.update(b"\0")
    return digest.hexdigest()


def environment(cfg, name: str) -> dict:
    """The variables a run gets. Only an environment that allows writes is used, and never production."""
    name = name or _envs.default_env(cfg)
    row = _envs.env_row(cfg, name)
    if not row:
        raise _common.InputError(f"no [[envs.list]] row named {name!r}: tests run only on a configured environment")
    if name.lower() in ("prod", "production") or str(row.get("write_allowed")).lower() not in ("yes", "true"):
        raise _common.InputError(f"tests create data: environment {name!r} does not allow writes (write_allowed)")
    out = {"TEST_DATA_PREFIX": str(cfg.get("channels.test_data_prefix") or "")}
    for variable, key in (("BASE_URL", "base_url"), ("API_URL", "api_url")):
        if row.get(key):
            out[variable] = str(row[key])
    secrets = _envs.read_secrets(cfg)
    out.update({variable: secrets[variable] for variable in _envs.all_role_vars(cfg) if variable in secrets})
    return out


def installed(worktree: Path, folder: Path, name: str) -> Path | None:
    """The tool installed for ``folder``, looked for up to the worktree root."""
    for directory in (folder, *folder.parents):
        found = directory / "node_modules" / ".bin" / name
        if found.is_file():
            return found
        if directory == worktree:
            break
    return None


def playwright(worktree: Path, folder: Path) -> Path:
    found = installed(worktree, folder, "playwright")
    if not found:
        raise _common.InputError(f"Playwright is not installed for {folder}: install the folder's dependencies first")
    return found


def scrub(cfg, output: str, variables: dict) -> list[str]:
    """The end of the run's output without secrets and without lines the injection detector flags: page text is in it."""
    text = ANSI.sub("", output)
    secret_names = set(_envs.all_role_vars(cfg))
    for value in sorted((variables[name] for name in secret_names if name in variables), key=len, reverse=True):
        if len(value) >= 3:
            text = text.replace(value, "•••")
    allow = [str(item) for item in (cfg.get("security.injection_allow") or [])]
    return ["[line withheld: the injection detector flags it]" if _injection.find(line, allow) else line[:400]
            for line in text.rstrip().split("\n")[-TAIL:]]


def execute(command: list[str], cwd: Path, variables: dict) -> tuple[int, str, str]:
    """(exit code, stdout, stderr); a command that does not finish in time counts as failed."""
    try:
        done = subprocess.run(command, cwd=cwd, env={**os.environ, **variables}, capture_output=True, text=True,
                              timeout=TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        return 1, "", f"the run did not finish within {TIMEOUT} seconds"
    return done.returncode, done.stdout, done.stderr


def _check_file(record: dict) -> Path:
    key = hashlib.sha256(record["worktree"].encode()).hexdigest()[:16]
    return _testtree.state_dir() / "checks" / f"{key}.json"


def load_check(record: dict) -> dict:
    """The last result of check-tests.py in this worktree, or an empty one."""
    try:
        return json.loads(_check_file(record).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_check(record: dict, value: dict) -> None:
    """The result of check-tests.py for one commit, kept where the agent's file tools cannot write."""
    path = _check_file(record)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def _pull_file(record: dict) -> Path:
    return _check_file(record).parent.with_name("pulls") / _check_file(record).name


def load_pull_request(record: dict) -> dict:
    """``{commit, address}`` of the draft open-pr.py opened from this worktree, or an empty one."""
    try:
        return json.loads(_pull_file(record).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_pull_request(record: dict, commit: str, address: str) -> None:
    _pull_file(record).parent.mkdir(parents=True, exist_ok=True)
    _pull_file(record).write_text(json.dumps({"commit": commit, "address": address}), encoding="utf-8")
