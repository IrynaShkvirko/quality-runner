"""Names in the scripts, the adapter and the tests say what they hold.

One- and two-letter names (`p`, `a`, `k, v`, `d`) make a reader stop and look up what they are. This test fails on any
new binding that short. A few short words are allowed because they are whole words or common abbreviations: see
support.naming.ALLOWED. JSON fields declared on a TypedDict keep the name the data uses. tests/data holds sample
product code, not ours, and is skipped.
"""
import ast

import pytest
from helpers import REPO
from support.naming import ALLOWED, bindings, python_files, short_names

SCAN_SAMPLE = ("import json as js\n"
               "def f(a, *b, c=1, **d): pass\n"
               "class Ab: pass\n"
               "e = [g for g in []]\n"
               "for h in []: pass\n"
               "with open('x') as fh: pass\n"
               "try: pass\nexcept Exception as ex: pass\n"
               "fn = lambda lm: lm\n"
               "if (wa := 1): pass\n")


@pytest.mark.parametrize("path", list(python_files()), ids=lambda path: str(path.relative_to(REPO)))
def test_no_one_or_two_letter_names(path):
    found = [f"{line}: `{name}`" for line, name in short_names(path)]

    assert found == [], f"give these a name that says what they hold (allowed short names: {', '.join(sorted(ALLOWED))})"


def test_the_scan_catches_each_kind_of_binding():
    names = {name for name, _ in bindings(ast.parse(SCAN_SAMPLE))}

    assert {"js", "f", "a", "b", "c", "d", "Ab", "e", "g", "h", "fh", "ex", "fn", "lm", "wa"} <= names


def test_typed_dict_fields_keep_the_data_name():
    source = "from typing import TypedDict\nclass Row(TypedDict):\n    ev: str\n"

    assert "ev" not in {name for name, _ in bindings(ast.parse(source))}
