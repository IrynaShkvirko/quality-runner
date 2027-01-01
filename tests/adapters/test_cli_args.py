"""_cli_args: the arguments of a headless run - new and resumed sessions, limits, tool lists, refused values."""
import pytest
from _cli_args import RunSpec, build_run_args

SESSION = "0f8fad5b-d9cb-469f-a165-70867728950e"
STREAMING = ["-p", "--output-format", "stream-json", "--verbose", "--input-format", "stream-json"]


def test_new_session():
    args = build_run_args(RunSpec(plugin_dir="/plugin", session_id=SESSION))

    assert args == [*STREAMING, "--session-id", SESSION, "--plugin-dir", "/plugin"]


def test_resumed_session():
    args = build_run_args(RunSpec(plugin_dir="/plugin", resume=SESSION))

    assert args == [*STREAMING, "--resume", SESSION, "--plugin-dir", "/plugin"]


def test_every_option():
    spec = RunSpec(plugin_dir="/plugin", session_id=SESSION, model="some-model", max_turns=40, max_budget_usd=2.5,
                   allowed_tools=("Read", "Grep"), disallowed_tools=("WebFetch",), mcp_config="/run/mcp.json",
                   permission_prompt_tool="mcp__runner__approve")

    args = build_run_args(spec)

    assert args[args.index(SESSION) + 1:] == [
        "--plugin-dir", "/plugin", "--mcp-config", "/run/mcp.json", "--model", "some-model", "--max-turns", "40",
        "--max-budget-usd", "2.5", "--permission-prompt-tool", "mcp__runner__approve",
        "--allowedTools", "Read,Grep", "--disallowedTools", "WebFetch"]


@pytest.mark.parametrize("fields", [
    {},
    {"session_id": SESSION, "resume": SESSION},
    {"session_id": "not-a-uuid"},
    {"resume": "--dangerously-skip-permissions"},
    {"session_id": SESSION, "model": "--dangerously-skip-permissions"},
    {"session_id": SESSION, "allowed_tools": ("--dangerously-skip-permissions",)},
    {"session_id": SESSION, "max_turns": 0},
    {"session_id": SESSION, "max_budget_usd": -1.0},
], ids=["no-session", "both-sessions", "bad-id", "flag-as-id", "flag-as-model", "flag-as-tool", "no-turns", "no-budget"])
def test_refused(fields):
    with pytest.raises(ValueError):
        RunSpec(plugin_dir="/plugin", **fields)


def test_plugin_dir_is_required():
    with pytest.raises(ValueError):
        RunSpec(plugin_dir="", session_id=SESSION)
