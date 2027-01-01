"""check-automation-map.py: every case has a row, a case that was not chosen is never planned, listed tests exist."""
import pytest
from helpers import data_text, replaced, run_json, run_script

SCRIPT = "check-automation-map.py"
CONFIG = '\n[tracker]\nprefix = "PROJ"\n\n[[repos.list]]\nname = "web"\npath = "./web"\nrole = "frontend"\n'
WRITES = "## Bugs\n\n| Finding | Title | Ticket |\n|---|---|---|\n| BUG-1 | Wrong total | PROJ-51 |\n"
MAP = "qa-work/automation/PROJ-12.md"
SPEC = "e2e/tests/orders.spec.ts"


@pytest.fixture
def planned(project):
    """A project with the orders cases, the writes file and a map that matches them; `edits` change the map."""
    def build(*edits: tuple[str, str]):
        root = project(CONFIG)
        for relative, content in (("qa-work/test-cases/orders/regression-v1.0.md", data_text("select-cases/cases.md")),
                                  ("qa-work/writes/PROJ-12.md", WRITES),
                                  (MAP, replaced(data_text("automation-map/ok.md"), *edits))):
            (root / relative).parent.mkdir(parents=True, exist_ok=True)
            (root / relative).write_text(content, encoding="utf-8")
        (root / "web").mkdir()
        return root
    return build


def check(root, *arguments: str) -> tuple[int, list[str]]:
    code, result, err = run_json(SCRIPT, ["--feature", "PROJ-12", *arguments], cwd=root)
    assert result, err
    return code, result["violations"]


def write_spec(root, *cases: str) -> None:
    spec = root / "web" / SPEC
    spec.parent.mkdir(parents=True)
    spec.write_text("".join(f"test('x', {{ annotation: '{case}' }})\n" for case in cases), encoding="utf-8")


ALL_WRITTEN = tuple(f"PROJ-12/TC-{number}" for number in ("1.1", "1.2", "1.3", "1.4"))


def test_a_complete_map_passes_and_nothing_is_written_to_the_product(planned):
    root = planned()

    assert check(root) == (0, [])
    assert list((root / "web").iterdir()) == []


@pytest.mark.parametrize(("edit", "problem"), [
    (("| PROJ-12/TC-2.2 | — | left-out | — | no live verdict | — | |\n", ""), "PROJ-12/TC-2.2: missing from the map"),
    (("| PROJ-12/TC-2.2 | — | left-out | — | no live verdict |", f"| PROJ-12/TC-2.2 | {SPEC} | automate | — | |"),
     "PROJ-12/TC-2.2: status `automate`"),
    (("| PROJ-51 |", "| broken |"), "the reason must name the ticket (PROJ-51)"),
    (("| no live verdict |", "| |"), "left out without a reason"),
    (("| PROJ-12/TC-2.2 |", "| PROJ-12/TC-9.9 |"), "PROJ-12/TC-9.9: not a case of PROJ-12"),
    ((f"| PROJ-12/TC-1.2 | {SPEC} |", "| PROJ-12/TC-1.2 | src/orders.spec.ts |"), "is not inside the test folder"),
    ((f"| PROJ-12/TC-1.2 | {SPEC} |", "| PROJ-12/TC-1.2 | — |"), "names no test file"),
    (("- Folder: e2e\n", ""), "the header has no `- Folder: …` line"),
    (("## New packages\n\n- none\n", ""), "section `## New packages` is missing"),
])
def test_a_wrong_map_is_refused(planned, edit, problem):
    code, violations = check(planned(edit))

    assert code == 2
    assert any(problem in violation for violation in violations), violations


UI_ROW = f"| PROJ-12/TC-1.2 | {SPEC} | automate | — | | ui | the row is shown |"


@pytest.mark.parametrize(("edit", "problem"), [
    (("| ui | the row is shown |", "| unit | the row is shown |"), "level `unit`, but a planned case is api or ui or e2e"),
    (("| ui | the row is shown |", "| ui | |"), "say why it is `ui`"),
    (("| ui | the row is shown |", "| api | a server answer |"), "belongs in the `api` screen row only"),
    (("| api | a server answer |\n| PROJ-12/TC-1.4", "| e2e | a journey |\n| PROJ-12/TC-1.4"), "only in the `api` screen row"),
    ((UI_ROW, UI_ROW.removesuffix(" ui | the row is shown |")), "a row needs 7 cells"),
])
def test_a_planned_case_needs_a_level_that_fits_its_screen(planned, edit, problem):
    code, violations = check(planned(edit))

    assert code == 2
    assert any(problem in violation for violation in violations), violations


def test_a_plan_approved_without_levels_still_passes(planned):
    old = (UI_ROW, UI_ROW.removesuffix(" ui | the row is shown |"))

    assert check(planned(old, ("Approval: pending", "Approval: approved 2026-12-29")), "--approved") == (0, [])


def test_a_case_listed_twice_is_refused(planned):
    row = "| PROJ-12/TC-2.2 | — | left-out | — | no live verdict | — | |\n"

    assert check(planned((row, row + row)))[1] == ["PROJ-12/TC-2.2: listed twice"]


def test_a_chosen_case_may_be_dropped_with_a_reason(planned):
    edit = (f"| PROJ-12/TC-1.2 | {SPEC} | automate | — | |", "| PROJ-12/TC-1.2 | — | left-out | — | covered by 1.1 |")

    screens = ("PROJ-12/TC-1.1, PROJ-12/TC-1.2 |", "PROJ-12/TC-1.1 |")

    assert check(planned(edit, screens)) == (0, [])


def test_approved_needs_a_dated_approval(planned):
    assert check(planned(), "--approved")[0] == 2
    assert check(planned(("Approval: pending", "Approval: approved 2026-12-29")), "--approved") == (0, [])


def test_written_needs_every_listed_test(planned):
    root = planned()

    assert f"PROJ-12/TC-1.1: {SPEC} does not exist in web" in check(root, "--written")[1]

    write_spec(root, *ALL_WRITTEN[:3])
    assert check(root, "--written")[1] == [f"PROJ-12/TC-1.4: no test in {SPEC} carries this id"]


def test_written_passes_when_every_test_carries_its_case(planned):
    root = planned()
    write_spec(root, *ALL_WRITTEN)

    assert check(root, "--written") == (0, [])


def test_no_map_is_an_input_error(project):
    code, _, err = run_script(SCRIPT, ["--feature", "PROJ-12"], cwd=project())

    assert code == 4
    assert "no automation map" in err
