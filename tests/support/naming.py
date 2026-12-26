"""The naming scan: every name a Python file binds, and the ones shorter than the rule allows."""
from __future__ import annotations

import ast

from helpers import REPO

ROOTS = [REPO / "skills" / "quality-runner" / "scripts", REPO / "adapters", REPO / "tests", REPO / "evals", REPO / "ui"]
ALLOWED = {"_", "ok", "i", "id", "ts", "ctx", "cfg"}
MIN_LENGTH = 3


def python_files():
    """Our Python files; tests/data holds sample product code, not ours, and is skipped."""
    for root in ROOTS:
        yield from sorted(path for path in root.rglob("*.py")
                          if "__pycache__" not in path.parts and not path.is_relative_to(REPO / "tests" / "data"))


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
