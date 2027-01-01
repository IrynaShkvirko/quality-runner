#!/usr/bin/env python3
"""Phase 2 decision list: every 🔴 item carries a predecessor ("legacy") line AND a disposition.

Before escalating a red item to the owner, it must have been checked against the previous implementation, and
the check must end in a CONCLUSION (a disposition), not a reference next to the question. Both halves used to be
caught only by a human, so a machine checks them.

In a feature note that has a `**🔴 …:**` escalation block, every numbered item (`N. **…`) up to the end of the
block must contain:
  * a line starting with `*Legacy says:` OR `*Legacy silent:`;
  * the word `Disposition` (the conclusion of the check, not the bare fact).

Second layer - the CONTENT of the line (notes created on/after `guards.decision_list_content_since`):
  * `*Legacy says:*` cites predecessor code - a backticked `path:line` or `file.ext`; for a non-mobile note at
    least one citation must lie outside `guards.decision_list_non_oracle_paths` (a migrated copy is not an oracle);
  * `*Legacy silent:*` is either `no-legacy` (the feature is new), or a NAMED query - ``query: `a|b` in `dir` `` -
    or a citation of what the predecessor has instead. "None found" is a fact about a query; the human must see
    which vocabulary was searched. The quality of the query is not judged, only that it is visible.

Deliberately narrow (a noisy gate gets switched off): notes without a 🔴 block are skipped; notes created before
`guards.decision_list_since` are skipped; only presence of lines is checked, not their quality.

  check-decision-list.py [--path DIR] [--all-dates]

  --path DIR     check the notes under DIR instead of the notes directory of `qa.feature_notes` (fixtures)
  --all-dates    switch both date ratchets off (calibration on historical notes)
"""
from __future__ import annotations

import re
from pathlib import Path

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config

# Note tokens.
LEGACY_SAYS = ("*Legacy says:",)
LEGACY_SILENT = ("*Legacy silent:",)
DISPOSITION = ("Disposition",)
CREATED = re.compile(r"^>\s*Created:\s*(\d{4}-\d{2}-\d{2})", re.M)
# Code citation: backticked path:line or a file with a code extension.
CITE = re.compile(r"`([^`\n]*(?:\.(?:jsx?|tsx?|sql|py|rb|go|graphql|ya?ml|json)\b|:\d+)[^`\n]*)`")
# Named query: "query / pattern / searched / grep" + backticks, or backticked alternatives `a|b`.
QUERY = re.compile(r"(?:quer\w*|pattern\w*|search\w*|grep\w*)"
                   r"[^`\n]{0,60}`[^`\n]+`|`[^`\n]*\|[^`\n]*`", re.I)
RED_START = re.compile(r"^\*\*🔴[^\n]*$", re.M)
# The block ends at the next block marker OR a `##`/`###` heading.
NEXT_BLOCK = re.compile(r"^(?:\*\*(?:🟢|🧪|✅|📋|📚)|#{2,3}\s)", re.M)
# 🔴 in a form this check does not parse is "not checked", not "clean".
OTHER_RED = re.compile(r"^(?:#{2,4}[^\n]*🔴|🔴[^\n]*(?:Escalat|PM))", re.M)
ITEM = re.compile(r"^\d+\.\s+\*\*", re.M)


def has_any(text: str, forms: tuple[str, ...]) -> bool:
    return any(form in text for form in forms)


def date_cfg(cfg, key: str) -> str:
    return cfg.date_floor(key)


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("check-decision-list.py", __doc__)
    parser.add_argument("--path", metavar="DIR", help="check notes under DIR (calibration on fixtures)")
    parser.add_argument("--all-dates", action="store_true", help="switch both date ratchets off")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)

    since = date_cfg(cfg, "guards.decision_list_since")
    since_content = date_cfg(cfg, "guards.decision_list_content_since")
    if args.all_dates:
        since = since_content = "0000-00-00"
    non_oracle = cfg.get("guards.decision_list_non_oracle_paths") or []
    mobile_sub = cfg.get("qa.mobile_notes_subdir") or "mobile"

    notes = Path(args.path).resolve() if args.path else cfg.base_dir("qa.feature_notes")
    if not notes.is_dir():
        raise _common.InputError(f"notes directory {notes} does not exist "
                                 f"({'--path' if args.path else 'qa.feature_notes'})")

    problems, unparsed, checked = [], [], 0
    for note_file in sorted(notes.rglob("*.md")):
        if note_file.name.startswith("_"):
            continue
        text = note_file.read_text(encoding="utf-8", errors="replace")
        rel = str(note_file.relative_to(notes))
        match = CREATED.search(text)
        if not match or match.group(1) < since:
            continue
        content = match.group(1) >= since_content
        red_start = RED_START.search(text)
        if not red_start:
            if OTHER_RED.search(text):
                unparsed.append(rel)
            continue
        tail = text[red_start.end():]
        next_block = NEXT_BLOCK.search(tail)
        block = tail[: next_block.start()] if next_block else tail
        checked += 1
        is_mobile = f"/{mobile_sub}/" in "/" + rel
        starts = [i.start() for i in ITEM.finditer(block)] + [len(block)]
        for start, end in zip(starts, starts[1:], strict=False):
            chunk = block[start:end]
            title = chunk.strip().split("\n", 1)[0][:70]
            says, silent = has_any(chunk, LEGACY_SAYS), has_any(chunk, LEGACY_SILENT)
            if not (says or silent):
                problems.append(f"{rel}: 🔴 item without a legacy line -> {title}")
            elif not has_any(chunk, DISPOSITION):
                problems.append(f"{rel}: 🔴 item without a disposition -> {title}")
            elif content and says:
                cites = CITE.findall(chunk)
                if not cites:
                    problems.append(f"{rel}: 'legacy says' without a citation of predecessor code -> {title}")
                elif non_oracle and not is_mobile and all(any(source in cite for source in non_oracle) for cite in cites):
                    problems.append(f"{rel}: 'legacy says' cites only non-oracle paths "
                                    f"({', '.join(non_oracle)}) -> {title}")
            elif content and silent and "no-legacy" not in chunk and not QUERY.search(chunk) and not CITE.search(chunk):
                problems.append(f"{rel}: 'legacy silent' without a named query -> {title}")

    if unparsed:     # visible, not blocking
        _common.info(f"⚠️ decision list: 🔴 in a form this check does not parse - {len(unparsed)} note(s) NOT checked "
                     f"(canonical: `**🔴 …:**` + items `1. **…**`): " + ", ".join(unparsed))
    _common.info(f"decision list: notes checked {checked} · problems {len(problems)} "
                 f"(🔴 blocks of notes created from {since}; legacy-line content from {since_content})")
    return _common.verdict("check-decision-list", problems, notes_checked=checked, not_parsed=unparsed)


if __name__ == "__main__":
    _common.run(main)
