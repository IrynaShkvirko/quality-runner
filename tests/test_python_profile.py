"""The Python profile: its starter folder is a setup the target resolver recognises, and its examples are Python."""
import ast
import re
import tomllib

import _automation
import pytest
from helpers import REPO

SKILL = REPO / "skills" / "automate"
STARTER = SKILL / "assets" / "python"
BLOCKS = re.findall(r"^```python\n(.*?)^```$", (SKILL / "references/python.md").read_text(encoding="utf-8"),
                    re.M | re.S)


def test_the_starter_is_found_as_a_python_setup():
    assert _automation.suites(STARTER) == [_automation.Suite(".", "python")]


def test_the_starter_registers_the_case_marker():
    options = tomllib.loads((STARTER / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["pytest"]["ini_options"]

    assert options["markers"][0].startswith("tc(case)")
    assert "--strict-markers" in options["addopts"]


@pytest.mark.parametrize("path", sorted(STARTER.rglob("*.py")), ids=lambda path: path.name)
def test_the_starter_files_are_python(path):
    ast.parse(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("block", BLOCKS, ids=lambda block: block.split("\n")[0])
def test_every_example_of_the_profile_is_python(block):
    ast.parse(block)


def test_the_profile_has_examples():
    assert len(BLOCKS) >= 6
