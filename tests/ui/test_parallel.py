"""With ``--parallel`` several sessions go at once, each run in a worktree of its own."""
from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ui"))

import _config
import _worktree
from _launches import Launches
from test_launch import FAKE

pytestmark = pytest.mark.skipif(not shutil.which("git"), reason="needs git")


def git(root: Path, *arguments: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                    *arguments], cwd=root, check=True, capture_output=True)


@pytest.fixture
def launches(project, tmp_path):
    cfg = _config.load(start=project())
    cfg.data.setdefault("git", {})["worktree_per_session"] = "yes"
    git(cfg.root, "init", "-q")
    git(cfg.root, "add", "-A")
    git(cfg.root, "commit", "-qm", "start")
    fake = tmp_path / "fake_claude.py"
    fake.write_text(FAKE, encoding="utf-8")
    found = Launches(cfg, lambda change: None)
    found.settings.command = (sys.executable, str(fake))
    found.settings.parallel = 2
    yield found
    found.close()


def settled(found: Launches, key: str) -> dict:
    deadline = time.monotonic() + 20
    while (state := found.state(key))["state"] in ("running", "queued") and time.monotonic() < deadline:
        time.sleep(0.05)
    return state


def test_as_many_runs_go_as_allowed_each_in_its_own_worktree(launches):
    assert _worktree.problem(launches.cfg) == ""

    first = launches.start("Promo codes hang")[1]["launch"]
    second = launches.start("Search web hang")[1]["launch"]
    third = launches.start("Checkout web")[1]["launch"]

    assert [run["state"] for run in (first, second, third)] == ["running", "running", "queued"]
    folders = {launches.get(run["key"]).cfg.root for run in (first, second, third)}
    assert len(folders) == 3 and launches.cfg.root not in folders
    assert all(folder.parent == launches.cfg.root / ".claude" / "worktrees" for folder in folders)
    assert launches.get(first["key"]).ticket != launches.get(second["key"]).ticket
    assert first["project"] == third["project"]    # not the worktree's folder name

    launches.stop(first["id"])

    assert settled(launches, third["key"])["state"] == "finished"
    assert launches.state(second["key"])["state"] == "running"

    again = Launches(launches.cfg, lambda change: None)
    assert again.get(third["key"]).cfg.root == launches.get(third["key"]).cfg.root


def test_a_run_whose_worktree_is_gone_takes_no_message(launches):
    run = launches.start("Promo codes web")[1]["launch"]
    settled(launches, run["key"])
    git(launches.cfg.root, "worktree", "remove", "--force", str(launches.get(run["key"]).cfg.root))

    again = Launches(launches.cfg, lambda change: None)

    assert again.answer(run["id"], "Go on") == (409, {"error": "this run's worktree is gone"})


def test_why_a_project_cannot_run_in_parallel(project):
    cfg = _config.load(start=project())
    cfg.data.setdefault("git", {})["worktree_per_session"] = "no"
    assert "worktree_per_session" in _worktree.problem(cfg)
    cfg.data["git"]["worktree_per_session"] = "yes"
    assert "git repository" in _worktree.problem(cfg)


def test_an_automate_run_stays_in_the_project_folder(launches):
    key = launches.start("automate checkout")[1]["launch"]["key"]

    assert settled(launches, key)["state"] == "finished"
    assert launches.get(key).cfg.root == launches.get(key).main.root


def test_a_message_that_asks_for_tests_starts_a_run_of_its_own(launches):
    run = launches.start("PROJ-4 web")[1]["launch"]
    settled(launches, run["key"])

    status, value = launches.answer(run["id"], "automate tc 1.1")

    assert status == 202
    assert value["launch"]["key"] != run["key"]
    assert value["launch"]["command"] == "/quality-runner:automate PROJ-4 TC-1.1"
    assert launches.state(run["key"])["command"] == run["command"]
