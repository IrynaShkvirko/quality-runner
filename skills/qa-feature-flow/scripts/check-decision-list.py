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
import sys
from pathlib import Path

import _common
import _config

# Each token: canonical English first; the second form is the Ukrainian wording of older notes (COMPAT).
LEGACY_SAYS = ("*Legacy says:", "*Легасі каже:")           # COMPAT: Ukrainian
LEGACY_SILENT = ("*Legacy silent:", "*Легасі німе:")       # COMPAT: Ukrainian
DISPOSITION = ("Disposition", "Диспозиція")                # COMPAT: Ukrainian
CREATED = re.compile(r"^>\s*(?:Created|Створено):\s*(\d{4}-\d{2}-\d{2})", re.M)   # COMPAT: Створено
# Code citation: backticked path:line or a file with a code extension.
CITE = re.compile(r"`([^`\n]*(?:\.(?:jsx?|tsx?|sql|py|rb|go|graphql|ya?ml|json)\b|:\d+)[^`\n]*)`")
# Named query: "query / pattern / searched / grep" + backticks, or backticked alternatives `a|b`.
QUERY = re.compile(r"(?:quer\w*|pattern\w*|search\w*|grep\w*|запит\w*|патерн\w*|шукал\w*|пошук\w*|греп\w*)"
                   r"[^`\n]{0,60}`[^`\n]+`|`[^`\n]*\|[^`\n]*`", re.I)      # Ukrainian words = COMPAT
RED_START = re.compile(r"^\*\*🔴[^\n]*$", re.M)
# The block ends at the next block marker OR a `##`/`###` heading.
NEXT_BLOCK = re.compile(r"^(?:\*\*(?:🟢|🧪|✅|📋)|#{2,3}\s)", re.M)
# 🔴 in a form this check does not parse is "not checked", not "clean".
OTHER_RED = re.compile(r"^(?:#{2,4}[^\n]*🔴|🔴[^\n]*(?:Escalat|PM|Ескалац))", re.M)   # Ескалац = COMPAT
ITEM = re.compile(r"^\d+\.\s+\*\*", re.M)


def has_any(text: str, forms: tuple[str, ...]) -> bool:
    return any(f in text for f in forms)


def date_cfg(cfg, key: str) -> str:
    v = cfg.get(key)
    return v if v and v != "none" else "0000-00-00"


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    p = _common.make_parser("check-decision-list.py", __doc__)
    p.add_argument("--path", metavar="DIR", help="check notes under DIR (calibration on fixtures)")
    p.add_argument("--all-dates", action="store_true", help="switch both date ratchets off")
    a = p.parse_args(argv)
    cfg = _config.load(cfg_arg)

    since = date_cfg(cfg, "guards.decision_list_since")
    since_content = date_cfg(cfg, "guards.decision_list_content_since")
    if a.all_dates:
        since = since_content = "0000-00-00"
    non_oracle = cfg.get("guards.decision_list_non_oracle_paths") or []
    mobile_sub = cfg.get("qa.mobile_notes_subdir") or "mobile"

    notes = Path(a.path).resolve() if a.path else cfg.base_dir("qa.feature_notes")
    if not notes.is_dir():
        raise _common.InputError(f"notes directory {notes} does not exist "
                                 f"({'--path' if a.path else 'qa.feature_notes'})")

    problems, unparsed, checked = [], [], 0
    for f in sorted(notes.rglob("*.md")):
        if f.name.startswith("_"):
            continue
        t = f.read_text(encoding="utf-8", errors="replace")
        rel = str(f.relative_to(notes))
        m = CREATED.search(t)
        if not m or m.group(1) < since:
            continue
        content = m.group(1) >= since_content
        rs = RED_START.search(t)
        if not rs:
            if OTHER_RED.search(t):
                unparsed.append(rel)
            continue
        tail = t[rs.end():]
        nb = NEXT_BLOCK.search(tail)
        block = tail[: nb.start()] if nb else tail
        checked += 1
        is_mobile = f"/{mobile_sub}/" in "/" + rel
        starts = [i.start() for i in ITEM.finditer(block)] + [len(block)]
        for lo, hi in zip(starts, starts[1:]):
            chunk = block[lo:hi]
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
                elif non_oracle and not is_mobile and all(any(n in c for n in non_oracle) for c in cites):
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
