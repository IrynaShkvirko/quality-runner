"""The runs started from the web app. Each is a ``Launcher`` of its own, with its card, conversation, console and
question. Only one session goes at a time, unless ``--parallel`` allows more: what is sent meanwhile is queued, and
starts in the order it came when a session ends. Two sessions never share a folder. A run that waits for your answer does not hold the queue. A run is named by its ``key``, the id
of its first session, since every phase has a session id of its own. All of them are saved together (``_saved``), so a
restart shows them again; what was still queued does not start by itself.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable

import _archive
import _attachments
import _config
import _runs
import _saved
from _launch import Launcher, Settings

MAX_RUNS = 20    # the longest unused one is forgotten first; its journal and documents stay
QUIET = 30 * 60    # a journal written since may belong to a run in a terminal, as the run list assumes


class Launches:
    def __init__(self, cfg: _config.Config, publish: Callable[[dict], None]) -> None:
        self.cfg = cfg
        self.publish = publish
        self.settings = Settings()
        self.pull_status: Callable[[str], dict | None] = lambda address: None    # the server's ``Pulls``
        self.limits: dict = {"five_hour": None, "seven_day": None}    # as the last session reported them
        self._runs: dict[str, Launcher] = {}    # the most recently started or continued one last
        self._slot = threading.Lock()    # held by whoever makes a session start
        self._saving = threading.Lock()
        self._closed = False
        for saved in _saved.read(_saved.file(cfg)):
            run = self._new()
            run.restore(saved)
            self._runs[run.key] = run

    def _new(self) -> Launcher:
        run = Launcher(self.cfg, self.publish, self.settings)
        run.limits, run.slot, run.persist = self.limits, self._slot, self.save
        run.others = lambda ahead: self._waits(run, ahead)
        run.pull_status = lambda address: self.pull_status(address)
        run.ended = self._go_next
        run.begun = lambda: self._latest(run)
        return run

    def _latest(self, run: Launcher) -> None:
        self._runs.pop(run.key, None)
        self._runs[run.key] = run
        for key, other in list(self._runs.items())[:-1]:
            if len(self._runs) <= MAX_RUNS:
                break
            if not (other.running or other.queued):
                del self._runs[key]

    def running(self) -> list[Launcher]:
        return [run for run in list(self._runs.values()) if run.running]

    def _free(self, run: Launcher, going: list[Launcher]) -> bool:
        """Whether ``run`` may start beside the sessions that are going."""
        return len(going) < self.settings.parallel and all(other.cfg.root != run.cfg.root for other in going)

    def _waits(self, run: Launcher, ahead: bool) -> bool:
        going = [other for other in self.running() if other is not run]
        queued = not ahead and any(other is not run and other.queued for other in list(self._runs.values()))
        return queued or not self._free(run, going)

    def _go_next(self) -> None:
        """Start what was queued first and can go, as long as there is room for another session."""
        while True:
            with self._slot:
                if self._closed:
                    return
                going = self.running()
                queued = sorted((run for run in list(self._runs.values()) if run.queued), key=lambda run: run.queued_at)
                run = next((run for run in queued if self._free(run, going)), None)
                if not run or not run.take():
                    return
            run.launch_queued()

    def close(self) -> None:
        """Stop the running session and start nothing more: the server is closing."""
        self._closed = True
        for run in self.running():
            run.stop()

    def save(self) -> None:
        with self._saving:    # one writer, and what is read last is written last
            _saved.write(_saved.file(self.cfg), [run.snapshot() for run in list(self._runs.values())])

    def get(self, key: str = "") -> Launcher | None:
        """The run of that key; without one, the latest that is not archived. None when there is no such run."""
        if key:
            return self._runs.get(key)
        hidden = _archive.read(self.cfg)
        return next((run for run in reversed(list(self._runs.values())) if run.key not in hidden), None)

    def archived(self) -> list[str]:
        return sorted(_archive.read(self.cfg))

    def _journal_of(self, name: str) -> tuple[Launcher | None, str]:
        """The run started here that has that key, and the journal: that run's, else the one of that name."""
        if run := self._runs.get(name):
            return run, (run.state() or {}).get("run", "")
        return None, name if _runs.journal_written(self.cfg, name) is not None else ""

    def archive(self, name: str, archived: bool) -> tuple[int, dict]:
        """Put a run out of the lists, or bring it back. It goes on as it was."""
        run, journal = self._journal_of(name)
        if not run and not journal:
            return 404, {"error": "there is no such run"}
        with self._saving:
            names = _archive.read(self.cfg)
            both = {name, journal} - {""}    # the journal stays hidden when the card is forgotten
            try:
                _archive.write(self.cfg, names | both if archived else names - both)
            except OSError:
                return 500, {"error": "the list of archived runs could not be written"}
        return 200, {}

    def remove(self, name: str) -> tuple[int, dict]:
        """Delete a run for good: its card, conversation, attached files and journal. Documents, branches and
        tickets stay."""
        run, journal = self._journal_of(name)
        if not run and not journal:
            return 404, {"error": "there is no such run"}
        others = [other for other in list(self._runs.values()) if other is not run]
        shared = bool(journal) and any((other.state() or {}).get("run") == journal for other in others)
        if not run:
            if shared:
                return 409, {"error": "this run was started here: delete it from its card"}
            if time.time() - (_runs.journal_written(self.cfg, journal) or 0) < QUIET:
                return 409, {"error": "this run was written to in the last 30 minutes: it may still be going"}
        with self._slot:    # so that it is not taken from the queue meanwhile
            if run and (run.running or run.queued):
                return 409, {"error": "stop the run before deleting it"}
            if run:
                self._runs.pop(run.key, None)
        if run:
            for session in {run.key, *(row["session"] for row in (run.state() or {}).get("sessions", []))}:
                _attachments.remove(run.cfg, session)
            self.save()
        if journal and not shared:
            _runs.delete_run(self.cfg, journal)
        with self._saving:
            try:
                _archive.write(self.cfg, _archive.read(self.cfg) - {name, journal})
            except OSError:
                pass    # a name left over hides nothing: the run is gone
        return 200, {}

    def _of(self, session: str) -> Launcher | None:
        return next((run for run in list(self._runs.values()) if run.session == session), None)

    @property
    def ticket(self) -> str:
        """That of the first running session."""
        return next((run.ticket for run in self.running()), "")

    def state(self, key: str = "") -> dict | None:
        run = self.get(key)
        return run.state() if run else None

    def states(self) -> list[dict]:
        """Every run as the list shows it, the latest first: without its steps and sessions."""
        found = (run.state() for run in reversed(list(self._runs.values())))
        return [{**state, "steps": [], "sessions": []} for state in found if state]

    def console(self, key: str = "") -> dict | None:
        run = self.get(key)
        return run.console() if run else None

    def thread(self, key: str = "") -> dict | None:
        run = self.get(key)
        return run.thread() if run else None

    def panel(self, key: str = "") -> dict | None:
        run = self.get(key)
        return run.panel() if run else None

    def start(self, arguments: str, notes: str = "", files: object = ()) -> tuple[int, dict]:
        return self._new().start(arguments, notes, files)

    def answer(self, session: str, answer: str, files: object = ()) -> tuple[int, dict]:
        run = self._of(session) or self._new()    # a new one has no session, so it refuses with the reason
        if line := run.asks_for_tests(answer):    # a run of its own: no session of a QA run can start the skill
            return self.start(line, "", files)
        return run.answer(session, answer, files)

    def next_phase(self, session: str, words: str = "", files: object = ()) -> tuple[int, dict]:
        run = self._of(session) or self._new()
        if line := run.asks_for_tests(words):
            return self.start(line, "", files)
        return run.next_phase(session, words, files)

    def decide(self, session: str, request: str, allow: bool, every: bool = False) -> tuple[int, dict]:
        run = self._of(session) or self._new()
        return run.decide(session, request, allow, every)

    def drop(self, session: str) -> tuple[int, dict]:
        run = self._of(session) or self._new()
        return run.drop(session)

    def stop(self, session: str = "") -> Launcher | None:
        """Stop that run's session, or take it out of the queue; without a session, stop the running one."""
        run = self._of(session) if session else next(iter(self.running()), None)
        if run:
            run.stop()
        return run
