"""Starts one phase session from the web app: ``/quality-runner:quality-runner {arguments}``, headless.
``automate {feature}`` starts ``/quality-runner:automate`` instead: it has no phases, so no next one.

The arguments are the CLI's, checked by the skill's own ``run/run-args.py``. Apart from them the browser sends only the
owner's notes and files (``_attachments``) and the
answer to a question the run asked with ``ask_owner``, which resumes that session. What the
run may do comes from your agent settings, plus what you named when you started the server (``--allow-tool``). One
session at a time, because the phases share the run's files: what is sent meanwhile is queued. With ``--parallel``
every run has a worktree of its own (``_worktree``), and that many sessions go at once, one per run.

While it runs, each tool call is kept as a step: its name and a short label, never its full input or its result, which
may hold secrets. The Console page shows both, with secrets masked (``_console``). A permission request shows the whole
input of what the human is asked to allow.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import secrets
import shlex
import sys
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import _attachments
import _automate
import _checks
import _common
import _config
import _gates
import _describe
import _panel
import _phases
import _repo
import _runs
import _saved
import _sessions
import _worktree
from _claude import ASK_OWNER
from _cli_args import RunSpec
from _cli_runner import ClaudeRun, child_env
from _console import Console
from _conversation import Thread

PLUGIN = Path(__file__).resolve().parents[1]
SKILL = "/quality-runner:quality-runner"
AUTOMATE = "/quality-runner:automate"
AUTOMATE_ARGUMENTS = re.compile(
    r"automate (?!-)[\w.-]+(?: TC-[0-9A-Z]+\.\d+[a-z]?)*(?: --(?:fix|lang[ =](?:typescript|python)|repo[ =](?!-)[\w./~-]+))*")
CASE_ID = re.compile(r"\btc[- ]?(\d+\.\d+[a-z]?)\b", re.I)    # as typed: TC-1.1, tc 1.1
MAX_ARGUMENTS = 500
MAX_ANSWER = 4000
MAX_STEPS = 200
MAX_DETAIL = 80
MAX_WAITING = 8
PERMISSION_TIMEOUT = 30 * 60.0
APPROVE = "mcp__quality_runner__approve"
PROGRAM = re.compile(r"[A-Za-z][\w./-]*")


def mcp_config(env: dict[str, str]) -> str:
    """Added to the run's own session only: a session you start yourself keeps the tools it has."""
    return json.dumps({"mcpServers": {"quality_runner": {
        "command": sys.executable, "args": [str(PLUGIN / "adapters" / "claude-code" / "ask_owner_mcp.py")],
        "env": env}}})


_spec = importlib.util.spec_from_file_location(
    "run_args", PLUGIN / "skills" / "quality-runner" / "scripts" / "run" / "run-args.py")
run_args = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run_args)


def automates(arguments: str) -> bool:
    """Whether the line asks for tests to be written (the ``automate`` skill) and not for a QA run."""
    return arguments.split(maxsplit=1)[:1] == ["automate"]


def command_line(arguments: str) -> str:
    """The slash command the session starts with."""
    return f"{AUTOMATE} {arguments.removeprefix('automate ')}" if automates(arguments) else f"{SKILL} {arguments}"


def automate_line(text: str, feature: str = "", strict: bool = False) -> str:
    """``automate {feature} [TC-…] [--flags]`` from what was typed, or '' when the text is not that. ``feature`` is the
    one meant when none is named. ``strict`` is for a run's message box, where any other text is for the session: a
    feature named there is a ticket key or the run's own."""
    words = text.split()
    if not words or words[0].lower() != "automate":
        return ""
    rest = " ".join(words[1:])
    cases = [f"TC-{number}" for number in CASE_ID.findall(rest)]
    left = re.sub(r",|\band\b", " ", CASE_ID.sub(" ", rest)).split()
    flags = next((index for index, word in enumerate(left) if word.startswith("--")), len(left))
    named, flags = left[:flags], left[flags:]
    if len(named) > 1:
        return ""
    name = named[0] if named else feature
    if strict and named and name != feature and not _runs.TICKET_KEY.fullmatch(name):
        return ""
    line = " ".join(["automate", name, *cases, *flags])
    return line if name and AUTOMATE_ARGUMENTS.fullmatch(line) else ""


