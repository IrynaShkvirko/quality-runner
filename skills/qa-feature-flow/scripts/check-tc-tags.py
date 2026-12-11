#!/usr/bin/env python3
"""Post-check of a test-case file: tags against the dictionary, tag categories, header <-> `Tags` sync.

Why: the Phase 3 exit check ("verify the tags of this file") used to be read by eye. A tag that exists in the
dictionary passes an "is the tag known" check, so only a CATEGORY check catches the quiet errors.

For every `### TC-…` case it checks:
  (a) every tag of `**Tags:**` exists in the tag dictionary (`qa.tags`);
  (b) exactly one Test type, one Behavior, one Role tag (by dictionary category) and at least one Module tag;
  (c) header <-> Tags: the `**Type:**` / `**Behavior:**` / `**Role:**` fields are among the tags;
  (d) counters: how many cases, how many without `**Tags:**`.

`--all` takes only the test-case files whose `Created: YYYY-MM-DD` header is on or after the ratchet date
(`guards.ratchet_since`; unset = every file), so old files are not reopened as "new problems".
`blocked-by-bug-{ID}` is a dictionary pattern, not a fixed tag.

  check-tc-tags.py FILE [FILE ...]     check the given test-case files
  check-tc-tags.py --all               every test-case file under the ratchet (searched under qa.test_cases)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import _common
import _config

# Dictionary section number -> category.
CATEGORY = {"1": "module", "2": "type", "3": "behavior", "4": "role",
            "5": "view", "6": "sub-feature", "7": "integration", "8": "marker"}
ROLE_ALIASES = {"super admin": "super-admin", "superadmin": "super-admin"}
# Dictionary pattern tags: `blocked-by-bug-N`, N is a bug id of any tracker.
PATTERN_TAGS = ((re.compile(r"^blocked-by-bug-[A-Za-z0-9-]+$"), "marker"),)
# Header field names: (canonical, COMPAT = the Ukrainian label of older notes).
HEADER_FIELDS = (("Type", "Тип"), ("Behavior", "Behavior"), ("Role", "Роль"))
CREATED_RE = re.compile(r"(?:Created|Створено):\s*(\d{4}-\d{2}-\d{2})")    # COMPAT alternative: Створено


def load_dictionary(tags_file: Path) -> dict:
    tags, cat = {}, None
    for line in _common.read_text(tags_file, "tag dictionary (qa.tags)").splitlines():
        m = re.match(r"^## (\d+)\.", line)
        if m:
            cat = CATEGORY.get(m.group(1))
            continue
        m = re.match(r"^- `([a-z0-9][a-z0-9-]*)`", line)
        if m and cat:
            tags.setdefault(m.group(1), cat)
    if not tags:
        raise _common.InputError(f"tag dictionary {tags_file} has no `- `tag`` entries under numbered `## N.` sections")
    return tags


def field(block: str, *names: str):
    for name in names:
        m = re.search(rf"^\*\*{re.escape(name)}:\*\*\s*(.+)$", block, re.M)
        if m:
            return m.group(1).strip()
    return None


def norm(value: str) -> str:
    v = value.strip().strip("`").lower()
    return ROLE_ALIASES.get(v, v.replace(" ", "-"))


def check_file(path: Path, dictionary: dict) -> list[str]:
    text = _common.read_text(path, "test-case file")
    blocks = re.split(r"^(?=### TC-)", text, flags=re.M)[1:]
    problems, untagged = [], 0
    for block in blocks:
        tc = block.split("\n", 1)[0].split()[1]
        raw = field(block, "Tags")
        if raw is None:
            untagged += 1
            problems.append(f"{tc}: no **Tags:**")
            continue
        tags = [t.strip().strip("`") for t in re.split(r",|`\s+`", raw) if t.strip().strip("`")]
        for t in tags:
            for rx, cat in PATTERN_TAGS:
                if t not in dictionary and rx.match(t):
                    dictionary = {**dictionary, t: cat}
        unknown = [t for t in tags if t not in dictionary]
        if unknown:
            problems.append(f"{tc}: tags missing from the dictionary — {', '.join(unknown)}")
        by_cat: dict = {}
        for t in tags:
            by_cat.setdefault(dictionary.get(t), []).append(t)
        for cat in ("type", "behavior", "role"):
            got = by_cat.get(cat, [])
            if len(got) != 1:
                problems.append(f"{tc}: {cat} — exactly one required, found {got or 'none'}")
        if not by_cat.get("module"):
            problems.append(f"{tc}: no module tag")
        for canon, compat in HEADER_FIELDS:
            value = field(block, canon, compat)
            if value is None:
                problems.append(f"{tc}: no **{canon}:** field")
            elif norm(value) not in tags:
                problems.append(f"{tc}: **{canon}:** `{value}` is not among Tags")
    _common.info(f"{path}: cases {len(blocks)}, without Tags {untagged}, violations {len(problems)}")
    return problems


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    p = _common.make_parser("check-tc-tags.py", __doc__)
    p.add_argument("--all", action="store_true", help="every test-case file under the ratchet")
    p.add_argument("files", nargs="*", metavar="FILE", help="test-case files")
    a = p.parse_args(argv)
    if not a.all and not a.files:
        p.error("give FILE(s) or --all")
    cfg = _config.load(cfg_arg)
    dictionary = load_dictionary(cfg.path("qa.tags"))
    paths = [Path(f) for f in a.files]
    ratchet = cfg.get("guards.ratchet_since")
    ratchet = ratchet if ratchet and ratchet != "none" else "0000-00-00"
    if a.all:
        base = cfg.base_dir("qa.test_cases")
        if not base.is_dir():
            raise _common.InputError(f"test-case directory {base} (qa.test_cases) does not exist")
        paths = []
        for f in sorted(base.rglob("*.md")):
            if f.name.startswith("_") or f.name == "coverage-matrix.md":
                continue
            m = CREATED_RE.search(f.read_text(encoding="utf-8"))
            if m and m.group(1) >= ratchet:
                paths.append(f)
        _common.info(f"test-case files under the ratchet (from {ratchet}): {len(paths)}")
    violations = []
    for f in paths:
        violations += [f"{f}: {x}" for x in check_file(f, dictionary)]
    if not violations:
        _common.info("✅ tags, categories and header <-> Tags — clean")
    return _common.verdict("check-tc-tags", violations, files=[str(f) for f in paths])


if __name__ == "__main__":
    _common.run(main)
