"""Names in the scripts, the adapter and the tests say what they hold.

One- and two-letter names (`p`, `a`, `k, v`, `d`) make a reader stop and look up what they are.
This test fails on any new binding that short. A few short words are allowed because they are
whole words or common abbreviations: see ALLOWED. JSON fields declared on a TypedDict keep the
name the data uses. Fixture files under tests/fixtures are sample product code, not ours, and are skipped.
"""
import ast
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ROOTS = [REPO / "skills" / "quality-runner" / "scripts", REPO / "adapters", REPO / "tests"]
ALLOWED = {"_", "ok", "i", "id", "ts", "ctx", "cfg"}
MIN_LENGTH = 3


def python_files():
    for root in ROOTS:
        yield from sorted(path for path in root.rglob("*.py")
                          if "__pycache__" not in path.parts and "fixtures" not in path.parts)


def target_names(node):
    """Names bound by an assignment, loop or `with` target."""
    if isinstance(node, ast.Name):
        yield node.id, node.lineno
    elif isinstance(node, (ast.Tuple, ast.List)):
        for element in node.elts:
            yield from target_names(element)
    elif isinstance(node, ast.Starred):
        yield from target_names(node.value)
    elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in ("self", "cls"):
        yield node.attr, node.lineno


def is_typed_dict(node):
    return any(getattr(base, "id", getattr(base, "attr", "")) == "TypedDict" for base in node.bases)


def bindings(tree):
    """(name, line) for every name the code binds."""
    typed_dict_fields = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and is_typed_dict(node):
            typed_dict_fields |= {id(stmt) for stmt in node.body if isinstance(stmt, ast.AnnAssign)}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            yield node.name, node.lineno
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            params = node.args
            for arg in params.posonlyargs + params.args + params.kwonlyargs + [params.vararg, params.kwarg]:
                if arg is not None:
                    yield arg.arg, arg.lineno
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                yield from target_names(target)
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)) and id(node) not in typed_dict_fields:
            yield from target_names(node.target)
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
            yield from target_names(node.target)
        elif isinstance(node, ast.withitem) and node.optional_vars is not None:
            yield from target_names(node.optional_vars)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            yield node.name, node.lineno
        elif isinstance(node, ast.NamedExpr):
            yield from target_names(node.target)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if alias.asname:
                    yield alias.asname, node.lineno


def short_names(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return sorted({(line, name) for name, line in bindings(tree) if len(name) < MIN_LENGTH and name not in ALLOWED})


class Naming(unittest.TestCase):
    def test_no_one_or_two_letter_names(self):
        found = [f"{path.relative_to(REPO)}:{line}: `{name}`"
                 for path in python_files() for line, name in short_names(path)]
        self.assertEqual(found, [], "give these a name that says what they hold "
                                    f"(allowed short names: {', '.join(sorted(ALLOWED))})")

    def test_the_scan_catches_each_kind_of_binding(self):
        source = ("import json as js\n"
                  "def f(a, *b, c=1, **d): pass\n"
                  "class Ab: pass\n"
                  "e = [g for g in []]\n"
                  "for h in []: pass\n"
                  "with open('x') as fh: pass\n"
                  "try: pass\nexcept Exception as ex: pass\n"
                  "fn = lambda lm: lm\n"
                  "if (wa := 1): pass\n")
        names = {name for name, _ in bindings(ast.parse(source))}
        self.assertLessEqual({"js", "f", "a", "b", "c", "d", "Ab", "e", "g", "h", "fh", "ex", "fn", "lm", "wa"}, names)

    def test_typed_dict_fields_keep_the_data_name(self):
        source = "from typing import TypedDict\nclass Row(TypedDict):\n    ev: str\n"
        self.assertNotIn("ev", {name for name, _ in bindings(ast.parse(source))})


if __name__ == "__main__":
    unittest.main()
