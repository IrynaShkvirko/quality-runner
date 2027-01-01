"""automation-target.py: the repository, folder and language that generated tests go to."""
import pytest
from helpers import git, run_json, run_script

SCRIPT = "automation-target.py"
TYPESCRIPT = {"e2e/playwright.config.ts": ""}
PYTHON = {"tests/requirements-test.txt": "pytest-playwright==0.7\n"}


def automation(**settings: str) -> str:
    return "\n[automation]\n" + "".join(f"{key} = {value}\n" for key, value in settings.items())


def target(root, *arguments: str) -> dict:
    code, result, err = run_json(SCRIPT, list(arguments), cwd=root)
    assert code == 0, err
    return result


def resolved(result: dict) -> tuple:
    return result["repo"], result["folder"], result["language"], result["existing_tests"]


@pytest.mark.parametrize(("repositories", "expected"), [
    pytest.param({"api": ("backend", {}), "web": ("frontend", TYPESCRIPT)}, ("web", "e2e", "typescript", True),
                 id="typescript"),
    pytest.param({"api": ("backend", PYTHON), "web": ("frontend", {})}, ("api", "tests", "python", True),
                 id="python-tests-in-the-backend"),
    pytest.param({"api": ("backend", {}), "web": ("frontend", {})}, ("web", "e2e", "typescript", False),
                 id="no-tests-yet"),
    pytest.param({"api": ("backend", {})}, ("api", "e2e", "typescript", False), id="backend-only"),
    pytest.param({"shop": ("monorepo", {})}, ("shop", "e2e", "typescript", False), id="monorepo"),
    pytest.param({"web": ("frontend", {"node_modules/pkg/playwright.config.ts": ""})},
                 ("web", "e2e", "typescript", False), id="installed-packages-are-not-tests"),
    pytest.param({"web": ("frontend", {"playwright.config.ts": ""})}, ("web", ".", "typescript", True),
                 id="config-at-the-repository-root"),
])
def test_product_repository_folder_and_language(product, repositories, expected):
    assert resolved(target(product(repositories))) == expected


def test_two_frontends_are_asked_not_guessed(product):
    result = target(product({"web": ("frontend", {}), "admin": ("frontend", {})}))

    assert result["status"] == "ask"
    assert [candidate["repo"] for candidate in result["candidates"]] == ["web", "admin"]


def test_two_test_folders_are_asked_until_a_language_is_given(product):
    root = product({"web": ("frontend", {**TYPESCRIPT, **PYTHON})})

    assert [candidate["folder"] for candidate in target(root)["candidates"]] == ["e2e", "tests"]
    assert resolved(target(root, "--lang", "python")) == ("web", "tests", "python", True)


def test_overrides_and_settings(product):
    root = product({"web": ("frontend", TYPESCRIPT), "api": ("backend", {})},
                   automation(repo='"api"', folder='"checks"', language='"python"', repeat="5"))

    assert resolved(target(root)) == ("api", "checks", "python", False)
    assert target(root)["repeat"] == 5
    assert resolved(target(root, "--repo", "web", "--lang", "typescript")) == ("web", "checks", "typescript", False)


def test_a_path_to_another_repository(product):
    root = product({"web": ("frontend", {})}, automation(repo='"./qa-tests"'))
    (root / "qa-tests").mkdir()

    assert resolved(target(root)) == ("qa-tests", "e2e", "typescript", False)


@pytest.mark.parametrize(("settings", "reason"), [
    ({"language": '"ruby"'}, "expected auto, typescript or python"),
    ({"folder": '"../elsewhere"'}, "outside the repository"),
    ({"repo": '"./missing"'}, "is not a folder"),
    ({"repeat": "0"}, "whole number"),
    ({"max_attempts": '"five"'}, "whole number"),
    ({"branch_pattern": '"qa/tests"'}, "{feature}"),
])
def test_bad_settings_are_config_errors(product, settings, reason):
    code, _, err = run_script(SCRIPT, [], cwd=product({"web": ("frontend", {})}, automation(**settings)))

    assert code == 3
    assert reason in err


def test_no_repositories_is_a_config_error(root):
    code, _, err = run_script(SCRIPT, [], cwd=root)

    assert code == 3
    assert "repos.list" in err


def test_a_product_in_a_subfolder_of_its_git_repository_keeps_that_path(product):
    root = product({"client": ("frontend", {})})
    git(root, "init", "-q", "-b", "feat/orders")

    result = target(root)

    assert (result["folder"], result["base"]) == ("client/e2e", "feat/orders")