def problem(cfg: _config.Config, arguments: str) -> str:
    """Why these arguments cannot start a run, or ''."""
    if not arguments:
        return "give a ticket key, a pull request link or a feature name"
    if len(arguments) > MAX_ARGUMENTS or not arguments.isprintable():
        return f"one line of at most {MAX_ARGUMENTS} characters"
    if automates(arguments):
        return "" if AUTOMATE_ARGUMENTS.fullmatch(arguments) else \
            "write: automate {feature} [TC-1.1 …] [--fix] [--lang typescript|python] [--repo name]"
    try:
        _, problems = run_args.parse(cfg, arguments, None)
    except (_common.UsageError, _config.ConfigError) as error:
        return str(error)
    return "; ".join(problems)


def answer_problem(answer: str) -> str:
    """Why this text cannot be sent as the answer, or ''."""
    if not answer or len(answer) > MAX_ANSWER:
        return f"an answer of at most {MAX_ANSWER} characters"
    # The session would read these as a command or a system notice, and the gate would stay open.
    if answer.startswith(("/", "<")):
        return "an answer must not start with / or <"
    return ""


def detail(name: str, given: dict) -> str:
    """A short label for a tool call: what a person wrote about it, or what it works on."""
    text = ""
    if name == ASK_OWNER:
        text = given.get("question")
    elif name == "Bash":
        words = str(given.get("command") or "").split()
        # Only the program's name: the rest of a command line may hold a token, as may `NAME=value` before it.
        text = given.get("description") or (words[0] if words and PROGRAM.fullmatch(words[0]) else "")
    elif given.get("file_path"):
        text = Path(str(given["file_path"])).name
    elif name in ("Agent", "Task"):
        text = ": ".join(str(given[key]) for key in ("subagent_type", "description") if given.get(key))
    elif name == "Skill":
        text = given.get("skill")
    text = " ".join(str(text or "").split())
    return text if len(text) <= MAX_DETAIL else text[:MAX_DETAIL - 1] + "…"


MAX_BATCHES = 5    # sessions of Execute that start by themselves in a row
PICK = re.compile(r"^\*\*PICK ONE:", re.M)    # the stop message's choices (SKILL.md "Stop message")
# the canonical question of a gate with several decisions (assets/output/_gate-report.md), as a message's last line
ACCEPT = re.compile(r"^\*\*(Accept all\b[^*\n]*\?)\*\*\s*\Z", re.M)
NUMBERED = re.compile(r"^\d+\.\s+(.+)")
BOLD = re.compile(r"\*\*(.+?)\*\*(\s*\(recommended\))?")


def chains(cfg: _config.Config, arguments: str) -> bool:
    """Whether the run asked for the gates that let the next phase start by itself."""
    return run_args.parse(cfg, arguments, None)[0]["gates"]["mode"] == "single-approval"


def project_name(cfg: _config.Config) -> str:
    """The configured name, or the project folder's while the template's placeholder is still there."""
    name = str(cfg.get("project.name") or "")
    return cfg.root.name if not name or name.startswith("{") else name


def choices(message: str) -> dict | None:
    """The question a stop message asks in words, for a run that did not ask it with ``ask_owner``. Under
    **PICK ONE:**, the message's first line and each action's bold name (or the whole line); else a closing
    "Accept all…?" line with its two answers."""
    head = PICK.search(message)
    if not head:
        asked = ACCEPT.search(message)
        options = ["Accept all recommendations", "Change some (say which)"]
        return {"question": asked.group(1), "options": options} if asked else None
    options = []
    for line in message[head.end():].splitlines():
        item = NUMBERED.match(line)
        if item:
            bold = BOLD.match(item.group(1))
            label = f"{bold.group(1).rstrip(':')}{bold.group(2) or ''}" if bold else item.group(1).replace("**", "")
            options.append(label.strip()[:MAX_ANSWER])
        elif options and line.strip() and not line.startswith((" ", "\t")):
            break    # the note under the list
    title = next(line for line in message.splitlines() if line.strip()).strip(" *#")
    return {"question": title, "options": options} if options else None


@dataclass
class Settings:
    """How a session is started: the same for every run of the server."""
    command: tuple[str, ...] = ("claude",)
    allowed_tools: tuple[str, ...] = ()
    pass_env: tuple[str, ...] = ()
    permission_url: str = ""
    permission_timeout: float = PERMISSION_TIMEOUT
    parallel: int = 1    # sessions at once; above 1 each new run gets a worktree


def _unqueue(state: dict, why: str) -> None:
    """Drop what was queued. The question it was to answer waits again."""
    state.update(state="stopped", message=why, question=state.pop("held", None), ended=time.time())


