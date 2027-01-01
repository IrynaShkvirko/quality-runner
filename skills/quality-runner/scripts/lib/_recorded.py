"""Rule `unrecorded-locator`: a locator written with a fixed name or test id is in one of the feature's locator files,
or a test case names it (what a filed bug keeps from appearing). A name built from variables is not checked: only the
fixed start of a test id is.

  problems(cfg, feature, plan, targets) -> violations      targets: (name, file, the lines to report; None means all)

A message never repeats a value from a file.
"""
from __future__ import annotations

import ast
import glob
import re
from pathlib import Path

import _locators
import _md
import _tsrules

RULE = "unrecorded-locator"
KINDS = {"role": "role", "label": "label", "placeholder": "placeholder", "text": "text", "testid": "test-id",
         "title": "title", "alttext": "alt text"}
ROLE_VALUE = re.compile(r'(?P<role>[\w-]+)(?:\s+"(?P<name>.*)")?')
TS_CALL = re.compile(r"\bgetBy(Role|Label|Placeholder|Text|TestId|Title|AltText)\s*\(")
TS_NAME = re.compile(r"\bname\s*:")


def _recorded(cfg, feature: str) -> set[tuple[str, str, str]]:
    """(kind, role or "", name) of every row of the feature's locator files."""
    pattern = str(_locators.file_of(cfg, feature, "\0")).split("\0")
    found = set()
    for path in glob.glob("*".join(glob.escape(part) for part in pattern)):
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        for row in _md.table_rows(_md.section(text, "Locators")):
            cells = [cell.strip("`") for cell in row]
            if len(cells) != len(_locators.COLUMNS):
                continue
            kind, value = cells[1], cells[2].rpartition(_locators.WITHIN)[0] or cells[2]
            if kind == "role":
                match = ROLE_VALUE.fullmatch(value)
                if match:
                    found.add((kind, match.group("role"), (match.group("name") or "").casefold()))
            else:
                found.add((kind, "", value.strip('"').casefold()))
    return found


def _python(text: str) -> list[tuple]:
    """(first line, last line, kind, role, value, whole) of each locator call with a fixed value or a fixed start."""
    try:
        tree = ast.parse(text)
    except SyntaxError:                              # the parse rule names it
        return []
    out = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.args
                and node.func.attr.startswith("get_by_")):
            continue
        kind = KINDS.get(node.func.attr.removeprefix("get_by_").replace("_", ""))
        value, role = node.args[0], ""
        if kind == "role":
            if not (isinstance(value, ast.Constant) and isinstance(value.value, str)):
                continue
            role = value.value
            value = next((word.value for word in node.keywords if word.arg == "name"), None)
        whole = isinstance(value, ast.Constant)
        if isinstance(value, ast.JoinedStr) and value.values:
            value = value.values[0]
        if kind and isinstance(value, ast.Constant) and isinstance(value.value, str):
            out.append((node.lineno, node.end_lineno, kind, role, value.value, whole))
    return out


def _literal(source: _tsrules.Source, position: int) -> tuple[str, bool] | None:
    """(contents, whether it is the whole argument) of the string that begins at ``position``."""
    item = source.string_at(position)
    if not item:
        return None
    end = item[1]
    after = source.code[end:].lstrip()[:1]
    whole = source.text[end - 1:end] != "$" and after in (",", ")", "}")
    return re.sub(r"\\(.)", r"\1", item[2]), whole


def _typescript(text: str, path: str) -> list[tuple]:
    source = _tsrules.read(text, path)
    out = []
    for match in TS_CALL.finditer(source.code):
        opening = match.end() - 1
        closing = source.closing(opening)
        kind, role = KINDS[match.group(1).lower()], ""
        found = _literal(source, opening + 1)
        if kind == "role":
            if not found or not found[1]:
                continue
            role = found[0]
            named = TS_NAME.search(source.code, opening, closing)
            found = _literal(source, named.end()) if named else None
        if found:
            first, last = (text.count("\n", 0, offset) + 1 for offset in (match.start(), closing))
            out.append((first, last, kind, role, *found))
    return out


def _known(recorded: set, cases: str, kind: str, role: str, value: str, whole: bool) -> bool:
    value = value.casefold()
    if not whole:                                    # only a test id is stable enough to be checked by its start
        return kind != "test-id" or not value or any(row[0] == kind and row[2].startswith(value) for row in recorded)
    if (kind, role, value) in recorded:
        return True
    return kind != "test-id" and bool(value) and bool(re.search(rf"(?<!\w){re.escape(value)}(?!\w)", cases))


def problems(cfg, feature: str, plan, targets: list[tuple[str, Path, set[int] | None]]) -> list[str]:
    recorded = _recorded(cfg, feature)
    cases = "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in plan.files).casefold()
    out = []
    for name, path, lines in targets:
        if path.suffix not in (".py", *_tsrules.SUFFIXES) or {"node_modules", ".venv", "venv"} & set(Path(name).parts):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for first, last, kind, role, value, whole in (_python(text) if path.suffix == ".py"
                                                      else _typescript(text, str(path))):
            if lines is not None and not lines.intersection(range(first, last + 1)):
                continue
            if not _known(recorded, cases, kind, role, value, whole):
                out.append(f"{name}:{first}: {RULE}: this {kind} locator is in no locator file of the feature and no "
                           "test case names it: use the recorded one, or report the element as missing")
    return out
