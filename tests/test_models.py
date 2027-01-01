"""models.py: sub-agent models per role and the recommended model per phase."""
import pytest
from helpers import run_json

SCRIPT = "models.py"
OVERRIDES = '\n[models]\nstrong = "fable"\n\n[models.roles]\ncode-mapper = "haiku"\n\n[models.effort]\nstatic-verifier = "medium"\n'


@pytest.mark.parametrize(("args", "field", "expected"), [
    (["resolve", "live-verifier"], "model", "sonnet"),
    (["phase", "P2"], "model", "opus"),
    (["phase", "P3"], "model", None),
])
def test_defaults(project, args, field, expected):
    _, result, _ = run_json(SCRIPT, args, cwd=project())

    assert result[field] == expected


def test_default_static_verifier_is_the_strong_tier(project):
    code, result, err = run_json(SCRIPT, ["resolve", "static-verifier"], cwd=project())

    assert (code, result["model"], result["tier"], result["effort"]) == (0, "opus", "strong", None), err


def test_project_overrides_tier_role_and_effort(project):
    root = project(OVERRIDES)
    _, static, _ = run_json(SCRIPT, ["resolve", "static-verifier"], cwd=root)
    _, mapper, _ = run_json(SCRIPT, ["resolve", "code-mapper"], cwd=root)
    _, skeptic, _ = run_json(SCRIPT, ["resolve", "rules-skeptic"], cwd=root)

    assert (static["model"], static["effort"]) == ("fable", "medium")
    assert mapper == {"role": "code-mapper", "model": "haiku", "tier": None, "effort": None}
    assert skeptic["model"] == "fable"                     # other roles keep their default tier


@pytest.mark.parametrize(("args", "code"), [(["resolve", "nobody"], 3), (["phase", "P9"], 64)],
                         ids=["unknown-role", "unknown-phase"])
def test_unknown_names_are_refused(project, args, code):
    assert run_json(SCRIPT, args, cwd=project())[0] == code


def test_list(project):
    code, result, _ = run_json(SCRIPT, ["list"], cwd=project())

    assert code == 0
    assert sorted(item["role"] for item in result["roles"]) == \
        ["code-mapper", "context-collector", "live-verifier", "rules-skeptic", "static-verifier", "test-reviewer", "test-writer",
         "work-reviewer"]
