"""What the web app's run card shows of an automate run: only what the skill's scripts recorded."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ui"))

import _automate
import _config
from helpers import write
from test_check_tests import written  # noqa: F401  (`ready` builds on it)
from test_open_pr import ready  # noqa: F401  (a fixture)


def progress(root) -> dict | None:
    return _automate.progress(_config.load(start=root), "automate PROJ-12 --lang typescript")


def test_the_card_shows_the_check_the_review_and_then_the_pull_request(ready):  # noqa: F811
    root, _, _, run, _ = ready

    found = progress(root)
    assert found["files"] and found["max_attempts"] == 5
    assert found["check"]["passed"] and found["check"]["tests"] and found["check"]["repeat"] == 3
    assert found["review"] == [{"round": 1, "verdict": "PASS", "musts": 0, "shoulds": 0}]
    assert found["pull_request"] == ""

    assert run("--push", "--approved", run()[1]["approval"])[0] == 0
    assert progress(root)["pull_request"] == "https://example.com/pr/1"


def test_a_broken_review_file_leaves_the_card_without_the_part(ready):  # noqa: F811
    root = ready[0]
    write(root / "qa-work/automation/PROJ-12-review.md", "")
    (root / "qa-work/automation/PROJ-12-review.md").write_bytes(b"\xff\xfe")

    assert progress(root) is None


def test_a_feature_without_a_test_branch_has_nothing_to_show(project):
    assert progress(project()) is None
