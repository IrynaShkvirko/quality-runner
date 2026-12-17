"""Markdown the run's files are written in: `## ` sections and pipe tables.

  sections(text)       {"Name": body} for every `## Name` heading, body up to the next `## ` heading
  section(text, name)  the body of one `## name` section ("" when missing)
  cells(line)          the stripped cells of one row;  is_row(line)  a table row that is not a separator
  table_rows(body)     the rows of the pipe tables in body, cells stripped, the header row and separator rows dropped

Only the forms the package's own templates use: one table per section, no escaped `|` inside a cell.
"""
from __future__ import annotations

import re

SECTION = re.compile(r"^## (.+?)\s*$", re.M)
SEPARATOR = re.compile(r"\|[\s:|-]+\|")


def sections(text: str) -> dict[str, str]:
    out, heads = {}, list(SECTION.finditer(text))
    for i, head in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        out[head.group(1).strip()] = text[head.end():end]
    return out


def section(text: str, name: str) -> str:
    return sections(text).get(name, "")


def cells(line: str) -> list[str]:
    """The stripped cells of one table row (`| a | b |` -> ["a", "b"])."""
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def is_row(line: str) -> bool:
    """A table row that is not a separator (`|---|:-:|`)."""
    text = line.strip()
    return text.startswith("|") and not SEPARATOR.fullmatch(text)


def table_rows(body: str) -> list[list[str]]:
    rows = [cells(line) for line in body.splitlines() if is_row(line)]
    return rows[1:] if rows else []
