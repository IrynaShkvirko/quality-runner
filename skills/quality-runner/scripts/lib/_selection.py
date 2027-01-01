"""Which test cases of a feature become automated tests, decided by each case's live verdict.

  chosen             passed live (✅, or 🟣: live refuted a static fail)
  expected_failure   failed live (🔴, or ⚠️ layer inconsistency) with a filed bug: the test is written to fail
  left_out           everything else, each with its reason - a case without a live verdict is never chosen

A filed bug is the ticket of the verdict's `BUG-N` in the writes file (`tracker.write_log`), or a ticket key on the
verdict's first line. Mobile cases are left out: Playwright does not drive native apps.
"""
from __future__ import annotations

import re
from pathlib import Path

import _md
import _prref
import _tc

LIVE = "**Live verdict:**"
STATIC = "**Static verdict:**"
PASSED = ("✅", "🟣")
FAILED = ("🔴", "⚠️")
NOT_PASSED = {
    "🟡": "partly confirmed", "🛑": "blocked by a guard", "🟠": "action had no effect, not confirmed as a bug",
    "🔧": "the check did not reach the app", "🖐": "the check was spoiled by the test setup", "❔": "inconclusive",
    "⚪": "blocked, never run", "❌": "not run",
}
NO_BUG = "failed, no filed bug"
BUG = re.compile(r"\bBUG-\d+\b")
NOTE = re.compile(r"\*\*Note:\*\*\s*`([^`]+)`")


def case_files(cfg, feature: str) -> list[Path]:
    """Test-case files whose `**Note:**` line names the note of ``feature``."""
    folder = cfg.base_dir("qa.test_cases")
    return [path for path in sorted(folder.rglob("*.md"))
            if any(Path(note).stem == feature for note in NOTE.findall(path.read_text(encoding="utf-8", errors="replace")))]


def filed_bugs(cfg, feature: str) -> dict[str, str]:
    """{BUG-N: ticket key} from the writes file; rows marked `not-filed` carry no ticket."""
    path = cfg.path("tracker.write_log", feature=feature)
    if not path.is_file():
        return {}
    key = _prref.key_regex(cfg)
    out = {}
    for row in _md.table_rows(_md.section(path.read_text(encoding="utf-8"), "Bugs")):
        if len(row) >= 3 and not row[2].startswith("not-filed") and key.search(row[2]):
            out[row[0]] = key.search(row[2]).group(0)
    return out


def _tickets(cfg, block: list[str], feature: str, bugs: dict[str, str]) -> list[str]:
    found = [bugs[name] for name in BUG.findall("\n".join(block)) if name in bugs]
    if not found:
        found = [match.group(0) for match in _prref.key_regex(cfg).finditer(block[0])
                 if match.group(0) != feature and not BUG.fullmatch(match.group(0))]
    return list(dict.fromkeys(found))


def _decide(cfg, section: list[str], feature: str, bugs: dict[str, str]) -> tuple[str, dict]:
    verdicts = _tc.blocks(section)
    if LIVE not in verdicts:
        if any(line.startswith("Deferred reason") or line.startswith("**Deferred reason") for line in section):
            return "left_out", {"reason": "deferred, not run live"}
        static = STATIC in verdicts and section[verdicts[STATIC][0]][len(STATIC):].strip().startswith("✅")
        return "left_out", {"reason": "checked statically only" if static else "no live verdict"}
    start, end = verdicts[LIVE]
    block = section[start:end]
    text = block[0][len(LIVE):].strip()
    if "unverified" in text.lower():
        return "left_out", {"reason": "live verdict is unverified"}
    if text.startswith(PASSED):
        return "chosen", {}
    if text.startswith(FAILED):
        tickets = _tickets(cfg, [text, *block[1:]], feature, bugs)
        return ("expected_failure", {"tickets": tickets}) if tickets else ("left_out", {"reason": NO_BUG})
    reason = next((why for mark, why in NOT_PASSED.items() if text.startswith(mark)), "live verdict not recognised")
    return "left_out", {"reason": reason}


def warnings(cfg, feature: str, result: dict) -> list[str]:
    """What silently changes the selection: without the writes file no failed case has a ticket."""
    path = cfg.path("tracker.write_log", feature=feature)
    dropped = sum(row.get("reason") == NO_BUG for row in result["left_out"])
    if not dropped or path.is_file():
        return []
    return [f"{dropped} failed case(s) are left out as having no filed bug, and {cfg.rel(path)} does not exist: "
            "if their bugs are filed, restore that file (it may never have been committed)"]


def select(cfg, feature: str, files: list[Path]) -> dict:
    """``{"chosen": [...], "expected_failure": [...], "left_out": [...]}`` for every case in ``files``."""
    bugs = filed_bugs(cfg, feature)
    mobile = cfg.base_dir("qa.test_cases") / str(cfg.get("qa.mobile_test_cases_subdir"))
    result: dict[str, list[dict]] = {"chosen": [], "expected_failure": [], "left_out": []}
    for path in files:
        lines = path.read_text(encoding="utf-8").split("\n")
        for case_id, title, start, end in _tc.cases(lines):
            if path.resolve().is_relative_to(mobile.resolve()):
                group, extra = "left_out", {"reason": "mobile case"}
            else:
                group, extra = _decide(cfg, lines[start:end], feature, bugs)
            result[group].append({"case": f"{feature}/{case_id}", "title": title, "file": cfg.rel(path), **extra})
    return result
