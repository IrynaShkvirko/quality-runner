"""The checks of a feature's test worktree that need no test run: owned paths and the static rules.

  enabled_rules(cfg) · rule_problems(cfg, targets) · added_targets(record) · owned_problems(cfg, feature, record, plan)
  locator_problems(cfg, feature, plan, targets)
"""
from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

import _config
import _locators
import _prref
import _pyrules
import _recorded
import _testtree
import _tsrules

TEST_NAME = re.compile(r"(\.(spec|test)\.[cm]?[jt]sx?|(^|/)test_[^/]*\.py|_test\.py)$")
DEPENDENCIES = re.compile(r"^(package(-lock)?\.json|yarn\.lock|pnpm-lock\.yaml|pyproject\.toml|Pipfile(\.lock)?|"
                          r"poetry\.lock|uv\.lock|setup\.(py|cfg)|requirements[^/]*\.txt)$")


def enabled_rules(cfg) -> set[str]:
    known = {rule.name for rule in all_rules()} | {_recorded.RULE}
    extra = {str(name) for name in cfg.get("automation.extra_rules") or []}
    off = {str(name) for name in cfg.get("automation.rules_off") or []}
    unknown = sorted((extra | off) - known)
    if unknown:
        raise _config.ConfigError(f"automation: no such rule: {', '.join(unknown)} (check-test-rules.py --list)")
    return ({rule.name for rule in all_rules() if not rule.optional} | {_recorded.RULE} | extra) - off


def all_rules() -> tuple:
    """One row per rule name: the two languages share names, and a setting covers both."""
    names = {rule.name for rule in _tsrules.RULES}
    return _tsrules.RULES + tuple(rule for rule in _pyrules.RULES if rule.name not in names)


def added_targets(record: dict) -> list[tuple[str, Path, set[int] | None]]:
    """(name, file, the lines to report; None means all) for every changed file of the worktree."""
    root = Path(record["worktree"])
    return [(name, root / name, _testtree.added_lines(record, name))
            for name in _testtree.changed_files(record) if (root / name).is_file()]


def rule_problems(cfg, targets: list[tuple[str, Path, set[int] | None]]) -> tuple[list[str], list[str]]:
    """(violations of the static rules, the files that were checked)."""
    enabled, ticket = enabled_rules(cfg), _prref.key_regex(cfg)
    problems, checked = [], []
    for name, path, lines in targets:
        rules = _pyrules if path.suffix == ".py" else _tsrules
        if path.suffix not in (".py", *_tsrules.SUFFIXES) or {"node_modules", ".venv", "venv"} & set(PurePosixPath(name).parts):
            continue
        checked.append(name)
        shown = path.resolve().as_posix() if lines is None else name
        for rule, first, last, message in rules.check(path.read_text(encoding="utf-8", errors="replace"), shown,
                                                         enabled, ticket):
            if lines is None or lines.intersection(range(first, last + 1)):
                problems.append(f"{name}:{first}: {rule}: {message}")
    return problems, checked


def locator_problems(cfg, feature: str, plan, targets: list[tuple[str, Path, set[int] | None]]) -> list[str]:
    """Violations of the one rule that needs the feature's locator files and cases."""
    return _recorded.problems(cfg, feature, plan, targets) if _recorded.RULE in enabled_rules(cfg) else []


def owned_problems(cfg, feature: str, record: dict, plan) -> tuple[list[str], list[str]]:
    """(changes the plan does not allow, every changed file)."""
    changed = _testtree.changed_files(record)
    problems = []
    for name in changed:
        if not any(PurePosixPath(name).is_relative_to(prefix) for prefix in record["writable"]):
            problems.append(f"{name}: outside the writable paths ({', '.join(record['writable'])})")
        elif TEST_NAME.search(name) and name not in plan.test_files:
            problems.append(f"{name}: a test file the plan does not name")
        elif DEPENDENCIES.match(PurePosixPath(name).name) and not plan.new_packages:
            problems.append(f"{name}: a dependency file changed, but the plan lists no new package")
    for screen in plan.screens:
        using = [name for name in changed if set(plan.file_cases.get(name, [])) & set(screen["cases"])]
        if using and _locators.check(cfg, feature, [screen])[0]:
            problems.append(f"{', '.join(using)}: the locators of screen {screen['screen']} do not pass "
                            "check-locators.py")
    return problems, changed
