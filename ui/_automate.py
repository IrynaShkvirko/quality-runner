"""How far an ``automate`` run got, for its run card: read from what the skill's own scripts recorded.

The failed runs, the check and the pull request are in the machine-local state, which the run cannot write by hand;
the review rounds are in the review file beside the plan.
"""
from __future__ import annotations

import _automap
import _common
import _config
import _testreview
import _testrun
import _testtree


def progress(cfg: _config.Config, arguments: str) -> dict | None:
    """``{files, max_attempts, check, review, pull_request}`` of the run's feature; None until it has a worktree."""
    words = arguments.split()
    if len(words) < 2:
        return None
    try:
        record = _testtree.find(cfg.root, words[1])
        if not record:
            return None
        plan = _automap.load(cfg, words[1])
        counts = {name: _testrun.state(record, name) for name in plan.test_files}
        checked = _testrun.load_check(record)
        review = _testreview.review_path(plan.path)
        rounds = _testreview.rounds(review.read_text(encoding="utf-8") if review.is_file() else "")
        return {
            "files": [{"name": name, "failed": found["failed"], "passed": bool(found["passed"])}
                      for name, found in counts.items()],
            "max_attempts": int(cfg.get("automation.max_attempts")),
            "check": {"passed": bool(checked["passed"]), "commit": str(checked["commit"])[:7],
                      "tests": len(checked.get("tests") or []), "repeat": checked.get("repeat")}
            if checked else None,
            "review": [{"round": row["round"], "verdict": row["verdict"], "musts": len(row["musts"]),
                        "shoulds": len(row["shoulds"])} for row in rounds],
            "pull_request": str(_testrun.load_pull_request(record).get("address") or ""),
        }
    # A file that is half written or broken leaves the card without this part, never the page without the run.
    except (OSError, ValueError, KeyError, TypeError, _common.InputError, _config.ConfigError):
        return None
