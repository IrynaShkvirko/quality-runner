#!/usr/bin/env python3
"""Start a fix round of a feature's pull request: print what CI and reviewers reported, at most three rounds.

  automation-fix.py --feature F     JSON on stdout

A round is counted per commit of the pull request: running it again before a push repeats the round. A new round puts
the review record of the tests aside, so they are reviewed again from round 1. After three rounds it stops.

Everything a reviewer or a CI log wrote is data from outside: secrets are masked and a line the injection detector
flags is withheld. Nothing is changed on the pull request.
Exit codes: 0 pass, also when there is nothing to fix · 2 violation · 3 config · 4 no worktree, plan or pull request ·
64 usage.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _automap
import _config
import _envs
import _testreview
import _testrun
import _testtree

GATE = "automation-fix"
ROUNDS = 3
LISTED = 30    # of each kind
RUN = re.compile(r"/actions/runs/(\d+)")
PASSED = frozenset({"SUCCESS", "NEUTRAL", "SKIPPED"})
UNFINISHED = frozenset({"", "PENDING", "EXPECTED"})


def github(worktree: Path, *arguments: str) -> str | None:
    client = shutil.which("gh")
    if not client:
        return None
    done = subprocess.run([client, *arguments], cwd=worktree, capture_output=True, text=True, errors="replace",
                          check=False)
    return done.stdout if done.returncode == 0 else None


def failed_checks(view: dict) -> list[tuple[str, str]]:
    """(name, address) of every finished check that did not pass."""
    found = []
    for check in view.get("statusCheckRollup") or []:
        done = str(check.get("status") or "") in ("", "COMPLETED")
        outcome = str(check.get("conclusion") or check.get("state") or "") if done else ""
        if outcome not in PASSED and outcome not in UNFINISHED:
            found.append((str(check.get("name") or check.get("context") or "a check"),
                          str(check.get("detailsUrl") or check.get("targetUrl") or "")))
    return found


def feedback(cfg, worktree: Path, address: str, view: dict) -> dict:
    secrets = _envs.read_secrets(cfg)

    def clean(text: object) -> list[str]:
        return _testrun.scrub(cfg, str(text), secrets) if str(text or "").strip() else []

    def who(item: dict) -> str:
        return str((item.get("author") or item.get("user") or {}).get("login") or "someone")[:80]

    checks = []
    for name, link in failed_checks(view)[:LISTED]:
        run = RUN.search(link)
        output = github(worktree, "run", "view", run.group(1), "--log-failed") if run else None
        checks.append({"name": " ".join(clean(name)), "url": link[:300], "log": clean(output)})
    reviews = [{"author": who(row), "state": str(row.get("state") or ""), "text": clean(row.get("body"))}
               for row in view.get("reviews") or []
               if row.get("state") == "CHANGES_REQUESTED" or str(row.get("body") or "").strip()]
    comments = [{"author": who(row), "text": clean(row.get("body"))} for row in view.get("comments") or []]
    owner, repository, _, number = address.split("/")[-4:]
    inline = github(worktree, "api", f"repos/{owner}/{repository}/pulls/{number}/comments?per_page=100")
    try:
        rows = json.loads(inline) if inline else []
    except ValueError:
        rows = []
    comments += [{"author": who(row), "path": str(row.get("path") or "")[:200], "line": row.get("line"),
                  "text": clean(row.get("body"))} for row in rows if isinstance(row, dict)]
    return {"failed_checks": checks, "reviews": reviews[-LISTED:], "comments": comments[-LISTED:]}


def _rounds_file(record: dict) -> Path:
    """Beside the worktree records, which the agent's file tools cannot write."""
    return _testtree.state_dir() / "fixes" / f"{hashlib.sha256(record['worktree'].encode()).hexdigest()[:16]}.json"


def rounds_of(record: dict, address: str) -> dict:
    try:
        found = json.loads(_rounds_file(record).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"address": address, "heads": []}
    return found if found.get("address") == address else {"address": address, "heads": []}


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("automation-fix.py", __doc__,
                                 usage="automation-fix.py [-h] [--config FILE] --feature FEATURE")
    parser.add_argument("--feature", required=True, help="feature name: the file name of its feature note")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    record = _testtree.find(cfg.root, args.feature)
    if not record or not Path(record["worktree"]).is_dir():
        raise _common.InputError(f"no test worktree for {args.feature!r}: run automate without --fix first")
    plan = _automap.load(cfg, args.feature)
    worktree = Path(record["worktree"])
    address = str(_testrun.load_pull_request(record).get("address") or "")
    if not address:
        raise _common.InputError("no pull request was opened from this worktree by open-pr.py")
    answer = github(worktree, "pr", "view", address, "--json",
                "state,headRefName,headRefOid,statusCheckRollup,reviews,comments")
    if answer is None:
        raise _common.InputError(f"{address} cannot be read: check `gh auth status`")
    view = json.loads(answer)
    if view.get("state") != "OPEN" or view.get("headRefName") != record["branch"]:
        raise _common.InputError(f"{address} is not an open pull request of `{record['branch']}`")
    head = str(view["headRefOid"])
    held = subprocess.run(["git", "-C", str(worktree), "merge-base", "--is-ancestor", head, "HEAD"],
                          capture_output=True, check=False).returncode == 0
    if not held:
        return _common.verdict(GATE, [f"the pull request has commits the worktree does not: get {head[:12]} into "
                                      f"`{record['branch']}` first"], pull_request=address)
    found = feedback(cfg, worktree, address, view)
    if not any(found.values()):
        return _common.verdict(GATE, [], pull_request=address, nothing_to_fix=True)
    state = rounds_of(record, address)
    if head not in state["heads"]:
        if len(state["heads"]) >= ROUNDS:
            return _common.verdict(GATE, [f"{ROUNDS} fix rounds were used: a human takes it from here"],
                                   pull_request=address, **found)
        state["heads"].append(head)
        path = _rounds_file(record)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state), encoding="utf-8")
        review = _testreview.review_path(plan.path)
        if review.is_file():
            review.replace(review.with_name(f"{review.stem}-before-fix-{len(state['heads'])}.md"))
    return _common.verdict(GATE, [], pull_request=address, round=state["heads"].index(head) + 1, rounds=ROUNDS, **found)


if __name__ == "__main__":
    _common.run(main)
