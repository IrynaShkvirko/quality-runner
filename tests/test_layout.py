"""Script layout: commands in scripts/{run,guards,checks,cases,automation}, shared modules in scripts/lib, nothing at the top of
scripts/, every import resolvable, every documented script path real."""
import re
import subprocess
import sys

import _claude
import pytest
from helpers import ADAPTER, COMMAND_DIRS, LIB, REPO, SCRIPTS, commands, load_module, script
from support.layout import documented_script_paths, imports

STDLIB = set(sys.stdlib_module_names)
OPTIONAL = {"yaml"}             # agent-model-guard reads agent front matter with PyYAML when present, else by hand
LOCAL = {path.stem for path in LIB.glob("*.py")} | {path.stem for path in ADAPTER.glob("_*.py")} | {"normalize"}
PYTHON_FILES = commands() + sorted(LIB.glob("*.py")) + sorted(ADAPTER.glob("*.py"))


def file_id(path):
    return str(path.relative_to(REPO))


def test_command_names_are_unique():
    names = [path.name for path in commands()]

    assert len(names) == len(set(names)), "a command name exists in two groups"


def test_lib_is_modules_only_and_commands_are_not_modules():
    assert all(path.name.startswith("_") for path in LIB.glob("*.py"))
    assert [path.name for path in commands() if path.name.startswith("_")] == []


@pytest.mark.parametrize("path", PYTHON_FILES, ids=file_id)
def test_every_import_resolves(path):
    assert imports(path) - STDLIB - LOCAL - OPTIONAL == set()


@pytest.mark.parametrize("module", sorted(LIB.glob("_*.py")), ids=lambda path: path.name)
def test_every_module_loads(module):
    completed = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(LIB)!r}); import {module.stem}"],
                               capture_output=True, text=True, timeout=60)

    assert completed.returncode == 0, completed.stderr


@pytest.mark.parametrize("command", commands(), ids=lambda path: path.name)
def test_every_command_runs_its_help(command):
    """A fresh interpreter, outside the repository: a missing import path breaks here."""
    completed = subprocess.run([sys.executable, str(command), "--help"], capture_output=True, text=True, timeout=60,
                               cwd=str(REPO.parent))

    assert completed.returncode == 0, completed.stderr[-400:]


def test_nothing_at_the_top_of_scripts():
    """Every script lives in a group folder or lib/; a file directly in scripts/ is a leftover (the old paths)."""
    assert sorted(path.name for path in SCRIPTS.glob("*.py")) == []


def test_security_guard_refuses_the_old_top_level_path():
    guard_module = load_module(script("security-guard.py"), "security_guard_layout")

    assert SCRIPTS.resolve() not in guard_module.COMMAND_DIRS
    assert (SCRIPTS / "run").resolve() in guard_module.COMMAND_DIRS


def test_documented_script_paths_exist():
    pattern = re.compile(r"scripts/((?:" + "|".join(COMMAND_DIRS) + r"|lib)/[\w-]+\.py)")

    assert [f"{where}: scripts/{path}" for where, path in documented_script_paths(pattern)
            if not (SCRIPTS / path).is_file()] == []


@pytest.mark.parametrize("name", ["run-events.py", "security-guard.py", "gate-wait-hook.py", "live-stop-gate.py"])
def test_adapter_finds_hook_scripts_by_name(name):
    assert _claude.script_path(name) == script(name)
