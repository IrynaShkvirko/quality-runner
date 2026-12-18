"""route-no-ui.py: the same no-UI observation is a bug or a security-backlog entry by `qa.no_ui_findings`."""
import pytest
from helpers import run_json, run_script

SCRIPT = "route-no-ui.py"

# One observation: a viewer's direct PATCH renames an order; the docs promise 403 (oracle yes) or say nothing (no).
ROUTES = [
    ("bug-with-oracle", "yes", "new-bug"), ("bug-with-oracle", "no", "security-backlog"),
    ("ui-only-bug-in-security", "yes", "security-backlog"), ("ui-only-bug-in-security", "no", "security-backlog"),
    ("always-bug", "yes", "new-bug"), ("always-bug", "no", "new-bug"),
    ("ask", "yes", "ask"), ("ask", "no", "ask"),
]
SETTINGS = sorted({setting for setting, _, _ in ROUTES})


def setting(value: str) -> str:
    return f'no_ui_findings = "{value}"\n'


def test_help():
    code, out, _ = run_script(SCRIPT, ["--help"])

    assert code == 0
    assert "exit codes" in out


@pytest.mark.parametrize(("value", "oracle", "disposition"), ROUTES)
def test_each_value_routes_the_same_observation(project, value, oracle, disposition):
    code, result, err = run_json(SCRIPT, ["--oracle", oracle], cwd=project(setting(value)))

    assert code == 0, err
    assert (result["setting"], result["disposition"]) == (value, disposition)


@pytest.mark.parametrize(("oracle", "disposition"), [("yes", "new-bug"), ("no", "security-backlog")])
def test_default_is_bug_with_oracle(project, oracle, disposition):
    assert run_json(SCRIPT, ["--oracle", oracle], cwd=project())[1]["disposition"] == disposition


def test_always_bug_without_oracle_marks_expectation_from_code(project):
    _, result, _ = run_json(SCRIPT, ["--oracle", "no"], cwd=project(setting("always-bug")))

    assert "from code, to confirm" in result["expected"]


def test_unknown_value_is_a_config_error(project):
    code, _, err = run_script(SCRIPT, ["--oracle", "yes"], cwd=project(setting("bug-if-oracle")))

    assert code == 3
    assert "expected one of" in err


def test_show_lists_setting_risk_and_table(project):
    code, result, _ = run_json(SCRIPT, [], cwd=project(setting("ask")))

    assert (code, result["setting"]) == (0, "ask")
    assert set(result["table"]) == set(SETTINGS)
    assert result["risk"]
