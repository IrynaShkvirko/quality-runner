"""The new tests of a TypeScript spec, and copies of it with one assertion made impossible.

A test that still passes with an impossible assertion never runs that assertion.

  tests(text, path) -> [Test(line, end, expected_failure, assertions=[(line, broken text)])]
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import _tsrules

ASSERT = re.compile(r"(?<![\w.])expect(\s*\.\s*(soft|poll))?\s*\(")
MATCHER = re.compile(r"(\s*\.\s*(not|resolves|rejects))*\s*\.\s*\w+\s*\(")
IMPOSSIBLE = ".toBe('qr-red-check')"


@dataclass
class Test:
    line: int
    end: int
    expected_failure: bool
    assertions: list[tuple[int, str]] = field(default_factory=list)
    name: str = ""                               # how pytest selects it; not used for TypeScript


def tests(text: str, path: str) -> list[Test]:
    source = _tsrules.read(text, path)

    def line_of(position: int) -> int:
        return text.count("\n", 0, position) + 1

    out = []
    for match in _tsrules.TEST_CALL.finditer(source.code):
        opening = match.end() - 1
        closing = source.closing(opening)
        inside = source.code[opening:closing]
        if "=>" not in inside and "function" not in inside:
            continue
        expected = match.group(2) == "fail" or bool(re.search(r"\btest\s*\.\s*fail\s*\(", inside))
        found = Test(line_of(match.start()), line_of(closing), expected)
        for assertion in ASSERT.finditer(source.code, opening, closing):
            subject_end = source.closing(assertion.end() - 1)
            matcher = MATCHER.match(source.code, subject_end + 1)
            if not matcher:
                continue
            after = source.closing(matcher.end() - 1) + 1
            replaced = IMPOSSIBLE + "\n" * text.count("\n", subject_end + 1, after)      # the line numbers stay
            found.assertions.append((line_of(assertion.start()), text[:subject_end + 1] + replaced + text[after:]))
        out.append(found)
    return out
