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
from pathlib import Path

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config

# Dictionary section number -> category.
CATEGORY = {"1": "module", "2": "type", "3": "behavior", "4": "role",
            "5": "view", "6": "sub-feature", "7": "integration", "8": "marker"}
ROLE_ALIASES = {"super admin": "super-admin", "superadmin": "super-admin"}
# Dictionary pattern tags: `blocked-by-bug-N`, N is a bug id of any tracker.
PATTERN_TAGS = ((re.compile(r"^blocked-by-bug-[A-Za-z0-9-]+$"), "marker"),)
# Header field names: (name, alternative name).
HEADER_FIELDS = (("Type", "Type"), ("Behavior", "Behavior"), ("Role", "Role"))
CREATED_RE = re.compile(r"Created:\s*(\d{4}-\d{2}-\d{2})")


def load_dictionary(tags_file: Path) -> dict:
    tags, cat = {}, None
    for line in _common.read_text(tags_file, "tag dictionary (qa.tags)").splitlines():
        match = re.match(r"^## (\d+)\.", line)
        if match:
            cat = CATEGORY.get(match.group(1))
            continue
        match = re.match(r"^- `([a-z0-9][a-z0-9-]*)`", line)
        if match and cat:
            tags.setdefault(match.group(1), cat)
    if not tags:
        raise _common.InputError(f"tag dictionary {tags_file} has no `- `tag`` entries under numbered `## N.` sections")
    return tags


def field(block: str, *names: str):
    for name in names:
        match = re.search(rf"^\*\*{re.escape(name)}:\*\*\s*(.+)$", block, re.M)
        if match:
            return match.group(1).strip()
    return None


def norm(value: str) -> str:
    normalized = value.strip().strip("`").lower()
    return ROLE_ALIASES.get(normalized, normalized.replace(" ", "-"))


def check_file(path: Path, dictionary: dict) -> list[str]:
    text = _common.read_text(path, "test-case file")
    blocks = re.split(r"^(?=### TC-)", text, flags=re.M)[1:]
    problems, untagged = [], 0
    for block in blocks:
        case_id = block.split("\n", 1)[0].split()[1]
        raw = field(block, "Tags")
        if raw is None:
            untagged += 1
            problems.append(f"{case_id}: no **Tags:**")
            continue
        tags = [tag.strip().strip("`") for tag in re.split(r",|`\s+`", raw) if tag.strip().strip("`")]
        for tag in tags:
            for pattern, cat in PATTERN_TAGS:
                if tag not in dictionary and pattern.match(tag):
                    dictionary = {**dictionary, tag: cat}
        unknown = [tag for tag in tags if tag not in dictionary]
        if unknown:
            problems.append(f"{case_id}: tags missing from the dictionary — {', '.join(unknown)}")
        by_cat: dict = {}
        for tag in tags:
            by_cat.setdefault(dictionary.get(tag), []).append(tag)
        for cat in ("type", "behavior", "role"):
            got = by_cat.get(cat, [])
            if len(got) != 1:
                problems.append(f"{case_id}: {cat} — exactly one required, found {got or 'none'}")
        if not by_cat.get("module"):
            problems.append(f"{case_id}: no module tag")
        for canon, compat in HEADER_FIELDS:
            value = field(block, canon, compat)
            if value is None:
                problems.append(f"{case_id}: no **{canon}:** field")
            elif norm(value) not in tags:
                problems.append(f"{case_id}: **{canon}:** `{value}` is not among Tags")
    _common.info(f"{path}: cases {len(blocks)}, without Tags {untagged}, violations {len(problems)}")
    return problems


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("check-tc-tags.py", __doc__)
    parser.add_argument("--all", action="store_true", help="every test-case file under the ratchet")
    parser.add_argument("files", nargs="*", metavar="FILE", help="test-case files")
    args = parser.parse_args(argv)
    if not args.all and not args.files:
        parser.error("give FILE(s) or --all")
    cfg = _config.load(cfg_arg)
    dictionary = load_dictionary(cfg.path("qa.tags"))
    paths = [Path(path) for path in args.files]
    ratchet = cfg.date_floor("guards.ratchet_since")
    if args.all:
        base = cfg.base_dir("qa.test_cases")
        if not base.is_dir():
            raise _common.InputError(f"test-case directory {base} (qa.test_cases) does not exist")
        paths = []
        for path in sorted(base.rglob("*.md")):
            if path.name.startswith("_") or path.name == "coverage-matrix.md":
                continue
            match = CREATED_RE.search(path.read_text(encoding="utf-8"))
            if match and match.group(1) >= ratchet:
                paths.append(path)
        _common.info(f"test-case files under the ratchet (from {ratchet}): {len(paths)}")
    violations = []
    for path in paths:
        violations += [f"{path}: {problem}" for problem in check_file(path, dictionary)]
    if not violations:
        _common.info("✅ tags, categories and header <-> Tags — clean")
    return _common.verdict("check-tc-tags", violations, files=[str(path) for path in paths])


if __name__ == "__main__":
    _common.run(main)
