"""Shared helpers for the script tests (stdlib unittest only)."""
from __future__ import annotations

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# --- Test isolation ------------------------------------------------------------------------------------------
# The scripts keep machine-local state under $HOME (~/.quality-runner: stop-gate counters, skeptic packets, run-event
# buffers, adapter offsets) and read user-level Claude config (~/.claude/agents). A test run must neither write to nor
# depend on the real home directory: parallel or repeated runs would share counters, and a user's own agent
# definitions would change the results. Every test module imports this file first, so the whole process (and every
# subprocess it starts) gets a throwaway HOME and none of the override variables a developer may have exported.
REAL_HOME = os.path.expanduser("~")
FAKE_HOME = tempfile.mkdtemp(prefix="qaff-test-home-")
atexit.register(shutil.rmtree, FAKE_HOME, ignore_errors=True)
for _var in ("QUALITY_RUNNER_CONFIG", "QA_RUN_EVENTS_DIR", "QA_STOP_GATE_STATE", "QA_SKEPTIC_DIR", "QA_HYGIENE_STATE",
           "QA_CLAUDE_PROJECTS", "QUALITY_RUNNER_SKILL_MD", "CLAUDE_PLUGIN_ROOT", "CLAUDE_PROJECT_DIR"):
    os.environ.pop(_var, None)
os.environ["HOME"] = FAKE_HOME
os.environ["QUALITY_RUNNER_HOME"] = str(Path(FAKE_HOME) / ".quality-runner")
os.environ["GIT_CONFIG_GLOBAL"] = os.devnull     # no user gitconfig either (tests pass -c user.* where they commit)



def real_state_files() -> dict:
    """Files under the REAL ~/.quality-runner whose names are test-style session ids (sess-*): path -> (mtime, size)."""
    out = {}
    root = Path(REAL_HOME) / ".quality-runner"
    if root.is_dir():
        for path in root.rglob("sess-*"):
            try:
                stat = path.stat()
                out[str(path)] = (stat.st_mtime_ns, stat.st_size)
            except OSError:
                pass
    return out


REAL_STATE_AT_START = real_state_files()

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "skills" / "quality-runner" / "scripts"
LIB = SCRIPTS / "lib"                                   # shared modules (import path)
COMMAND_DIRS = ("run", "guards", "checks", "cases")


def script(name: str) -> Path:
    """A command by file name, wherever its group folder is (`run-events.py` -> scripts/run/run-events.py); a shared
    module (`_config.py`) is in scripts/lib."""
    if name.startswith("_"):
        return LIB / name
    for group in COMMAND_DIRS:
        if (SCRIPTS / group / name).is_file():
            return SCRIPTS / group / name
    raise FileNotFoundError(f"no command {name} in scripts/{{{','.join(COMMAND_DIRS)}}}")


def commands() -> list[Path]:
    return sorted(path for group in COMMAND_DIRS for path in (SCRIPTS / group).glob("*.py"))
FIXTURES = Path(__file__).resolve().parent / "fixtures"

BASE_TOML = """\
[project]
name = "demo"
language = "en"

[qa]
root = "qa-work"
"""


def make_project(tmpdir: str | os.PathLike, toml_extra: str = "", toml_base: str = BASE_TOML) -> Path:
    """Create a minimal project with quality-runner.toml in ``tmpdir`` and return its path."""
    root = Path(tmpdir)
    (root / "quality-runner.toml").write_text(toml_base + toml_extra, encoding="utf-8")
    return root


def run_script(name: str, args: list[str] | None = None, stdin: str | dict | None = None,
               cwd: str | os.PathLike | None = None, env: dict | None = None) -> tuple[int, str, str]:
    """Run ``scripts/<name>`` and return (exit code, stdout, stderr). ``stdin`` dicts are JSON-encoded."""
    proc_env = dict(os.environ)
    proc_env.pop("QUALITY_RUNNER_CONFIG", None)
    proc_env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc_env.update(env or {})
    if isinstance(stdin, (dict, list)):
        stdin = json.dumps(stdin)
    completed = subprocess.run([sys.executable, str(script(name)), *(args or [])], input=stdin or "", capture_output=True,
                       text=True, cwd=str(cwd) if cwd else None, env=proc_env, timeout=120)
    return completed.returncode, completed.stdout, completed.stderr


def write(path: str | os.PathLike, text: str) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


class TempProject:
    """Context manager: temp dir with quality-runner.toml; ``.root`` is the project path."""

    def __init__(self, toml_extra: str = ""):
        self.toml_extra = toml_extra

    def __enter__(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = make_project(os.path.realpath(self._td.name), self.toml_extra)
        return self

    def __exit__(self, *args):
        self._td.cleanup()
