"""Python version guard (scripts/lib/_pyguard.py): an interpreter older than 3.12 never ends in a traceback.

Covers the Claude Code adapter. Outside a quality-runner project every hook entry point stays silent (exit 0) on any
Python; inside one a hook says once per session that Python is too old (stderr, exit 1), SessionStart puts the same text
into the model's context, and a direct script run prints one line and exits 3.

Each guard test runs twice (the `old_python` fixture): `simulated` raises the required version to 99.0 inside the
current interpreter, so the guard paths run on any machine; `real` runs under a real old interpreter ($QA_OLD_PYTHON,
/usr/bin/python3 - 3.9 on stock macOS - or python3.8-3.11 on PATH), skipped when none is found.
"""
import ast
import json

import _pyguard
import pytest
from helpers import ADAPTER, LIB
from support.pyguard import CONTEXT_HOOKS, DIRECT, HOOKS, NORMALIZE, guard_message_problems, hook_payload


def hook_id(hook):
    return f"{hook[0].name}:{' '.join(hook[1])}"


@pytest.mark.parametrize("hook", HOOKS, ids=hook_id)
def test_outside_project_every_hook_is_silent(old_python, plain_folder, hook):
    script, args = hook

    assert old_python.run(script, args, hook_payload(plain_folder), plain_folder) == (0, "", "")


@pytest.mark.parametrize("hook", CONTEXT_HOOKS, ids=lambda hook: f"{hook[0].parent.name}:{' '.join(hook[1])}")
def test_context_hooks_of_every_agent_carry_the_message(old_python, root, hook):
    script, args, event, key = hook
    code, out, err = old_python.run(script, args, hook_payload(root, session_id="sess-pyguard-c0", event=event), root)
    text = json.loads(out)[key] if key else out

    assert (code, err) == (0, "")
    assert guard_message_problems(text, old_python.version) == []
    assert "Tell the human" in text
    assert "session id:" not in text


@pytest.mark.parametrize("hook", [hook for hook in HOOKS if hook[1] != ["session-id"]], ids=hook_id)
def test_inside_project_hook_says_once_per_session(old_python, root, hook):
    script, args = hook
    payload = hook_payload(root, session_id="sess-pyguard-once")
    code, out, err = old_python.run(script, args, payload, root)
    again = old_python.run(script, args, payload, root)

    assert (code, out) == (1, "")
    assert guard_message_problems(err, old_python.version) == []
    assert again == (0, "", ""), "a second hook call in the same session must stay quiet"


def test_explicit_config_env_counts_as_project(old_python, root, plain_folder):
    code, _, err = old_python.run(NORMALIZE, ["run", "gate-wait-hook.py", "hook"], hook_payload(plain_folder, session_id="sess-pyguard-env"),
                                  plain_folder, {"QUALITY_RUNNER_CONFIG": str(root / "quality-runner.toml")})

    assert code == 1
    assert guard_message_problems(err, old_python.version) == []


@pytest.mark.parametrize("source", ["startup", "compact"])
def test_session_start_puts_message_into_context(old_python, root, source):
    code, out, err = old_python.run(NORMALIZE, ["session-id"], hook_payload(root, event="SessionStart", source=source), root)

    assert (code, err) == (0, "")
    assert guard_message_problems(out, old_python.version) == []
    assert "Tell the human" in out


def test_a_sub_agent_session_start_stays_silent(old_python, root):
    payload = hook_payload(root, event="SessionStart", agent_id="a1")

    assert old_python.run(NORMALIZE, ["session-id"], payload, root) == (0, "", "")


@pytest.mark.parametrize("script", DIRECT, ids=lambda path: path.name)
def test_direct_script_run_exits_3_with_one_line(old_python, root, script):
    code, out, err = old_python.run(script, ["--help"], "", root)

    assert (code, out) == (3, "")
    assert guard_message_problems(err, old_python.version) == []
    assert len(err.strip().splitlines()) == 1, err


# --- the guard is only as good as what runs before it ---------------------------------------------------------

BEFORE_GUARD = [LIB / "_pyguard.py", LIB / "_config.py", LIB / "_common.py", ADAPTER / "_claude.py", NORMALIZE,
                ADAPTER / "agent-model-guard.py", ADAPTER / "output-hygiene.py"]


@pytest.mark.parametrize("path", BEFORE_GUARD, ids=lambda path: path.name)
def test_modules_before_the_guard_parse_as_python_3_8(path):
    ast.parse(path.read_text(encoding="utf-8"), str(path), feature_version=(3, 8))


def test_config_search_does_not_need_tomllib():
    tree = ast.parse((LIB / "_config.py").read_text(encoding="utf-8"))
    top = [alias.name for node in tree.body if isinstance(node, ast.Import) for alias in node.names]
    top += [node.module for node in tree.body if isinstance(node, ast.ImportFrom)]

    assert "tomllib" not in top, "_config.py must import tomllib inside load() only"


def top_level_imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules = [alias.name for node in tree.body if isinstance(node, ast.Import) for alias in node.names]
    return modules + [node.module for node in tree.body if isinstance(node, ast.ImportFrom) and node.module != "__future__"]


@pytest.mark.parametrize("path", [path for path in DIRECT if path.parent != ADAPTER], ids=lambda path: path.name)
def test_every_script_imports_common_first(path):
    local = {module.stem for module in LIB.glob("*.py")}

    assert next(module for module in top_level_imports(path) if module in local or module in ("normalize", "_claude")) == "_common"


@pytest.mark.parametrize("path", [path for path in DIRECT if path.parent == ADAPTER], ids=lambda path: path.name)
def test_every_adapter_command_imports_common(path):
    assert "_common" in top_level_imports(path)


def test_current_python_passes():
    assert _pyguard.ok()