class Launcher:
    """One run: its sessions, one at a time, from the first phase on."""

    def __init__(self, cfg: _config.Config, publish: Callable[[dict], None], settings: Settings | None = None) -> None:
        self.main = cfg    # the project folder's
        self.cfg = cfg    # of the folder this run's sessions work in
        self.gone = False    # that folder was a worktree and is no longer there
        self.publish = publish
        self.settings = settings or Settings()
        self.key = ""    # the id of the first session
        # What ``_launches`` sets for the runs it holds together.
        self.slot = threading.Lock()
        self.others: Callable[[bool], bool] = lambda ahead: False    # must a new session wait
        self.ended: Callable[[], None] = lambda: None
        self.begun: Callable[[], None] = lambda: None
        self.persist: Callable[[], None] = lambda: None
        self.pull_status: Callable[[str], dict | None] = lambda address: None
        self._lock = threading.Lock()
        self._run: ClaudeRun | None = None
        self._pending: tuple[str, dict] | None = None    # the prompt and session of what is queued
        self._console = Console()
        self._thread = Thread(self._console.mask)
        self._state: dict | None = None
        self._asking: dict[str, dict] = {}    # ask_owner calls that have no result yet
        self._answered: tuple[dict, int] | None = None    # the question just answered, and the steps before it
        self.limits: dict = {"five_hour": None, "seven_day": None}    # as the last run reported them
        self._arguments = ""    # of the last start: the next phase takes the same ones
        self._extra = ("", [])    # its notes and files: the block after the command, and the files' names
        # The run's own key to /api/permission. It only lets the caller ask: the answer takes the UI token.
        self.ticket = ""
        self._cost = 0.0    # what the running session cost, from its outcome
        self._waiting: dict[str, tuple[threading.Event, list[bool]]] = {}

    def restore(self, saved: dict) -> None:
        """Show a run the server showed before it restarted. Its process is gone: one that was running is stopped."""
        state = saved["state"]
        if state.get("state") == "running":
            state.update(state="stopped", ended=time.time())
        for step in state.get("steps", []):
            if step["state"] == "running":
                step.update(state="interrupted", ended=time.time())
        state.update(permissions=[], allow_all=False)
        _sessions.interrupted(state.setdefault("sessions", []))
        dropped = state.get("state") == "queued"
        if dropped:
            _unqueue(state, "It was still queued when the server closed, so it did not start.")
        self._state, self._arguments, self._extra = state, saved["arguments"], tuple(saved["extra"])
        self._thread = Thread(self._console.mask, saved["thread"])
        self.key = saved.get("key") or state["id"]
        if dropped and state["question"]:
            self._thread.unanswered()
        if saved.get("root"):
            folder = Path(saved["root"])
            if folder.parent == self.main.root / _runs.WORKTREES and folder.is_dir():
                self.cfg = _runs.checkout(self.main, folder)
            else:
                self.gone = True

    def snapshot(self) -> dict:
        """What is saved of the run, secrets masked."""
        with self._lock:
            self._console.known += tuple(value for name in self.settings.pass_env
                                         if len(value := os.environ.get(name, "")) >= 6
                                         and value not in self._console.known)
            state = {key: value for key, value in self._state.items() if key not in ("id", "permissions")}
            saved = _saved.masked({"state": state, "arguments": self._arguments, "extra": self._extra,
                                   "thread": self._thread.items()}, self._console.mask)
            saved["state"]["id"] = self._state["id"]
            saved["key"] = self.key
            if self.cfg is not self.main:
                saved["root"] = str(self.cfg.root)
        return saved

    @property
    def running(self) -> bool:
        state = self._state
        return bool(state) and state["state"] == "running"

    @property
    def queued(self) -> bool:
        state = self._state
        return bool(state) and state["state"] == "queued"

    @property
    def queued_at(self) -> float:
        return self._state["queued_at"] if self.queued else 0.0

    @property
    def session(self) -> str:
        return self._state["id"] if self._state else ""

    def state(self) -> dict | None:
        with self._lock:
            if self._state is None:
                return None
            state = {**self._state, "steps": [dict(step) for step in self._state["steps"]],
                     "permissions": list(self._state["permissions"]),
                     "checks": [dict(check) for check in self._state["checks"]],
                     "sessions": _sessions.copy(self._state["sessions"])}
            arguments = self._arguments
        if state.get("unstarted"):    # there is no session to resume in a terminal
            state["resume"] = ""
        # Not while a gate is open: "continue" would count as the answer to it.
        can_continue = (state["state"] in ("failed", "stopped", "rate_limited") and not state["question"]
                        and not self.gone and not self._gate_open(state["id"]))
        progress = _automate.progress(self.cfg, arguments) if automates(arguments) else None
        if progress and progress["pull_request"]:
            progress["pull"] = self.pull_status(progress["pull_request"])
        return {**state, "key": self.key, "name": _runs.launch_name(self.cfg, arguments), "can_next": (can_next := self._can_next(state)),
                "hands_over": can_next and self._over(state["id"]),
                "automate": automates(arguments),
                "can_continue": can_continue,
                "progress": progress,
                "run": self._run_id(state["sessions"], state["id"]),
                "project": project_name(self.main), "repo": _repo.label(self.main), "branch": _repo.current_branch(self.cfg)}

    def _run_id(self, sessions: list[dict], session: str) -> str:
        """The journal of the run. A new phase's session is not in it until its first record, so the sessions before
        it are asked too: the run does not lose its finished phases meanwhile."""
        before = [row["session"] for row in reversed(sessions)]
        return next((run for asked in dict.fromkeys([session, *before, self.key])
                     if (run := _runs.run_of(self.cfg, asked))), "")

    def _over(self, session: str) -> bool:
        """The session's work is committed: what the human writes now is for the next one. Not so for a session that
        ended without closing anything, which may have asked something in plain words."""
        return _checks.closed_by(self.cfg, session) > 0 or _checks.batch_ended(self.cfg, session)

    def _can_next(self, state: dict) -> bool:
        """No next phase while the human has something to decide, or when there is no run to go on with."""
        if state["command"].startswith(AUTOMATE):
            return False
        return state["state"] == "finished" and not state["question"] and not PICK.search(state["message"]) \
            and all(check["ok"] for check in state["checks"]) and not _runs.next_phase_blocker(self.cfg, state["id"])

    def console(self) -> dict | None:
        """The started session's events and totals, None before the first run."""
        with self._lock:
            if self._state is None:
                return None
            return {"id": self._state["id"], "state": self._state["state"], **self._console.snapshot()}

    def thread(self) -> dict | None:
        """The run's conversation so far, over all its phases; None before the first run."""
        with self._lock:
            return None if self._state is None else {"id": self._state["id"], "items": self._thread.items()}

    def panel(self) -> dict | None:
        """What the side panel of the started session shows, None before the first run."""
        with self._lock:
            if self._state is None:
                return None
            session, arguments = self._state["id"], self._arguments
            sessions = _sessions.copy(self._state["sessions"])
        ticket = _runs.TICKET_KEY.search(arguments)
        return _panel.panel(self.cfg, self._run_id(sessions, session), ticket.group(0) if ticket else "")

    def start(self, arguments: str, notes: str = "", files: object = ()) -> tuple[int, dict]:
        arguments, notes = arguments.strip(), notes.strip()
        if automates(arguments) and arguments.isprintable():
            arguments = automate_line(arguments) or " ".join(arguments.split())
        said = ""
        if arguments and arguments.isprintable() and not automates(arguments):
            try:
                arguments, said = _describe.command(self.cfg, arguments, notes)
            except (_describe.Unclear, _config.ConfigError) as error:
                return 400, {"error": str(error)}
        shown = "\n".join(part for part in (said or arguments, notes) if part)    # your message, every line of it
        notes = "\n".join(part for part in (said, notes) if part)
        why = problem(self.cfg, arguments)
        if not why and len(notes) > _attachments.MAX_NOTES:
            why = f"notes of at most {_attachments.MAX_NOTES} characters"
        if why:
            return 400, {"error": why}
        try:
            uploads = _attachments.check(self.cfg, list(files))
        except _attachments.Refused as error:
            return 400, {"error": str(error)}
        return self._begin(arguments, notes, uploads, None, shown)

    def _begin(self, arguments: str, notes: str, uploads: list, extra: tuple | None,
               said: str = "", ahead: bool = False) -> tuple[int, dict]:
        """``ahead``: the run goes on by itself, so it does not wait behind what is queued. ``said`` is the human's
        message as the conversation shows it. For a later phase ``uploads`` are its files: they are not repeated to
        the phases after it."""
        session = str(uuid.uuid4())
        goes_on = extra is not None    # another phase of this run
        with self.slot, self._lock:
            if self.running or self.queued:
                return 409, {"error": "this run is already going or queued"}
            if self.gone:
                return 409, {"error": "this run's worktree is gone"}
            # ``automate`` reads the project folder's cases and makes the worktree of the tests itself.
            if extra is None and self.settings.parallel > 1 and not automates(arguments):
                try:
                    self.cfg = _worktree.add(self.main, session[:8])
                except _worktree.Refused as error:
                    return 500, {"error": str(error)}
                setup = self.cfg.get("git.worktree_setup")
                if setup not in (None, "", "none"):    # the session runs it, under the same guards as its other calls
                    notes = "\n".join(part for part in (notes, f"This worktree is new: first run `{setup}`.") if part)
            waits = self.others(ahead)
            if extra is None:
                try:
                    paths = _attachments.save(self.cfg, session, uploads)
                except (OSError, _config.ConfigError) as error:
                    return 500, {"error": f"the files cannot be saved: {error}"}
                extra = (_attachments.block(notes, paths), [name for name, _ in uploads])
            added = ""
            if goes_on:
                try:
                    added = _attachments.said(said, _attachments.save(self.cfg, session, uploads))
                except (OSError, _config.ConfigError) as error:
                    return 500, {"error": f"the files cannot be saved: {error}"}
            earlier = self._state["sessions"] if goes_on else []
            later = self._state.get("later", "") if goes_on else ""    # kept, and not the message that starts this
            resume = shlex.join(["claude", "--resume", session, "--plugin-dir", str(PLUGIN)])
            state = self._state = {"id": session, "command": command_line(arguments), "state": "queued" if waits else "running",
                                   "message": "", "question": None, "asked": None, "steps": [], "hidden": 0, "sent": "",
                                   "permissions": [], "allow_all": False, "checks": [], "sessions": earlier,
                                   "auto_next": not automates(arguments) and chains(self.cfg, arguments), "started_after": "", "chained": 0, "batches": 0, "files": extra[1], "started": time.time(), "ended": None,
                                   "queued_at": time.time(), "unstarted": True,    # no session to resume yet
                                   "resume": f"cd {shlex.quote(str(self.cfg.root))} && {resume}"}
            if later and later != said:
                state["later"] = later
            self._asking, self._answered, self._arguments, self._extra = {}, None, arguments, extra
            self.key = self.key or session
            self.begun()    # still holding the slot: the others see it running
        with self._lock:
            self._console = Console(tuple(os.environ.get(name, "") for name in self.settings.pass_env))
            self._console.sent(state["command"] + extra[0] + added)
            if goes_on:
                self._thread.next_phase()
                self._thread.mask_with(self._console.mask)
                if said:
                    self._thread.you(said, [name for name, _ in uploads])
            else:
                self._thread = Thread(self._console.mask)
                self._thread.you(said, extra[1])
        return self._send(state, state["command"] + extra[0] + added, session_id=session)

    def _send(self, state: dict, prompt: str, **which: str) -> tuple[int, dict]:
        """Start the session now, or keep it until ``launch_queued`` when it is queued."""
        with self._lock:
            waits = state["state"] == "queued"
            if waits:
                self._pending = (prompt, which)
        if waits:
            self._changed()
            self.ended()    # the running one may have ended meanwhile
            return 202, {"launch": self.state()}
        state["unstarted"] = False
        return self._spawn(state, prompt, **which)

    def take(self) -> bool:
        """Mark what is queued as running; ``launch_queued`` then starts it. The caller holds the slot."""
        with self._lock:
            if not self.queued or self._pending is None:
                return False
            self._state.update(state="running", started=time.time(), unstarted=False)
            self._state.pop("held", None)
            return True

    def launch_queued(self) -> None:
        (prompt, which), self._pending = self._pending, None
        self._spawn(self._state, prompt, **which)

    def _go_on(self, state: dict, words: str = "") -> bool:
        """Start the next phase by itself. Only after this session closed a later phase than the one before and the
        server's checks passed, so a session that got nowhere cannot start another."""
        if self._can_next(state) and _checks.batch_ended(self.cfg, state["id"]):
            return self._next_batch(state, words)
        if not state["auto_next"] or not state["checks"] or not self._can_next(state):
            return False
        if not _checks.single_approval(self.cfg, state["id"]):
            return False
        closed = _checks.closed_by(self.cfg, state["id"])
        if closed <= state["chained"] or self.next_phase(state["id"], words, ahead=True)[0] != 202:
            return False
        with self._lock:
            self._state.update(chained=closed, started_after=_phases.NAMES[closed - 1])
        self._changed()
        return True

    def _next_batch(self, state: dict, words: str = "") -> bool:
        """Execute goes on with the cards that are left, whatever the run's gates: its plan is approved once."""
        batches = state.get("batches", 0) + 1
        if batches > MAX_BATCHES or self.next_phase(state["id"], words, ahead=True)[0] != 202:
            return False
        with self._lock:
            self._state.update(batches=batches)
        self._changed()
        return True

    def asks_for_tests(self, text: str) -> str:
        """The ``automate`` line that a message to this run asks for, or ''."""
        with self._lock:
            found = _runs.TICKET_KEY.search(getattr(self, "_arguments", "") or "")
        return automate_line(text, found.group(0) if found else "", strict=True)

    def next_phase(self, session: str, words: str = "", files: object = (), ahead: bool = False) -> tuple[int, dict]:
        """Another phase of the same run, in a session of its own: the skill finds which one from the run's files.
        ``words`` and ``files`` are what the human tells it."""
        words = words.strip()
        if (words or files) and (why := answer_problem(words)):
            return 400, {"error": why}
        try:
            uploads = _attachments.check(self.cfg, list(files))
        except _attachments.Refused as error:
            return 400, {"error": str(error)}
        with self._lock:
            state = self._state
            if not state or state["id"] != session or state["state"] != "finished":
                return 409, {"error": "there is no finished session to go on from"}
            if state["question"]:
                return 409, {"error": "answer its question first"}
            arguments, extra = self._arguments, self._extra
        if automates(arguments):
            return 409, {"error": "automate has no phases: answer it or start it again"}
        why = _runs.next_phase_blocker(self.cfg, session) or problem(self.cfg, arguments)
        if not why:    # checked again now: the files may have changed since the phase ended
            checks = self._checked(session)
            with self._lock:
                state["checks"] = checks
            self._changed()
            failed = [check["name"] for check in checks if not check["ok"]]
            why = f"checks failed: {', '.join(failed)}" if failed else ""
        return (409, {"error": why}) if why else self._begin(arguments, "", uploads, extra, words, ahead)

    def answer(self, session: str, answer: str, files: object = ()) -> tuple[int, dict]:
        """Send what the human typed or picked, verbatim, into the session: it is what closes an open gate. Any session
        that is not running or queued takes a message; one that never started is started by it. What is written while
        the session runs is kept and sent when it ends (``_takes``), never into the running process: there it could
        count as the answer to a gate the human has not seen."""
        answer = answer.strip()
        why = answer_problem(answer)
        if why:
            return 400, {"error": why}
        try:
            uploads = _attachments.check(self.cfg, list(files))
        except _attachments.Refused as error:
            return 400, {"error": str(error)}
        if (kept := self._keep(session, answer, uploads)) is not None:
            return kept
        with self.slot, self._lock:
            state = self._state
            if not state or state["id"] != session or state["state"] in ("running", "queued"):
                return 409, {"error": "there is no session that can take a message now"}
            if self.gone:
                return 409, {"error": "this run's worktree is gone"}
            try:    # a folder per message: a later file does not replace an earlier one of the same name
                paths = _attachments.save(self.cfg, f"{session}/{secrets.token_hex(4)}", uploads)
            except (OSError, _config.ConfigError) as error:
                return 500, {"error": f"the files cannot be saved: {error}"}
            if state.get("later") == answer:
                del state["later"]
            self._answered = (state["question"], len(state["steps"]) + state["hidden"])
            state.update(state="queued" if self.others(False) else "running", held=state["question"], message="",
                         question=None, sent=answer, checks=[], started=time.time(), queued_at=time.time(), ended=None)
            self.begun()
        with self._lock:
            self._console.sent(answer + _attachments.block("", paths))
            asked = self._answered[0]
            if asked and asked["options"]:
                self._thread.answered(asked["options"], answer)
            self._thread.you(answer, [name for name, _ in uploads])
        prompt = answer + _attachments.block("", paths)
        if state.get("unstarted"):
            return self._send(state, f"{state['command']}{self._extra[0]}\n\n{prompt}", session_id=session)
        return self._send(state, prompt, resume=session)

    def _keep(self, session: str, words: str, uploads: list) -> tuple[int, dict] | None:
        """Keep a message for a running session; None when the session is not running."""
        with self._lock:
            state = self._state
            if not state or state["id"] != session or state["state"] != "running":
                return None
            if uploads:
                return 400, {"error": "files can be attached when the phase has ended"}
            joined = f"{state['later']}\n{words}" if state.get("later") else words
            if why := answer_problem(joined):
                return 400, {"error": why}
            state["later"] = joined
        self._changed()
        return 202, {"launch": self.state()}

    def drop(self, session: str) -> tuple[int, dict]:
        """Forget the message that was kept."""
        with self._lock:
            state = self._state
            if not state or state["id"] != session or not state.pop("later", None):
                return 409, {"error": "there is no message to remove"}
        self._changed()
        return 200, {"launch": self.state()}

    def _takes(self, state: dict) -> bool:
        """Whether a kept message may go by itself: the session committed its work and asks nothing. Otherwise the
        human reads what it ended with first, and sends the message or removes it."""
        session = state["id"]
        if state["state"] != "finished" or state["question"] or not all(check["ok"] for check in state["checks"]):
            return False
        try:
            return not self._gate_open(session) and self._over(session)
        except (OSError, _config.ConfigError, _runs.TooLarge):
            return False

    def _gate_open(self, session: str) -> bool:
        """A gate of the session still waits for the human; True when its files cannot be read."""
        try:
            runs = self.cfg.path("qa.runs")
            return "open" in (_gates.from_events_files(runs, session), _gates.from_journals(runs, session))
        except (OSError, _config.ConfigError):
            return True

    def _spawn(self, state: dict, prompt: str, **which: str) -> tuple[int, dict]:
        self.ticket = secrets.token_urlsafe(32)
        self._console.known += (self.ticket,)
        env = {"QR_PERMISSION_URL": self.settings.permission_url, "QR_PERMISSION_TICKET": self.ticket}
        spec = RunSpec(plugin_dir=str(PLUGIN), mcp_config=mcp_config(env), permission_prompt_tool=APPROVE,
                       allowed_tools=(ASK_OWNER, *self.settings.allowed_tools), **which)
        phase = self._phase_of(state, "resume" in which)
        with self._lock:
            _sessions.begin(state["sessions"], phase, state["id"])
            self._cost = 0.0
        run = ClaudeRun(spec, prompt, str(self.cfg.root), lambda item: self._hear(state, item),
                        command=self.settings.command, env=child_env(os.environ, self.settings.pass_env))
        with self._lock:
            self._run = run
        self._changed()
        return 202, {"launch": self.state()}

    def _phase_of(self, state: dict, resumed: bool) -> str:
        """The phase a session is about to work on: that of the session it resumes, else the one after the last the
        run committed."""
        if resumed and state["sessions"]:
            return state["sessions"][-1]["phase"]
        if automates(self._arguments):
            return "Automate"
        try:
            done = _checks.reached(self.cfg, _runs.run_of(self.cfg, self.key))
        except (OSError, _config.ConfigError, _runs.TooLarge):
            done = 0
        return _phases.NAMES[min(done, len(_phases.NAMES) - 1)]

    def _recorded(self, session: str) -> tuple[list[dict], str]:
        """The run's recorded rows, and the phase the session committed."""
        try:
            closed = _checks.closed_by(self.cfg, session)
            events = _runs.get_events(self.cfg, _runs.run_of(self.cfg, session)) or []
        except (OSError, _config.ConfigError, _runs.TooLarge):
            return [], ""
        return events, _phases.NAMES[closed - 1] if closed else ""

    def request_permission(self, tool: str, given: dict) -> dict:
        """Wait for the human to allow or deny one tool call of the running session."""
        event, decision, request = threading.Event(), [], secrets.token_hex(8)
        with self._lock:
            state = self._state
            if not state or state["state"] != "running" or len(self._waiting) >= MAX_WAITING:
                return {"allow": False, "message": "no run can ask now"}
            if state["allow_all"]:
                return {"allow": True, "message": ""}
            self._waiting[request] = (event, decision)
            state["permissions"].append({"id": request, "tool": tool, "input": given})
        self._changed()
        event.wait(self.settings.permission_timeout)
        with self._lock:
            del self._waiting[request]
            state["permissions"] = [entry for entry in state["permissions"] if entry["id"] != request]
        self._changed()
        if not decision:
            return {"allow": False, "message": "nobody answered the permission request"}
        return {"allow": decision[0], "message": "" if decision[0] else "the human denied this"}

    def decide(self, session: str, request: str, allow: bool, every: bool = False) -> tuple[int, dict]:
        """``every`` with ``allow``: also what waits now and what this session asks from now on."""
        with self._lock:
            waiting = self._waiting.get(request)
            if not waiting or waiting[1] or self._state["id"] != session:
                return 409, {"error": "that request is not waiting"}
            if every and allow:
                self._state["allow_all"] = True
                answered = [entry for entry in self._waiting.values() if not entry[1]]
            else:
                answered = [waiting]
            for event, decision in answered:
                decision.append(allow)
                event.set()
        self._changed()
        return 200, {}

    def stop(self) -> None:
        with self.slot, self._lock:    # so that it is not taken from the queue meanwhile
            queued = self.queued
            if queued:
                self._pending = None
                _unqueue(self._state, "Removed from the queue before it started.")
                if self._state["question"]:
                    self._thread.unanswered()
            run = None if queued else self._run
        if queued:
            self._changed()
        if run is not None:
            run.stop()

    def _hear(self, state: dict, item: dict) -> None:
        if item["type"] == "subscription_limits":
            with self._lock:
                self.limits.update({name: item[name] for name in self.limits if item.get(name)})
            return
        with self._lock:
            state["heard"] = time.time()    # the page says when a running session has gone quiet
            news = self._console.hear(item)
            self._threaded(item)
            if item["type"] == "outcome":
                self._cost = item.get("cost_usd") or 0.0
        if item["type"] != "outcome":
            self._step(state, item)
            if news and item.get("kind") not in ("tool_use", "tool_result"):    # _step tells about those
                self._changed()
            return
        ended = item["outcome"]
        if ended == "result":
            ended = "finished" if item.get("subtype") == "success" else "failed"
        elif ended == "exit":
            ended = "failed"
        checks = self._checked(state["id"]) if ended == "finished" else []    # before anyone sees it finished
        events, phase = self._recorded(state["id"])
        with self._lock:
            _sessions.end(state["sessions"], ended, self._console.model, self._cost, events, phase)
            state["checks"] = checks
            state.update(state=ended, message=item.get("message") or item.get("subtype") or "", ended=time.time())
            self.ticket = ""
            for event, decision in self._waiting.values():    # nobody is left to act on an answer
                decision.append(False)
                event.set()
            # The session did nothing with the answer (it did not start, or hit a limit): the question still waits.
            if ended != "finished" and self._answered and self._answered[1] == len(state["steps"]) + state["hidden"]:
                if not state["question"] and self._answered[0]:
                    state["question"] = self._answered[0]
                    self._thread.unanswered()
            if ended == "finished" and not state["question"] and (found := choices(state["message"])):
                state.update(question=found, asked=time.time())
            for step in state["steps"]:
                if step["state"] == "running":
                    step.update(state="interrupted", ended=time.time())
        words = state.get("later", "")
        words = words if words and self._takes(state) else ""
        if not self._go_on(state, words):
            self._changed()
            if words:
                self.answer(state["id"], words)
        self.ended()

    def _threaded(self, item: dict) -> None:
        """Add one item of the run's output to the conversation. A subagent's words are its own business."""
        if item["type"] == "outcome":
            self._thread.stopped()
            return
        if item["type"] != "event":
            return
        kind, payload, sub = item["kind"], item["payload"], bool(item.get("parent_tool_use_id"))
        if kind == "text" and not sub:
            self._thread.said(payload["text"])
        elif kind == "tool_use" and payload["name"] == ASK_OWNER and not sub:
            self._thread.said(str(payload["input"].get("question") or ""))
        elif kind == "tool_use":
            self._thread.call(payload["tool_use_id"], payload["name"], detail(payload["name"], payload["input"]))
        elif kind == "tool_result":
            self._thread.result(payload["tool_use_id"], bool(payload["is_error"]))

    def _checked(self, session: str) -> list[dict]:
        """The server's checks of the phase the session worked on."""
        try:
            return _checks.run(self.cfg, _runs.run_of(self.cfg, session))
        except (OSError, _config.ConfigError, _runs.TooLarge) as error:
            return [{"name": "phase checks", "ok": False, "detail": f"they could not run: {error}"}]

    def _step(self, state: dict, item: dict) -> None:
        kind, payload = item.get("kind"), item.get("payload") or {}
        with self._lock:
            if kind == "tool_use":
                if payload["name"] == ASK_OWNER and not item.get("parent_tool_use_id"):    # not a subagent's
                    self._asking[payload["tool_use_id"]] = payload["input"]
                state["steps"].append({"id": payload["tool_use_id"], "parent": item.get("parent_tool_use_id") or "",
                                       "name": "ask_owner" if payload["name"] == ASK_OWNER else payload["name"],
                                       "detail": detail(payload["name"], payload["input"]),
                                       "state": "running", "started": time.time(), "ended": None})
                _sessions.call(state["sessions"], payload["tool_use_id"], payload["name"],
                               detail(payload["name"], payload["input"]))
                if len(state["steps"]) > MAX_STEPS:
                    del state["steps"][0]
                    state["hidden"] += 1
            else:
                if kind == "tool_result":
                    _sessions.result(state["sessions"], payload.get("tool_use_id"), bool(payload["is_error"]))
                step = next((step for step in state["steps"] if step["id"] == payload.get("tool_use_id")), None)
                if kind != "tool_result" or step is None:
                    return
                step.update(state="failed" if payload["is_error"] else "done", ended=time.time())
                asked = self._asking.pop(payload["tool_use_id"], None)
                if asked and not payload["is_error"]:
                    state["question"] = {"question": str(asked.get("question") or ""),
                                         "options": [str(option) for option in asked.get("options") or []]}
                    state["asked"] = time.time()
        self._changed()

    def _changed(self) -> None:
        self.persist()
        self.publish({"runs": [], "documents": False, "launch": True})
