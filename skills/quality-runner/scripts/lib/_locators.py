"""The locators explored in the live app, one file per screen (``automation.locators``), against the plan's screens.

The form of a file is in ``skills/automate/references/explore.md``. The text comes from the product's pages, so it is
checked by the injection detector first and no value from it is repeated in a message.
"""
from __future__ import annotations

import re
from pathlib import Path

import _injection
import _md

COLUMNS = ["Element", "Kind", "Value", "Matches", "Found in"]
KINDS = ("role", "label", "placeholder", "text", "test-id")
EMPTY = ("", "—", "-")
EACH = "each "
WITHIN = " within "
QUARANTINED = re.compile(r"^> \[QUARANTINED ", re.M)


def file_of(cfg, feature: str, screen: str) -> Path:
    return cfg.path("automation.locators", feature=feature, screen=screen)


def _file_problems(cfg, path: Path, screen: dict) -> tuple[list[str], list[str]]:
    """(problems, elements with no usable locator) of one screen's file."""
    name, shown = screen["screen"], cfg.rel(path)
    if not path.is_file():
        return [f"{name}: not explored, there is no {shown}"], []
    text = path.read_text(encoding="utf-8", errors="replace")
    if QUARANTINED.search(text):
        return [f"{name}: part of {shown} is quarantined: the human decides, or the screen is explored again"], []
    if _injection.find(text, [str(item) for item in (cfg.get("security.injection_allow") or [])]):
        return [f"{name}: {shown} has text the detector flags: run check-injection.py scan on it first"], []
    rows: dict[str, list[list[str]]] = {}
    for row in _md.table_rows(_md.section(text, "Locators")):
        rows.setdefault(row[0].strip("`"), []).append([cell.strip("`") for cell in row])
    problems, missing = [], []
    for element in screen["elements"]:
        found = rows.get(element, [])
        if len(found) != 1 or len(found[0]) != len(COLUMNS):
            problems.append(f"{name}: `{element}` needs exactly one row of {len(COLUMNS)} cells in {shown}")
            continue
        _, kind, value, matches, source = found[0]
        if kind == "none":
            missing.append(element)
        elif kind not in KINDS:
            problems.append(f"{name}: `{element}` has a kind other than {', '.join(KINDS)} or none")
        elif value in EMPTY:
            problems.append(f"{name}: `{element}` has no locator value")
        elif not element.startswith(EACH) and matches != "1":
            problems.append(f"{name}: the locator of `{element}` does not match exactly one element")
        elif element.startswith(EACH) and not (matches.isdigit() and int(matches)):
            problems.append(f"{name}: the locator of `{element}` matches nothing")
        # a test id names what repeats by itself; a role or a text such as `row` needs the element that holds them
        elif element.startswith(EACH) and not (kind == "test-id" and WITHIN not in value) \
                and value.rpartition(WITHIN)[2] not in rows.keys() - {element}:
            problems.append(f"{name}: the value of `{element}` ends in `within` and another element of the file")
        elif source != "live" and not cfg.abs(source).is_file():
            problems.append(f"{name}: `{element}` is found neither `live` nor in an existing evidence file")
    return problems, missing


def check(cfg, feature: str, screens: list[dict]) -> tuple[list[str], list[dict]]:
    """(violations, requests to the developers) for the UI screens of a plan."""
    problems: list[str] = []
    requests: list[dict] = []
    for screen in screens:
        if screen["screen"] == "api":
            continue
        found, missing = _file_problems(cfg, file_of(cfg, feature, screen["screen"]), screen)
        problems += found
        for element in missing:
            requests.append({"screen": screen["screen"], "element": element, "cases": screen["cases"]})
            problems.append(f"{screen['screen']}: `{element}` has no role, label or test id: ask the developers for one, "
                            f"or leave out the cases that use it (of {', '.join(screen['cases'])})")
    return problems, requests
