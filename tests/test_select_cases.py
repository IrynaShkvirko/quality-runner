"""select-cases.py: the live verdict decides which cases become tests."""
import pytest
from helpers import data_text, run_json

SCRIPT = "select-cases.py"
TRACKER = '\n[tracker]\nprefix = "PROJ"\n'
WRITES = "## Bugs\n\n| Finding | Title | Ticket |\n|---|---|---|\n| BUG-1 | Wrong total | PROJ-51 |\n| BUG-2 | Typo | not-filed: minor |\n"


@pytest.fixture
def verdict_project(project):
    """A project whose orders test cases hold every kind of verdict, with the writes file of PROJ-12."""
    root = project(TRACKER)
    for relative, content in (("qa-work/test-cases/orders/regression-v1.0.md", data_text("select-cases/cases.md")),
                              ("qa-work/writes/PROJ-12.md", WRITES)):
        (root / relative).parent.mkdir(parents=True)
        (root / relative).write_text(content, encoding="utf-8")
    return root


def select(root, *arguments: str) -> tuple[int, dict]:
    code, result, _ = run_json(SCRIPT, ["--feature", "PROJ-12", *arguments], cwd=root)
    return code, result


def by_case(rows: list[dict], field: str) -> dict:
    return {row["case"].removeprefix("PROJ-12/"): row.get(field) for row in rows}


def test_every_verdict_lands_in_its_group(verdict_project):
    code, result = select(verdict_project)

    assert code == 0
    assert list(by_case(result["chosen"], "title")) == ["TC-1.1", "TC-1.2"]
    assert by_case(result["expected_failure"], "tickets") == {"TC-1.3": ["PROJ-51"], "TC-1.4": ["PROJ-52"]}
    assert by_case(result["left_out"], "reason") == {
        "TC-1.5": "failed, no filed bug", "TC-1.6": "partly confirmed", "TC-1.7": "blocked, never run",
        "TC-1.8": "live verdict is unverified", "TC-1.9": "checked statically only",
        "TC-2.1": "deferred, not run live", "TC-2.2": "no live verdict"}


def test_mobile_cases_are_left_out(verdict_project):
    mobile = verdict_project / "qa-work/test-cases/mobile/orders/regression-v1.0.md"
    mobile.parent.mkdir(parents=True)
    mobile.write_text(data_text("select-cases/cases.md"), encoding="utf-8")

    code, result = select(verdict_project, str(mobile))

    assert (code, result["counts"]) == (0, {"chosen": 0, "expected_failure": 0, "left_out": 11})
    assert set(by_case(result["left_out"], "reason").values()) == {"mobile case"}


def test_a_feature_without_cases_is_an_input_error(verdict_project):
    code, _, stderr = run_json(SCRIPT, ["--feature", "PROJ-99"], cwd=verdict_project)

    assert code == 4
    assert "PROJ-99" in stderr


def test_a_file_without_cases_is_a_violation(verdict_project):
    empty = verdict_project / "empty.md"
    empty.write_text("# nothing\n", encoding="utf-8")

    assert select(verdict_project, str(empty))[0] == 2


@pytest.mark.parametrize(("removed", "warned"), [(True, True), (False, False)], ids=["no-writes-file", "writes-file"])
def test_a_missing_writes_file_is_said_and_not_silently_dropping_bugs(verdict_project, removed, warned):
    if removed:
        (verdict_project / "qa-work/writes/PROJ-12.md").unlink()

    _, result = select(verdict_project)

    assert bool(result["warnings"]) is warned
    assert not warned or "qa-work/writes/PROJ-12.md does not exist" in result["warnings"][0]
