"""Static rules for generated Playwright tests in TypeScript (skills/automate/references/test-rules.md).

The source is masked first (comments and the insides of strings and regular expressions blanked, offsets kept), so
a rule never fires on a comment or on words in a string. A finding is ``(start, end, message)``: offsets of the code
it is about. A message never repeats a value from the file.

  RULES                          the rules; `optional` ones assume the layout of a new `e2e/` folder
  check(text, path, on) -> [(rule, first line, last line, message)]
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath

SUFFIXES = (".ts", ".tsx", ".mts", ".cts", ".js", ".mjs", ".cjs")
REGEX_AFTER = "(,=:[!&|?{};+-*%<>~^"


@dataclass
class Source:
    path: str
    text: str
    code: str                                  # the text with comments and literal contents blanked
    strings: list[tuple[int, int, str]]        # (start, end, contents) of every string and template piece

    @property
    def is_spec(self) -> bool:
        return bool(re.search(r"\.(spec|test)\.[cm]?[jt]sx?$", self.path))

    def string_at(self, position: int) -> tuple[int, int, str] | None:
        """The string literal that begins at the first non-space character from ``position``."""
        while position < len(self.code) and self.code[position].isspace():
            position += 1
        return next((item for item in self.strings if item[0] == position), None)

    def closing(self, opening: int) -> int:
        """Offset of the bracket that closes the one at ``opening`` (the end of the text when there is none)."""
        depth = 0
        for index in range(opening, len(self.code)):
            if self.code[index] in "([{":
                depth += 1
            elif self.code[index] in ")]}":
                depth -= 1
                if not depth:
                    return index
        return len(self.code) - 1

    def direct_strings(self, opening: int) -> list[str]:
        """The string literals that are arguments of the call opened at ``opening``, not nested deeper."""
        closing, depth, found = self.closing(opening), 0, []
        starts = {start: value for start, _, value in self.strings}
        for index in range(opening, closing + 1):
            if self.code[index] in "([{":
                depth += 1
            elif self.code[index] in ")]}":
                depth -= 1
            elif depth == 1 and index in starts:
                found.append(starts[index])
        return found


def read(text: str, path: str) -> Source:
    """Mask comments, strings, template literals and regular expressions."""
    code = list(text)
    strings: list[tuple[int, int, str]] = []
    templates: list[int] = []                  # brace depth inside each open `${`
    index, length = 0, len(text)

    def blank(start: int, end: int) -> None:
        for position in range(start, min(end, length)):
            if code[position] != "\n":
                code[position] = " "

    def template(start: int) -> int:
        """Read a template piece after the ` or } at ``start``; return where code resumes."""
        position = start + 1
        while position < length and text[position] != "`" and text[position:position + 2] != "${":
            position += 2 if text[position] == "\\" else 1
        strings.append((start, position + 1, text[start + 1:position]))
        blank(start + 1, position)
        if text[position:position + 2] == "${":
            templates.append(0)
            return position + 2
        return position + 1

    while index < length:
        char, pair = text[index], text[index:index + 2]
        if pair == "//":
            end = text.find("\n", index)
            end = length if end < 0 else end
            blank(index, end)
            index = end
        elif pair == "/*":
            end = text.find("*/", index + 2)
            end = length if end < 0 else end + 2
            blank(index, end)
            index = end
        elif char in "'\"":
            end = index + 1
            while end < length and text[end] not in (char, "\n"):
                end += 2 if text[end] == "\\" else 1
            strings.append((index, end + 1, text[index + 1:end]))
            blank(index + 1, end)
            index = end + 1
        elif char == "`":
            index = template(index)
        elif char == "}" and templates and not templates[-1]:
            templates.pop()
            index = template(index)
        elif char == "/" and _starts_regex("".join(code[max(0, index - 40):index])):
            end, in_class = index + 1, False
            while end < length and text[end] != "\n" and (in_class or text[end] != "/"):
                in_class = text[end] == "[" or (in_class and text[end] != "]")
                end += 2 if text[end] == "\\" else 1
            blank(index + 1, end)
            index = end + 1
        else:
            if templates and char in "{}":
                templates[-1] += 1 if char == "{" else -1
            index += 1
    return Source(path, text, "".join(code), strings)


def _starts_regex(before: str) -> bool:
    before = before.rstrip()
    return not before or before[-1] in REGEX_AFTER or bool(re.search(r"\b(return|typeof|case)$", before))


# -- the rules ---------------------------------------------------------------------------------------------------

def _matches(source: Source, pattern: str, message: str) -> list:
    return [(match.start(), match.end(), message) for match in re.finditer(pattern, source.code)]


def fixed_wait(source: Source) -> list:
    return _matches(source, r"\bwaitForTimeout\s*\(|\bsetTimeout\s*\(|\bsleep\s*\(",
                    "a fixed wait: wait for an element, a response or a state")


SELECTOR_CALL = re.compile(r"(?:\b(?:locator|frameLocator|waitForSelector)|\.\$\$?)\s*\(")


def _selectors(source: Source):
    for match in SELECTOR_CALL.finditer(source.code):
        literal = source.string_at(match.end())
        if literal:
            yield match.start(), literal[1], literal[2].strip()


def _is_xpath(selector: str) -> bool:
    return selector.startswith(("xpath=", "//", "(//", ".."))


def xpath(source: Source) -> list:
    return [(start, end, "an XPath selector: use a role, label or test id")
            for start, end, selector in _selectors(source) if _is_xpath(selector)]


def is_css_chain(selector: str) -> bool:
    bare = re.sub(r"""\[[^\]]*\]|\([^)]*\)|"[^"]*"|'[^']*'""", "", selector.removeprefix("css="))
    return not _is_xpath(selector) and not selector.startswith("text=") and \
        bool(re.search(r":nth-(child|of-type)|[>+~]|[\w\]\)*-]\s+[.#\[\w*:]", bare))


def css_chain(source: Source) -> list:
    return [(start, end, "a CSS chain through the layout: use a role, label or test id")
            for start, end, selector in _selectors(source) if is_css_chain(selector)]


ALLOWED_URL = re.compile(r"^(https?|wss?)://([\w-]+\.)*(example\.(com|org|net)|[\w-]+\.invalid|www\.w3\.org)([:/?#]|$)")


def hardcoded_url(source: Source) -> list:
    return [(start, end, "an address in the code: read it from a variable, use a path")
            for start, end, value in source.strings
            if any(not ALLOWED_URL.match(found) for found in re.findall(r"\b(?:https?|wss?)://[^\s\"'`]+", value))]


SECRET_NAME = r"(?:password|passwd|secret|token|api[_-]?key)"
SECRET_SET = re.compile(rf"(?i)\b\w*{SECRET_NAME}\b['\"]?\s*(?::\s*string\s*)?(?::|=(?!=))\s*(?=['\"`])")
FILL = re.compile(r"\.(?:fill|type|pressSequentially)\s*\(")


# what is stored under such a name but is no secret: a message or a field label, a route or a selector that names the
# thing, an element name, the bare label or storage key
NOT_A_SECRET = re.compile(r"""[A-Z][a-z']*(?:[ -][A-Za-z']+)+[.!?:]?
    |[/#.](?:[a-z]+[-/_])*(?:password|passwd|secret|token|api-?key)(?:[-/_][a-z]+)*
    |[a-z]+(?:-[a-z]+)*-(?:input|field|button|error|label|link)
    |Password|Token|Secret|API\ key|token""", re.X)


def secret(source: Source) -> list:
    message = "a password, token or key in the code: read it from a variable by name"
    out = []
    # a quoted property name is blanked in the masked code, so the names are matched in the text
    for match in SECRET_SET.finditer(source.text):
        literal = source.string_at(match.end())
        if literal and literal[2] and not NOT_A_SECRET.fullmatch(literal[2]) \
                and "${" not in source.text[literal[0]:literal[1] + 1]:
            out.append((match.start(), literal[1], message))
    for match in FILL.finditer(source.code):
        literal = source.string_at(match.end())
        line = source.text[source.text.rfind("\n", 0, match.start()) + 1:match.start()]
        if literal and literal[2] and re.search(rf"(?i){SECRET_NAME}", line):
            out.append((match.start(), literal[1], message))
    out += [(start, end, message) for start, end, value in source.strings
            if re.search(r"\bBearer\s+[A-Za-z0-9._-]{16,}", value)]
    return out


def loose_schema(source: Source) -> list:
    message = "a schema that lets unknown fields through: use z.strictObject"
    out = _matches(source, r"\bz\s*\.\s*looseObject\s*\(|\.\s*(passthrough|loose)\s*\(\s*\)|\bz\s*\.\s*any\s*\(", message)
    for match in re.finditer(r"\bz\s*\.\s*object\s*\(", source.code):
        closing = source.closing(match.end() - 1)
        if not re.match(r"\s*\.\s*strict\s*\(", source.code[closing + 1:]):
            out.append((match.start(), closing, message))
    return out


def focused(source: Source) -> list:
    return _matches(source, r"\b(test|it|describe)(\s*\.\s*(serial|parallel|describe))*\s*\.\s*only\s*\(",
                    "`only` runs this test alone and hides the others")


def skipped(source: Source) -> list:
    return _matches(source, r"\b(test|it|describe)(\s*\.\s*(serial|parallel|describe))*\s*\.\s*(skip|fixme)\s*\(",
                    "a skipped test: the human decides that, in the plan")


def debug(source: Source) -> list:
    return _matches(source, r"\bpage\s*\.\s*pause\s*\(|\bdebugger\b|\bconsole\s*\.\s*(log|debug|dir|trace)\s*\(",
                    "a debug statement")


def forced(source: Source) -> list:
    return _matches(source, r"\bforce\s*:\s*true\b", "`force: true` acts on an element a human could not use")


def expected_failure(source: Source, ticket: re.Pattern) -> list:
    out = []
    for match in re.finditer(r"\btest\s*\.\s*fail(\s*\.\s*only)?\s*\(", source.code):
        opening = match.end() - 1
        if not any(ticket.search(value) for value in source.direct_strings(opening)):
            out.append((match.start(), source.closing(opening), "an expected failure that names no ticket"))
    return out


TEST_CALL = re.compile(r"(?<![\w.])(?:test|it)(\s*\.\s*(fail|only))?\s*\(")


def no_assertion(source: Source) -> list:
    out = []
    for match in TEST_CALL.finditer(source.code) if source.is_spec else []:
        opening = match.end() - 1
        closing = source.closing(opening)
        inside = source.code[opening:closing]
        if source.string_at(opening + 1) and "=>" in inside and not re.search(r"\bexpect\w*\b", inside):
            out.append((match.start(), closing, "a test with no assertion"))
    return out


WEB_FIRST = re.compile(r"(?<![\w.])expect(\s*\.\s*soft)?\s*\(")
RETRYING = re.compile(r"(\s*\.\s*not)?\s*\.\s*(toBe(Visible|Hidden|Enabled|Disabled|Checked|Focused|Editable|Empty|Attached"
                      r"|InViewport)|toHave(Text|Count|Value|URL|Title|Attribute|Class|CSS|Id|JSProperty)|toContainText)\b")


def not_awaited(source: Source) -> list:
    message = "a retrying assertion without `await` does not fail the test"
    out = _matches(source, r"(?<!await )(?<![\w.])expect\s*\.\s*poll\s*\(", message)
    for match in WEB_FIRST.finditer(source.code):
        before = source.code[:match.start()]
        if RETRYING.match(source.code, source.closing(match.end() - 1) + 1) and \
                not re.search(r"(\bawait|\breturn|=>|[\[,(])\s*$", before):
            out.append((match.start(), match.end(), message))
    return out


def fixtures_import(source: Source) -> list:
    if not source.is_spec:
        return []
    return [(match.start(), literal[1], "a spec imports `test` and `expect` from the fixtures file")
            for match in re.finditer(r"\bfrom\s+", source.code)
            if (literal := source.string_at(match.end())) and literal[2] == "@playwright/test"
            and re.search(r"import\s*\{[^}]*\b(test|expect)\b[^}]*\}\s*$", source.code[:match.start()])]


def page_assert(source: Source) -> list:
    if "pages" not in PurePosixPath(source.path).parts:
        return []
    return _matches(source, r"\bexpect\s*[.(]", "a page object does not assert: the spec does")


@dataclass(frozen=True)
class Rule:
    name: str
    summary: str
    find: object
    optional: bool = False


RULES = (
    Rule("fixed-wait", "no fixed waits", fixed_wait),
    Rule("xpath", "no XPath selectors", xpath),
    Rule("css-chain", "no CSS chains through the layout", css_chain),
    Rule("hardcoded-url", "no addresses in the code", hardcoded_url),
    Rule("secret", "no passwords, tokens or keys in the code", secret),
    Rule("loose-schema", "schemas refuse unknown fields", loose_schema),
    Rule("focused", "no `only`", focused),
    Rule("skipped", "no skipped tests", skipped),
    Rule("debug", "no debug statements", debug),
    Rule("forced", "no forced actions", forced),
    Rule("expected-failure", "an expected failure names its ticket", expected_failure),
    Rule("no-assertion", "every test asserts", no_assertion),
    Rule("not-awaited", "retrying assertions are awaited", not_awaited),
    Rule("fixtures-import", "specs import test and expect from fixtures", fixtures_import, optional=True),
    Rule("page-assert", "page objects do not assert", page_assert, optional=True),
)


def check(text: str, path: str, names: set[str], ticket: re.Pattern) -> list[tuple[str, int, int, str]]:
    """Findings of the rules in ``names`` for one file, ordered by line."""
    source = read(text, path)
    out = set()
    for rule in RULES:
        if rule.name not in names:
            continue
        found = rule.find(source, ticket) if rule.find is expected_failure else rule.find(source)
        out |= {(rule.name, text.count("\n", 0, start) + 1, text.count("\n", 0, end) + 1, message)
                for start, end, message in found}
    return sorted(out, key=lambda item: (item[1], item[0]))
