"""agent-model-guard.py (Claude Code adapter): a sub-agent call names its model - in the call or in the agent's
definition - and the model matches the role's configured one."""
import json
import os

import pytest
from helpers import write


def agent_call(**tool_input):
    return {"tool_name": "Agent", "tool_input": tool_input}


def call(agent_type=None, **tool_input):
    return agent_call(**({"subagent_type": agent_type} if agent_type else {}), prompt="y", **tool_input)


CASES = [
    ("general-purpose without a model", lambda guard: agent_call(description="x", prompt="y"), True),
    ("explicit general-purpose without a model", lambda guard: call("general-purpose"), True),
    ("Plan without a model", lambda guard: call("Plan"), True),
    ("empty model", lambda guard: call("general-purpose", model=" "), True),
    ("definition without model: (model: in the body)", lambda guard: call("nomodel"), True),
    ("project definition without model: shadows the user one", lambda guard: call("shadow"), True),
    ("plugin agent, call without a model, definition without one", lambda guard: call("plug:nomodel"), True),
    ("plugin agent not found", lambda guard: call("plug:ghost"), True),
    ("Task (old name) without a model", lambda guard: {"tool_name": "Task", "tool_input": {"prompt": "y"}}, True),
    ("broken YAML with model:", lambda guard: call("broken"), True),
    ("nested lists and file:line in a description", lambda guard: call("nested"), False),
    ("general-purpose with a model", lambda guard: call("general-purpose", model="sonnet"), False),
    ("plugin agent with a model in the call", lambda guard: call("plug:helper", model="opus"), False),
    ("plugin agent whose definition has a model", lambda guard: call("plug:withmodel"), False),
    ("Explore with the project definition", lambda guard: call("Explore"), False),
    ("user definition with model:", lambda guard: call("useronly"), False),
    ("fork", lambda guard: call("fork"), False),
    ("definition by name:, file named otherwise", lambda guard: call("byname"), False),
    ("CRLF and ' #' in a description", lambda guard: call("crlf"), False),
    ("definition older than the session", lambda guard: {**call("Explore"), "transcript_path": str(guard.old)}, False),
    ("no transcript - start time unknown",
     lambda guard: {**call("Explore"), "transcript_path": str(guard.tmp_root / "none.jsonl")}, False),
    ("another tool", lambda guard: {"tool_name": "Bash", "tool_input": {"command": "ls"}}, False),
]


@pytest.mark.parametrize(("payload", "deny"), [(payload, deny) for _, payload, deny in CASES], ids=[name for name, _, _ in CASES])
def test_fixture_cases(model_guard, payload, deny):
    assert model_guard.denies(payload(model_guard)) is deny


def test_definition_changed_after_the_session_start(model_guard):
    # Without a file birth time (Linux) the session start is unknown, so the guard cannot see a definition changed after
    # it and allows the call (documented in adapters/claude-code/README.md).
    deny = hasattr(os.stat(model_guard.old), "st_birthtime")

    assert model_guard.denies({**call("nested"), "transcript_path": str(model_guard.old)}) is deny


@pytest.mark.parametrize(("agent_type", "deny"), [("broken", True), ("nested", False), ("crlf", False), ("nomodel", True)])
def test_without_pyyaml_same_answers(model_guard, agent_type, deny):
    # The heuristic path: block `import yaml` through a stub package that raises.
    stub = write(model_guard.tmp_root / "stub" / "yaml.py", "raise ImportError('blocked for the test')\n").parent

    assert model_guard.denies(call(agent_type), env={"PYTHONPATH": str(stub)}) is deny


@pytest.mark.parametrize(("payload", "deny"), [
    (call("quality-runner:live-verifier", model="opus"), True),
    (call("quality-runner:live-verifier", model="sonnet"), False),
    (call("general-purpose", model="sonnet", description="static-verifier: TC-1.*"), True),
    (call("general-purpose", model="claude-opus-5-6", description="static-verifier: TC-1.*"), False),
    (call("general-purpose", model="haiku", description="not a role: x"), False),
], ids=["live-verifier-on-opus", "live-verifier-on-sonnet", "static-verifier-by-description-on-sonnet",
        "static-verifier-by-description-on-opus", "not-a-role"])
def test_configured_model_per_role(model_guard, payload, deny):
    # live-verifier is "fast" = sonnet by default; static-verifier "strong" = opus, recognised by its description
    assert model_guard.denies(payload) is deny


def test_a_role_model_denial_says_the_configured_model(model_guard):
    _, out, _ = model_guard.run(call("quality-runner:live-verifier", model="opus"))

    assert "role `live-verifier` is configured as `sonnet`" in json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]


@pytest.mark.parametrize(("payload", "deny"), [
    (call("quality-runner:live-verifier", model="haiku"), False),
    (call("quality-runner:live-verifier", model="sonnet"), True),
    (call("quality-runner:rules-skeptic", model="haiku"), False),
], ids=["fast-is-haiku", "sonnet-no-longer-fast", "inherit"])
def test_project_override_and_inherit(model_guard, payload, deny):
    config = model_guard.root / "quality-runner.toml"
    config.write_text(config.read_text() + '\n[models]\nfast = "haiku"\n\n[models.roles]\nrules-skeptic = "inherit"\n')

    assert model_guard.denies(payload) is deny


@pytest.mark.parametrize("extra", ["", '\n[guards]\nrequire_agent_model = "no"\n'], ids=["not-set", "no"])
def test_off_by_default(model_guard, project, extra):
    code, out, _ = model_guard.run(agent_call(prompt="y"), root=project(extra))

    assert (code, out.strip()) == (0, "")


def test_denial_is_permission_decision_json(model_guard):
    code, out, _ = model_guard.run(agent_call(prompt="y"))
    result = json.loads(out)["hookSpecificOutput"]

    assert (code, result["hookEventName"], result["permissionDecision"]) == (0, "PreToolUse", "deny")
    assert "without an explicit model" in result["permissionDecisionReason"]


def test_no_config_is_silent_zero(model_guard, bare_dir):
    assert model_guard.run(agent_call(prompt="y"), root=bare_dir.resolve()) == (0, "", "")


def test_bad_config_is_loud(model_guard):
    write(model_guard.root / "quality-runner.toml", "= = nope")

    assert model_guard.run(agent_call(prompt="y"))[0] == 3


def test_unreadable_payload_is_error(model_guard):
    code, _, err = model_guard.run(raw="{nope")

    assert code == 1
    assert "not a JSON" in err


def test_help_and_usage(model_guard):
    code, out, _ = model_guard.run(args=("--help",), raw="")

    assert code == 0
    assert "exit codes" in out
    assert model_guard.run(args=("bogus",), raw="")[0] == 64
