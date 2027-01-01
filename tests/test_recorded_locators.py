"""Rule unrecorded-locator, in both languages, and the two scripts that apply it."""
import types

import _recorded
import pytest
from helpers import run_json, write
from test_automation_writer import FILE, SPEC, writing  # noqa: F401 -- `writing` is a fixture

LOCATORS = """# Locators — orders

## Locators

| Element | Kind | Value | Matches | Found in |
|---|---|---|---|---|
| New order button | role | button "New order" | 1 | live |
| Title field | label | Title | 1 | live |
| Orders heading | text | "All orders" | 1 | live |
| Total line | test-id | order-total-net | 1 | live |
| each order row | role | row within Orders heading | 3 | live |
| order total | none | — | — | live |
"""
CASES = "### TC-1.3\nThe alert says Title is too long.\n"


class Config:
    def __init__(self, root):
        self.root = root

    def path(self, key, **parts):
        return self.root / "locators" / parts["feature"] / f"{parts['screen']}.md"


@pytest.fixture
def found(tmp_path):
    """The lines of ``code`` (a file named ``name``) that the rule reports."""
    write(tmp_path / "locators/PROJ-12/orders.md", LOCATORS)
    plan = types.SimpleNamespace(files=[write(tmp_path / "cases.md", CASES)])

    def run(name: str, code: str, lines: set | None = None) -> list[int]:
        path = write(tmp_path / name, code)
        out = _recorded.problems(Config(tmp_path), "PROJ-12", plan, [(name, path, lines)])
        return [int(problem.split(":")[1]) for problem in out]
    return run


PYTHON = [
    ('page.get_by_role("button", name="New order")', False),
    ('page.get_by_role("button", name="new ORDER", exact=True)', False),
    ('page.get_by_role("button", name="Create")', True),
    ('page.get_by_role("link", name="New order")', True),
    ('page.get_by_label("Title")', False),
    ('page.get_by_label("Name")', True),
    ('page.get_by_text("All orders")', False),
    ('page.get_by_text("Title is too long")', False),          # the case names it
    ('page.get_by_text("Title is too lon")', True),
    ('page.get_by_role("alert")', False),                      # no name to invent
    ('page.get_by_role("row").filter(has_text=title)', False),
    ('page.get_by_role("button", name=period)', False),
    ('page.get_by_text(title)', False),
    ('page.get_by_test_id("order-total-net")', False),
    ('page.get_by_test_id("order-sum")', True),
    ('page.get_by_test_id(f"order-total-{kind}")', False),
    ('page.get_by_test_id(f"cart-{kind}")', True),
    ('page.get_by_placeholder("Search")', True),
    ('page.get_by_title("Close")', True),
]
TYPESCRIPT = [
    ("page.getByRole('button', { name: 'New order', exact: true })", False),
    ("page.getByRole('button', { name: 'Create' })", True),
    ("page.getByRole('button', { name: period, exact: true })", False),
    ("page.getByRole('button', { name })", False),
    ("page.getByRole('alert')", False),
    ("page.getByLabel(`Title`)", False),
    ("page.getByLabel('Name', { exact: true })", True),
    ("page.getByText(/ord.rs/)", False),
    ("page.getByTestId('order-sum')", True),
    ("page.getByTestId(`order-total-${kind}`)", False),
    ("page.getByTestId(`cart-${kind}`)", True),
    ("page.getByTestId('order-total-' + kind)", False),
    ("// page.getByTestId('order-sum')", False),
    ("page.getByRole(\n  'button',\n  { name: 'Create' },\n)", True),
]


@pytest.mark.parametrize(("code", "refused"), PYTHON)
def test_python(found, code, refused):
    assert found("page.py", code + "\n") == ([1] if refused else [])


@pytest.mark.parametrize(("code", "refused"), TYPESCRIPT)
def test_typescript(found, code, refused):
    assert found("page.ts", code + "\n") == ([1] if refused else [])


def test_only_the_lines_this_branch_added_are_reported(found):
    code = 'page.get_by_label("Old")\npage.get_by_label("New")\n'

    assert found("page.py", code, {2}) == [2]


def test_commit_and_check_refuse_it_and_the_setting_turns_it_off(writing):  # noqa: F811
    root, tree = writing
    write(tree / SPEC, (tree / SPEC).read_text().replace("expect(1);",
                                                         "page.getByTestId('made-up'); expect(1);", 1))
    assert run_json("run-test-file.py", FILE, cwd=root)[0] == 0

    code, result, _ = run_json("commit-test-file.py", FILE, cwd=root)

    assert code == 2 and any("unrecorded-locator" in line for line in result["violations"]), result
    config = root / "quality-runner.toml"
    config.write_text(config.read_text() + '\n[automation]\nrules_off = ["unrecorded-locator"]\n')
    code, result, _ = run_json("commit-test-file.py", FILE, cwd=root)
    assert code == 0, result
