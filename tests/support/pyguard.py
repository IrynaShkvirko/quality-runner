"""Running entry points under a Python the version guard must refuse: simulated (the required version raised to 99.0
inside this interpreter) or real (an interpreter older than 3.12 found on the machine)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

from helpers import ADAPTER, LIB, commands

NORMALIZE = ADAPTER / "normalize.py"

# Hook entry points as hooks/hooks.json calls them (script path, args), plus the gates `normalize.py pre` runs, which
# also stay valid entry points of their own.
HOOKS = [
    (NORMALIZE, ["session-id"]),
    (NORMALIZE, ["pre"]),
    (NORMALIZE, ["run", "run-events.py", "hook"]),
    (NORMALIZE, ["run", "--scan", "run-events.py", "hook"]),
    (NORMALIZE, ["run", "gate-wait-hook.py", "hook"]),
    (NORMALIZE, ["run", "live-executor-guard.py", "hook"]),
    (NORMALIZE, ["run", "live-stop-gate.py"]),
    (NORMALIZE, ["run", "blocked-claim-gate.py"]),
    (ADAPTER / "agent-model-guard.py", ["hook"]),
    (ADAPTER / "output-hygiene.py", ["pre"]),
    (ADAPTER / "output-hygiene.py", ["post"]),
]

# Hooks that put text into the model's context: (script, args, event, how the text is wrapped).
CONTEXT_HOOKS = [(NORMALIZE, ["session-id"], "SessionStart", None)]

DIRECT = commands() + [ADAPTER / "transcript.py"]

# Run a script with the required version raised out of reach: the guard sees "too old" on any interpreter.
SIMULATE = r"""
import runpy, sys
sys.path[:0] = [sys.argv[1], sys.argv[2]]
import _pyguard
_pyguard.MIN_VERSION = (99, 0)
target = sys.argv[3]
sys.argv = sys.argv[3:]
sys.path.insert(0, target.rsplit("/", 1)[0])
runpy.run_path(target, run_name="__main__")
"""


def hook_payload(cwd, session_id: str = "sess-pyguard", event: str = "PreToolUse", **extra) -> dict:
    return {"hook_event_name": event, "session_id": session_id, "cwd": str(cwd), "tool_name": "Read",
            "tool_input": {"file_path": "x"}, **extra}


def clean_env(home) -> dict:
    env = dict(os.environ)
    for key in ("QUALITY_RUNNER_CONFIG", "CLAUDE_PLUGIN_ROOT", "PLUGIN_ROOT", "QUALITY_RUNNER_ROOT", "PYTHONPATH", "PYTHONHOME"):
        env.pop(key, None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["QUALITY_RUNNER_HOME"] = str(home)
    return env


def find_old_python() -> tuple[str | None, str | None]:
    """($QA_OLD_PYTHON | /usr/bin/python3 | python3.8-3.11 on PATH, its "X.Y") for the first one older than 3.12."""
    candidates = [os.environ.get("QA_OLD_PYTHON"), "/usr/bin/python3"]
    candidates += [shutil.which(f"python3.{minor}") for minor in (8, 9, 10, 11)]
    for candidate in candidates:
        if not candidate or not os.path.isfile(candidate):
            continue
        try:
            version = subprocess.run([candidate, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"],
                                     capture_output=True, text=True, timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            continue
        if version and tuple(int(part) for part in version.split(".")) < (3, 12):
            return candidate, version
    return None, None


class OldPython:
    """`run(script, args, stdin, cwd)` -> (code, out, err) under the old Python; `version` is the "X.Y" the guard's
    message must name."""

    def __init__(self, kind: str, home, interpreter: str | None = None, version: str | None = None):
        self.kind, self.home, self.interpreter = kind, home, interpreter
        self.version = version or f"{sys.version_info[0]}.{sys.version_info[1]}"

    def run(self, script, args, stdin, cwd, extra_env: dict | None = None) -> tuple[int, str, str]:
        env = clean_env(self.home)
        env.update(extra_env or {})
        command = ([sys.executable, "-c", SIMULATE, str(LIB), str(ADAPTER), str(script), *args] if self.kind == "simulated"
                   else [self.interpreter, str(script), *args])
        completed = subprocess.run(command, input=stdin if isinstance(stdin, str) else json.dumps(stdin),
                                   capture_output=True, text=True, cwd=str(cwd), env=env, timeout=60)
        return completed.returncode, completed.stdout, completed.stderr


def guard_message_problems(text: str, version: str) -> list[str]:
    """What the guard's message lacks (empty when it is right)."""
    wanted = ["quality-runner needs Python", f"found {version} at ", "brew install python@3.12"]
    return [f"missing {item!r}" for item in wanted if item not in text] + (["has a Traceback"] if "Traceback" in text else [])
