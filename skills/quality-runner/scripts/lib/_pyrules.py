"""Static rules for generated Playwright tests in Python (skills/automate/references/test-rules.md).

The rule names are those of the TypeScript rules (_tsrules), so one setting turns a rule off for both. The source is
read with ``ast``, so comments never cause a finding. A finding is ``(first line, last line, message)``; a message
never repeats a value from the file.

  RULES                          the rules; `optional` ones assume the layout of a new `e2e/` folder
  check(text, path, on) -> [(rule, first line, last line, message)]
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import PurePosixPath

import _tsrules

SECRET_NAME = re.compile(r"(?i)(?:password|passwd|secret|token|api[_-]?key)$")
SELECTOR_CALLS = {"locator", "frame_locator", "wait_for_selector", "query_selector", "query_selector_all"}


@dataclass
class Source:
    path: str
    tree: ast.Module

    @property
    def is_test_file(self) -> bool:
        name = PurePosixPath(self.path).name
        return name.startswith("test_") or name.endswith("_test.py")

    def nodes(self, kind: type) -> list:
        return [node for node in ast.walk(self.tree) if isinstance(node, kind)]


def dotted(node: ast.AST) -> str:
    """`pytest.mark.xfail` for that expression; a call in the chain keeps its name: `a.b().c` is `a.b.c`."""
    if isinstance(node, ast.Call):
        return dotted(node.func)
    if isinstance(node, ast.Attribute):
        return f"{dotted(node.value)}.{node.attr}"
    return node.id if isinstance(node, ast.Name) else ""


def _last(node: ast.Call) -> str:
    return node.func.attr if isinstance(node.func, ast.Attribute) else dotted(node.func)


def _text(node: ast.AST | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _keyword(node: ast.Call, name: str) -> ast.AST | None:
    return next((keyword.value for keyword in node.keywords if keyword.arg == name), None)


def _is_true(node: ast.AST | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is True


def _at(node: ast.AST, message: str) -> tuple[int, int, str]:
    return node.lineno, node.end_lineno or node.lineno, message


def _calls(source: Source, names: set[str], message: str, last_only: bool = False) -> list:
    return [_at(node, message) for node in source.nodes(ast.Call)
            if (_last(node) if last_only else dotted(node.func)) in names]


def fixed_wait(source: Source) -> list:
    message = "a fixed wait: wait for an element, a response or a state"
    return (_calls(source, {"wait_for_timeout"}, message, last_only=True)
            + _calls(source, {"time.sleep", "asyncio.sleep", "sleep"}, message))


def _selectors(source: Source):
    for node in source.nodes(ast.Call):
        value = _text(node.args[0]) if node.args else None
        if _last(node) in SELECTOR_CALLS and value is not None:
            yield node, value.strip()


def xpath(source: Source) -> list:
    return [_at(node, "an XPath selector: use a role, label or test id")
            for node, selector in _selectors(source) if _tsrules._is_xpath(selector)]


def css_chain(source: Source) -> list:
    return [_at(node, "a CSS chain through the layout: use a role, label or test id")
            for node, selector in _selectors(source) if _tsrules.is_css_chain(selector)]


def _docstrings(tree: ast.Module) -> set[int]:
    return {id(node.value) for node in ast.walk(tree)
            if isinstance(node, ast.Expr) and _text(node.value) is not None}


def _strings(source: Source):
    documentation = _docstrings(source.tree)
    for node in source.nodes(ast.Constant):
        if isinstance(node.value, str) and id(node) not in documentation:
            yield node, node.value


def hardcoded_url(source: Source) -> list:
    return [_at(node, "an address in the code: read it from a variable, use a path") for node, value in _strings(source)
            if any(not _tsrules.ALLOWED_URL.match(found) for found in re.findall(r"\b(?:https?|wss?)://[^\s\"']+", value))]


def _named_values(source: Source):
    """(name, value node, where) for every assignment, keyword, default and dictionary entry."""
    for node in ast.walk(source.tree):
        if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                name = dotted(target) or (_text(target.slice) if isinstance(target, ast.Subscript) else "")
                yield name or "", node.value, node
        elif isinstance(node, ast.keyword) and node.arg:
            yield node.arg, node.value, node.value
        elif isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values, strict=True):
                yield _text(key) or "", value, value


def secret(source: Source) -> list:
    message = "a password, token or key in the code: read it from a variable by name"
    out = [_at(where, message) for name, value, where in _named_values(source)
           if SECRET_NAME.search(name) and _text(value) and not _tsrules.NOT_A_SECRET.fullmatch(_text(value))]
    for node in source.nodes(ast.Call):
        if _last(node) in ("fill", "type", "press_sequentially") and node.args and _text(node.args[0]):
            target = ast.unparse(node.func)
            if re.search(r"(?i)password|passwd|secret|token|api[_-]?key", target):
                out.append(_at(node, message))
    out += [_at(node, message) for node, value in _strings(source)
            if re.search(r"\bBearer\s+[A-Za-z0-9._-]{16,}", value)]
    return out


def loose_schema(source: Source) -> list:
    message = 'a model that lets unknown fields through: set model_config = ConfigDict(extra="forbid")'
    strict: set[str] = set()
    out = []
    for node in source.nodes(ast.ClassDef):
        bases = {dotted(base).rsplit(".", 1)[-1] for base in node.bases}
        settings = [statement.value for statement in node.body if isinstance(statement, ast.Assign)
                    and any(dotted(target) == "model_config" for target in statement.targets)]
        extra = [_text(_keyword(value, "extra")) for value in settings if isinstance(value, ast.Call)]
        extra += [_text(keyword.value) for keyword in node.keywords if keyword.arg == "extra"]
        if "forbid" in extra or (bases & strict and not extra):
            strict.add(node.name)
        elif "BaseModel" in bases or bases & strict:
            out.append(_at(node, message))
    return out


def skipped(source: Source) -> list:
    message = "a skipped test: the human decides that, in the plan"
    out = _calls(source, {"pytest.skip", "pytest.importorskip"}, message)
    for node in source.nodes(ast.Attribute):
        if dotted(node) in ("pytest.mark.skip", "pytest.mark.skipif"):
            out.append(_at(node, message))
    out += [_at(node, message) for node in source.nodes(ast.Call)
            if dotted(node.func) == "pytest.mark.xfail" and isinstance(_keyword(node, "run"), ast.Constant)
            and not _is_true(_keyword(node, "run"))]
    return out


def debug(source: Source) -> list:
    return (_calls(source, {"breakpoint", "print", "pdb.set_trace"}, "a debug statement")
            + _calls(source, {"pause"}, "a debug statement", last_only=True))


def forced(source: Source) -> list:
    return [_at(node, "`force=True` acts on an element a human could not use")
            for node in source.nodes(ast.Call) if _is_true(_keyword(node, "force"))]


def expected_failure(source: Source, ticket: re.Pattern) -> list:
    out = _calls(source, {"pytest.xfail"}, "`pytest.xfail()` ends the test before it asserts: use the marker")
    used = {id(node.func) for node in source.nodes(ast.Call)}
    out += [_at(node, "an expected failure that names no ticket") for node in source.nodes(ast.Attribute)
            if dotted(node) == "pytest.mark.xfail" and id(node) not in used]
    for node in source.nodes(ast.Call):
        if dotted(node.func) != "pytest.mark.xfail":
            continue
        if not ticket.search(_text(_keyword(node, "reason")) or ""):
            out.append(_at(node, "an expected failure that names no ticket"))
        if not _is_true(_keyword(node, "strict")) or dotted(_keyword(node, "raises")) != "AssertionError":
            out.append(_at(node, "an expected failure needs strict=True and raises=AssertionError"))
    return out


def test_functions(tree: ast.Module) -> list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    """(name as pytest selects it, function) for the tests of a module and of its `Test…` classes."""
    out = []
    for node in tree.body:
        inside = [(f"{node.name}::", child) for child in node.body] if isinstance(node, ast.ClassDef) \
            and node.name.startswith("Test") else [("", node)]
        out += [(prefix + child.name, child) for prefix, child in inside
                if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef) and child.name.startswith("test")]
    return out


def assertion_statements(function: ast.AST) -> list[ast.stmt]:
    """The `assert` statements and `expect(…).matcher()` calls of a function, in order."""
    out = [node for node in ast.walk(function)
           if isinstance(node, ast.Assert)
           or (isinstance(node, ast.Expr) and isinstance(node.value, ast.Await | ast.Call)
               and dotted(getattr(node.value, "value", node.value)).startswith("expect."))]
    return sorted(out, key=lambda node: (node.lineno, node.col_offset))


def no_assertion(source: Source) -> list:
    if not source.is_test_file:
        return []
    return [_at(function, "a test with no assertion") for _, function in test_functions(source.tree)
            if not assertion_statements(function)]


def not_awaited(source: Source) -> list:
    """The synchronous API has nothing to await; its silent mistake is an `expect` whose matcher is not called."""
    out = []
    for node in source.nodes(ast.Expr):
        value = node.value.value if isinstance(node.value, ast.Await) else node.value
        inner = value
        while isinstance(inner, ast.Attribute):
            inner = inner.value
        if isinstance(inner, ast.Call) and dotted(inner.func) == "expect":
            out.append(_at(node, "an `expect` with no matcher call checks nothing"))
    return out


def page_assert(source: Source) -> list:
    if "pages" not in PurePosixPath(source.path).parts:
        return []
    message = "a page object does not assert: the test does"
    return _calls(source, {"expect"}, message) + [_at(node, message) for node in source.nodes(ast.Assert)]


@dataclass(frozen=True)
class Rule:
    name: str
    summary: str
    find: object
    optional: bool = False


FINDERS = {"fixed-wait": fixed_wait, "xpath": xpath, "css-chain": css_chain, "hardcoded-url": hardcoded_url,
           "secret": secret, "loose-schema": loose_schema, "skipped": skipped, "debug": debug, "forced": forced,
           "expected-failure": expected_failure, "no-assertion": no_assertion, "not-awaited": not_awaited,
           "page-assert": page_assert}
# `focused` and `fixtures-import` have no Python form: pytest has no `only`, and conftest.py needs no import
RULES = tuple(Rule(rule.name, rule.summary, FINDERS[rule.name], rule.optional)
              for rule in _tsrules.RULES if rule.name in FINDERS)


def check(text: str, path: str, names: set[str], ticket: re.Pattern) -> list[tuple[str, int, int, str]]:
    """Findings of the rules in ``names`` for one file, ordered by line. A file that does not parse is one finding."""
    try:
        source = Source(path, ast.parse(text))
    except (SyntaxError, ValueError) as error:
        line = getattr(error, "lineno", None) or 1
        return [("syntax", line, line, "the file does not parse")]
    out = set()
    for rule in RULES:
        if rule.name not in names:
            continue
        found = rule.find(source, ticket) if rule.find is expected_failure else rule.find(source)
        out |= {(rule.name, first, last, message) for first, last, message in found}
    return sorted(out, key=lambda item: (item[1], item[0]))
