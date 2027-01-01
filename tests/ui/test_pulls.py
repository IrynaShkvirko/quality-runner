"""The poller of pull requests: it reads with ``gh`` and tells the page only about a change."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ui"))

import _pulls

ADDRESS = "https://github.com/acme/web/pull/7"
VIEW = {"state": "OPEN", "isDraft": True, "reviewDecision": "CHANGES_REQUESTED", "statusCheckRollup": [
    {"name": "unit", "status": "COMPLETED", "conclusion": "SUCCESS"},
    {"name": "lint", "status": "COMPLETED", "conclusion": "FAILURE"},
    {"name": "e2e", "status": "IN_PROGRESS", "conclusion": ""},
    {"context": "deploy", "state": "PENDING"},
]}
# Prints answer.json and counts the calls; without the file it fails as a `gh` that is not signed in does.
FAKE_GH = """import pathlib, sys
here = pathlib.Path(__file__).parent
with (here / "calls").open("a") as calls:
    calls.write(" ".join(sys.argv[1:]) + "\\n")
answer = here / "answer.json"
if not answer.is_file():
    sys.exit(1)
print(answer.read_text())
"""


@pytest.fixture
def watched(tmp_path):
    """(the poller, what it published, the folder of the fake ``gh``)."""
    fake = tmp_path / "gh.py"
    fake.write_text(FAKE_GH, encoding="utf-8")
    published: list[dict] = []
    pulls = _pulls.Pulls(tmp_path, {}, published.append, command=(sys.executable, str(fake)))
    return pulls, published, tmp_path


def answer(folder: Path, **changes) -> None:
    (folder / "answer.json").write_text(json.dumps({**VIEW, **changes}), encoding="utf-8")


def texts(status: dict) -> list[str]:
    return [change["text"] for change in status["changes"]]


def calls(folder: Path) -> int:
    return len((folder / "calls").read_text(encoding="utf-8").splitlines())


def test_a_pull_request_is_read_once_asked_about_and_a_quiet_poll_changes_nothing(watched):
    pulls, published, folder = watched
    answer(folder)
    assert pulls.status(ADDRESS) is None

    pulls.poll()
    pulls.poll()

    found = pulls.status(ADDRESS)
    assert texts(found) == ["check failed: lint"]
    assert {**found, "changes": []} == {"state": "open", "draft": True, "review": "changes requested", "passed": 1,
                                        "pending": 2, "failed": ["lint"], "stale": False, "changes": []}
    assert len(published) == 1 and published[0]["launch"]


def test_a_failed_read_keeps_the_last_answer_and_says_it_may_be_old(watched):
    pulls, published, folder = watched
    answer(folder)
    pulls.status(ADDRESS)
    pulls.poll()
    (folder / "answer.json").unlink()

    pulls.poll()

    assert pulls.status(ADDRESS)["stale"] and pulls.status(ADDRESS)["failed"] == ["lint"]
    assert len(published) == 2


def test_a_merged_pull_request_is_not_read_again(watched):
    pulls, _, folder = watched
    answer(folder, state="MERGED")
    pulls.status(ADDRESS)

    pulls.poll()
    pulls.poll()

    assert pulls.status(ADDRESS)["state"] == "merged" and calls(folder) == 1


@pytest.mark.parametrize("address", ["", "--web", "http://github.com/acme/web/pull/7",
                                     "https://github.com/acme/web/pull/7 --repo x"])
def test_only_a_pull_request_address_is_given_to_gh(watched, address):
    pulls, published, folder = watched

    assert pulls.status(address) is None
    pulls.poll()

    assert not (folder / "calls").exists() and not published


REVIEW = {"id": "R1", "author": {"login": "olha"}, "state": "CHANGES_REQUESTED", "body": "secret words"}
GREEN = [{"name": "lint", "status": "COMPLETED", "conclusion": "SUCCESS", "completedAt": "2"}]


def test_each_change_is_listed_once_also_after_a_restart(watched):
    pulls, _, folder = watched
    pulls.store = folder / "pulls.json"
    answer(folder, headRefOid="a" * 40)
    pulls.status(ADDRESS)
    pulls.poll()
    answer(folder, headRefOid="b" * 40, statusCheckRollup=GREEN, reviews=[REVIEW, {"id": "R2", "state": "PENDING"}],
           comments=[{"id": "C1", "author": {"login": "petro"}, "body": "secret words"}])

    pulls.poll()
    pulls.poll()

    wanted = ["check failed: lint", "all checks passed", "review by olha: changes requested", "comment by petro"]
    assert texts(pulls.status(ADDRESS)) == wanted
    assert "secret words" not in pulls.store.read_text(encoding="utf-8")
    again = _pulls.Pulls(folder, {}, lambda event: None, command=pulls.command, store=pulls.store)
    again.status(ADDRESS)
    again.poll()
    assert texts(again.status(ADDRESS)) == wanted


@pytest.mark.parametrize("change", [{"headRefOid": "b" * 40}, {"statusCheckRollup": [
    {"name": "lint", "status": "COMPLETED", "conclusion": "FAILURE", "completedAt": "later"}]}])
def test_a_check_that_fails_again_on_a_new_commit_or_run_is_another_change(watched, change):
    pulls, _, folder = watched
    answer(folder, headRefOid="a" * 40)
    pulls.status(ADDRESS)
    pulls.poll()
    answer(folder, **{"headRefOid": "a" * 40, **change})

    pulls.poll()

    assert texts(pulls.status(ADDRESS)) == ["check failed: lint", "check failed: lint"]


@pytest.mark.parametrize("saved", ["not json", "[]", '{"https://github.com/acme/web/pull/7": {"keys": 1}}'])
def test_a_broken_store_starts_an_empty_list(tmp_path, saved):
    store = tmp_path / "pulls.json"
    store.write_text(saved, encoding="utf-8")

    assert _pulls.Pulls(tmp_path, {}, lambda event: None, store=store)._listed == {}
