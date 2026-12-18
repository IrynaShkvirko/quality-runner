"""pr-ref.py: classify the run argument and find ticket keys in PR text."""
import pytest
from helpers import run_json, run_script

SCRIPT = "pr-ref.py"
TRACKER = '\n[tracker]\nprefix = "PROJ"\n'


@pytest.mark.parametrize(("arg", "fields"), [
    ("https://github.com/acme/orders-api/pull/412/files",
     {"kind": "pr", "ref": "acme/orders-api#412", "number": 412, "fallback_feature": "orders-api-pr412"}),
    ("acme/orders-api#7", {"ref": "acme/orders-api#7"}),
    ("order-rename", {"kind": "name"}),
], ids=["pr-url", "short-form", "name"])
def test_pr_url_short_form_ticket_and_name(project, arg, fields):
    code, result, err = run_json(SCRIPT, ["parse", arg], cwd=project(TRACKER))

    assert code == 0, err
    assert {key: result.get(key) for key in fields} == fields


def test_ticket_is_only_a_ticket(project):
    assert run_json(SCRIPT, ["parse", "PROJ-12"], cwd=project(TRACKER))[1] == {"kind": "ticket", "ticket": "PROJ-12"}


@pytest.mark.parametrize(("arg", "local"), [("https://github.com/acme/orders-api/pull/3", ["api"]), ("acme/other#3", [])])
def test_local_repo_matched_by_git_remote(repos_project, arg, local):
    root = repos_project({"api": "git@github.com:acme/orders-api.git", "web": "https://github.com/acme/orders-web"})
    code, result, err = run_json(SCRIPT, ["parse", arg], cwd=root)

    assert code == 0, err
    assert result["local_repos"] == local


def test_ticket_keys_from_branch_title_body(project):
    code, result, err = run_json(SCRIPT, ["ticket", "--text", "feature/PROJ-12-rename", "--text",
                                          "PROJ-12: rename an order (see also PROJ-9, ABC-1)"], cwd=project(TRACKER))

    assert code == 0, err
    assert result["tickets"] == ["PROJ-12", "PROJ-9"]


def test_branch_pattern_wins_and_none_found_is_an_answer(project):
    root = project('\n[tracker]\nprefix = "PROJ"\nticket_branch_pattern = "DEMO-[0-9]+"\n')
    _, matched, _ = run_json(SCRIPT, ["ticket", "--text", "DEMO-12 and PROJ-3"], cwd=root)
    code, none_found, err = run_json(SCRIPT, ["ticket", "--text", "fix typo"], cwd=root)

    assert matched["tickets"] == ["DEMO-12"]
    assert (code, none_found["tickets"]) == (0, [])
    assert "ask the human" in err


def test_generic_key_without_tracker_config(root):
    assert run_json(SCRIPT, ["ticket", "--text", "Fixes ORD-77 in the list"], cwd=root)[1]["tickets"] == ["ORD-77"]


@pytest.mark.parametrize("command", ["ticket", "parse"])
def test_a_command_without_its_argument_is_a_usage_error(root, command):
    assert run_script(SCRIPT, [command], cwd=root)[0] == 64
