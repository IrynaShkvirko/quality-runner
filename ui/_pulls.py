"""What the pull request of an ``automate`` run says now: open or merged, its checks and the review decision.

It only reads, with ``gh pr view``, and only the addresses a run card asked about. A poll that finds nothing new tells
the page nothing. Check names and authors come from the pull request, so they are shown and never handed to a run.
The text of a review or a comment is not kept.

Each change is listed once: a failed check, all checks passed, a review, a comment, a merge or a close. What was
already listed is kept in a file, so a restart does not list it again.
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import threading
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path

ADDRESS = re.compile(r"https://[\w.-]+/[\w.-]+/[\w.-]+/pull/\d+")
INTERVAL = 60.0    # seconds
TIMEOUT = 30.0
MAX_WATCHED = 20    # as many as the server keeps runs
MAX_NAMES = 10
MAX_NAME = 80
MAX_LISTED = 10    # changes on the card
MAX_LOG = 50    # changes kept per pull request
MAX_KEYS = 500    # what was already listed, beside what the last read still holds
FIELDS = "state,isDraft,reviewDecision,statusCheckRollup,headRefOid,reviews,comments"
PASSED = frozenset({"SUCCESS", "NEUTRAL", "SKIPPED"})
PENDING = frozenset({"", "PENDING", "EXPECTED", "QUEUED", "IN_PROGRESS", "WAITING", "REQUESTED"})
OVER = frozenset({"merged", "closed"})    # nothing about these is read again

log = logging.getLogger(__name__)


def _checks(view: dict) -> tuple[int, int, list[tuple[str, str]]]:
    """(passed, pending, the failed ones as ``(name, when it ended)``)."""
    passed, pending, failed = 0, 0, []
    for check in view.get("statusCheckRollup") or []:
        # A check run has ``status`` and then ``conclusion``; a commit status has ``state``.
        done = str(check.get("status") or "") in ("", "COMPLETED")
        outcome = str(check.get("conclusion") or check.get("state") or "") if done else ""
        if outcome in PASSED:
            passed += 1
        elif outcome in PENDING:
            pending += 1
        else:
            name = str(check.get("name") or check.get("context") or "a check")[:MAX_NAME]
            failed.append((name, str(check.get("completedAt") or "")))
    return passed, pending, failed


def _login(item: dict) -> str:
    return str((item.get("author") or {}).get("login") or "someone")[:MAX_NAME]


def events(view: dict) -> list[tuple[str, str]]:
    """``(key, text)`` of everything the pull request holds that is worth listing. The key names one occurrence, so a
    check that fails again on a new commit, or after a new run of it, is another one."""
    commit = str(view.get("headRefOid") or "")[:12]
    passed, pending, failed = _checks(view)
    found = [(f"check:{commit}:{name}:{ended}", f"check failed: {name}") for name, ended in failed]
    if passed and not pending and not failed:
        found.append((f"green:{commit}", "all checks passed"))
    for review in view.get("reviews") or []:
        state = str(review.get("state") or "")
        if state != "PENDING":    # a draft of your own that was not sent
            said = state.lower().replace("_", " ")
            found.append((f"review:{review['id']}", f"review by {_login(review)}: {said}"))
    found += [(f"comment:{comment['id']}", f"comment by {_login(comment)}") for comment in view.get("comments") or []]
    state = str(view["state"]).lower()
    if state in OVER:
        found.append((f"state:{state}", f"pull request {state}"))
    return found


def summary(view: dict) -> dict:
    """The answer of ``gh pr view`` as the run card shows it."""
    passed, pending, failed = _checks(view)
    return {"state": str(view["state"]).lower(), "draft": bool(view.get("isDraft")),
            "review": str(view.get("reviewDecision") or "").lower().replace("_", " "),
            "passed": passed, "pending": pending, "failed": sorted(name for name, _ in failed)[:MAX_NAMES],
            "stale": False}


def listed(before: dict, found: list[tuple[str, str]], now: str) -> dict:
    """``{keys, log}`` after this read: what is new in ``found`` is added to the log."""
    known = set(before.get("keys") or [])
    fresh = [{"at": now, "text": text} for key, text in found if key not in known]
    current = list(dict.fromkeys(key for key, _ in found))
    older = [key for key in before.get("keys") or [] if key not in set(current)]
    return {"keys": older[-MAX_KEYS:] + current, "log": [*(before.get("log") or []), *fresh][-MAX_LOG:]}


class Pulls:
    def __init__(self, cwd: Path, env: Mapping[str, str], publish: Callable[[dict], None],
                 command: tuple[str, ...] = ("gh",), interval: float = INTERVAL, store: Path | None = None) -> None:
        self.cwd = cwd
        self.env = env
        self.publish = publish
        self.command = command
        self.interval = interval
        self._seen: dict[str, dict | None] = {}    # the address -> what was last read
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stopped = False
        self.store = store    # without it the list lasts as long as the server
        self._listed: dict[str, dict] = self._load()    # the address -> {keys, log}; the poll thread's

    def _load(self) -> dict[str, dict]:
        try:
            saved = json.loads(self.store.read_text(encoding="utf-8")) if self.store else {}
        except (OSError, ValueError):
            return {}
        if not isinstance(saved, dict):
            return {}
        return {address: row for address, row in saved.items() if ADDRESS.fullmatch(address) and isinstance(row, dict)
                and isinstance(row.get("keys"), list) and isinstance(row.get("log"), list)}

    def _save(self) -> None:
        """Whole or not at all, and readable by you alone. A disk that refuses costs the list, never the polling."""
        if not self.store:
            return
        part = self.store.with_suffix(".part")
        try:
            self.store.parent.mkdir(parents=True, exist_ok=True)
            with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as out:
                json.dump(self._listed, out)
            os.replace(part, self.store)
        except OSError:
            log.warning("could not save what the pull requests reported", exc_info=True)

    def _note(self, address: str, found: list[tuple[str, str]]) -> list[dict]:
        """List what is new, and return the latest changes of the pull request."""
        before = self._listed.get(address, {})
        after = listed(before, found, datetime.now(UTC).isoformat(timespec="seconds"))
        if after != before:
            self._listed.pop(address, None)    # the latest one last, the oldest forgotten first
            self._listed[address] = after
            for oldest in list(self._listed)[:-MAX_WATCHED]:
                del self._listed[oldest]
            self._save()
        return after["log"][-MAX_LISTED:]

    def status(self, address: str) -> dict | None:
        """What is known of the pull request, None before the first read. Asking makes it watched; never blocks."""
        if not ADDRESS.fullmatch(address):
            return None
        with self._lock:
            if address not in self._seen:
                self._seen[address] = None
                for oldest in list(self._seen)[:-MAX_WATCHED]:
                    del self._seen[oldest]
                self._wake.set()
            return self._seen[address]

    def _read(self, address: str) -> tuple[dict, list[tuple[str, str]]] | None:
        try:
            done = subprocess.run(
                [*self.command, "pr", "view", address, "--json", FIELDS], cwd=self.cwd, env=dict(self.env),
                stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=TIMEOUT,
                check=False)
            if done.returncode:
                return None
            view = json.loads(done.stdout)
            return summary(view), events(view)
        except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError, AttributeError):
            return None

    def poll(self) -> None:
        with self._lock:
            watched = dict(self._seen)
        changed = False
        for address, before in watched.items():
            if before and before.get("state") in OVER:
                continue
            read = self._read(address)
            if read is None:    # keep what was read last and say that it may be old
                found = {**(before or {"state": "unknown", "changes": []}), "stale": True}
            else:
                found = {**read[0], "changes": self._note(address, read[1])}
            if found != before:
                with self._lock:
                    if address in self._seen:
                        self._seen[address] = found
                        changed = True
        if changed:
            self.publish({"runs": [], "documents": False, "launch": True})

    def run(self) -> None:
        while True:
            self._wake.wait(self.interval)    # a new address is read at once
            self._wake.clear()
            if self._stopped:
                return
            try:
                self.poll()
            except Exception:    # noqa: BLE001 - one bad answer must not end the polling
                log.warning("could not read the pull requests", exc_info=True)

    def start(self) -> None:
        threading.Thread(target=self.run, daemon=True).start()

    def stop(self) -> None:
        self._stopped = True
        self._wake.set()
