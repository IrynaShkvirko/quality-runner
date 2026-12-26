"""Starts one phase session from the web app: ``/quality-runner:quality-runner {arguments}``, headless.

The arguments are the CLI's, checked by the skill's own ``run/run-args.py``. Apart from them the browser sends only the
answer to a question the run asked with ``ask_owner``, which resumes that session. What the
run may do comes from your agent settings, plus what you named when you started the server (``--allow-tool``). One run
at a time, because the phases share the run's files.

While it runs, each tool call is kept as a step: its name and a short label, never its full input or its result, which
may hold secrets. The exception is a permission request (``ask_permission``): the human sees the whole input of what
they are asked to allow.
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
from pathlib import Path

import _common
import _config
import _runs
from _claude import ASK_OWNER
from _cli_args import RunSpec
from _cli_runner import ClaudeRun, child_env

PLUGIN = Path(__file__).resolve().parents[1]
SKILL = "/quality-runner:quality-runner"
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


def problem(cfg: _config.Config, arguments: str) -> str:
    """Why these arguments cannot start a run, or ''."""
    if not arguments:
        return "give a ticket key, a pull request link or a feature name"
    if len(arguments) > MAX_ARGUMENTS or not arguments.isprintable():
        return f"one line of at most {MAX_ARGUMENTS} characters"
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


class Launcher:
    def __init__(self, cfg: _config.Config, publish: Callable[[dict], None]) -> None:
        self.cfg = cfg
        self.publish = publish
        self.command: tuple[str, ...] = ("claude",)
        self.allowed_tools: tuple[str, ...] = ()
        self.pass_env: tuple[str, ...] = ()
        self._lock = threading.Lock()
        self._run: ClaudeRun | None = None
        self._state: dict | None = None
        self._asking: dict[str, dict] = {}    # ask_owner calls that have no result yet
        self._answered: tuple[dict, int] | None = None    # the question just answered, and the steps before it
        self._arguments = ""    # of the last start: the next phase takes the same ones
        self.ask_permission = False    # off until the page can show a request
        self.permission_url = ""
        self.permission_timeout = PERMISSION_TIMEOUT
        # The run's own key to /api/permission. It only lets the caller ask: the answer takes the UI token.
        self.ticket = ""
        self._waiting: dict[str, tuple[threading.Event, list[bool]]] = {}

    def state(self) -> dict | None:
        with self._lock:
            if self._state is None:
                return None
            return {**self._state, "steps": [dict(step) for step in self._state["steps"]],
                    "permissions": list(self._state["permissions"])}

    def start(self, arguments: str) -> tuple[int, dict]:
        arguments = arguments.strip()
        why = problem(self.cfg, arguments)
        if why:
            return 400, {"error": why}
        session = str(uuid.uuid4())
        with self._lock:
            if self._state and self._state["state"] == "running":
                return 409, {"error": "a run is already going: stop it or wait for it to end"}
            resume = shlex.join(["claude", "--resume", session, "--plugin-dir", str(PLUGIN)])
            state = self._state = {"id": session, "command": f"{SKILL} {arguments}", "state": "running",
                                   "message": "", "question": None, "steps": [], "hidden": 0,
                                   "permissions": [],
                                   "resume": f"cd {shlex.quote(str(self.cfg.root))} && {resume}"}
            self._asking, self._answered, self._arguments = {}, None, arguments
        return self._spawn(state, state["command"], session_id=session)

    def next_phase(self, session: str) -> tuple[int, dict]:
        """Another phase of the same run, in a session of its own: the skill finds which one from the run's files."""
        with self._lock:
            state = self._state
            if not state or state["id"] != session or state["state"] != "finished":
                return 409, {"error": "there is no finished session to go on from"}
            if state["question"]:
                return 409, {"error": "answer its question first"}
            arguments = self._arguments
        why = _runs.next_phase_blocker(self.cfg, session)
        return (409, {"error": why}) if why else self.start(arguments)

    def answer(self, session: str, answer: str) -> tuple[int, dict]:
        """Send the human's answer, verbatim, into the session that asked: it is what closes the gate."""
        answer = answer.strip()
        why = answer_problem(answer)
        if why:
            return 400, {"error": why}
        with self._lock:
            state = self._state
            if not state or state["id"] != session or state["state"] == "running" or not state["question"]:
                return 409, {"error": "that question is not waiting for an answer"}
            self._answered = (state["question"], len(state["steps"]) + state["hidden"])
            state.update(state="running", message="", question=None)
        return self._spawn(state, answer, resume=session)

    def _spawn(self, state: dict, prompt: str, **which: str) -> tuple[int, dict]:
        env, prompt_tool = {}, ""
        if self.ask_permission:
            self.ticket = secrets.token_urlsafe(32)
            env = {"QR_PERMISSION_URL": self.permission_url, "QR_PERMISSION_TICKET": self.ticket}
            prompt_tool = APPROVE
        spec = RunSpec(plugin_dir=str(PLUGIN), mcp_config=mcp_config(env), permission_prompt_tool=prompt_tool,
                       allowed_tools=(ASK_OWNER, *self.allowed_tools), **which)
        run = ClaudeRun(spec, prompt, str(self.cfg.root), lambda item: self._hear(state, item),
                        command=self.command, env=child_env(os.environ, self.pass_env))
        with self._lock:
            self._run = run
        self._changed()
        return 202, {"launch": self.state()}

    def request_permission(self, tool: str, given: dict) -> dict:
        """Wait for the human to allow or deny one tool call of the running session."""
        event, decision, request = threading.Event(), [], secrets.token_hex(8)
        with self._lock:
            state = self._state
            if not state or state["state"] != "running" or len(self._waiting) >= MAX_WAITING:
                return {"allow": False, "message": "no run can ask now"}
            self._waiting[request] = (event, decision)
            state["permissions"].append({"id": request, "tool": tool, "input": given})
        self._changed()
        event.wait(self.permission_timeout)
        with self._lock:
            del self._waiting[request]
            state["permissions"] = [entry for entry in state["permissions"] if entry["id"] != request]
        self._changed()
        if not decision:
            return {"allow": False, "message": "nobody answered the permission request"}
        return {"allow": decision[0], "message": "" if decision[0] else "the human denied this"}

    def decide(self, session: str, request: str, allow: bool) -> tuple[int, dict]:
        with self._lock:
            waiting = self._waiting.get(request)
            if not waiting or waiting[1] or self._state["id"] != session:
                return 409, {"error": "that request is not waiting"}
            waiting[1].append(allow)
            waiting[0].set()
        return 200, {}

    def stop(self) -> None:
        with self._lock:
            run = self._run
        if run is not None:
            run.stop()

    def _hear(self, state: dict, item: dict) -> None:
        if item["type"] != "outcome":
            self._step(state, item)
            return
        ended = item["outcome"]
        if ended == "result":
            ended = "finished" if item.get("subtype") == "success" else "failed"
        elif ended == "exit":
            ended = "failed"
        with self._lock:
            state.update(state=ended, message=item.get("message") or item.get("subtype") or "")
            self.ticket = ""
            for event, decision in self._waiting.values():    # nobody is left to act on an answer
                decision.append(False)
                event.set()
            # The session did nothing with the answer (it did not start, or hit a limit): the question still waits.
            if ended != "finished" and self._answered and self._answered[1] == len(state["steps"]) + state["hidden"]:
                state["question"] = state["question"] or self._answered[0]
            for step in state["steps"]:
                if step["state"] == "running":
                    step.update(state="interrupted", ended=time.time())
        self._changed()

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
                if len(state["steps"]) > MAX_STEPS:
                    del state["steps"][0]
                    state["hidden"] += 1
            else:
                step = next((step for step in state["steps"] if step["id"] == payload.get("tool_use_id")), None)
                if kind != "tool_result" or step is None:
                    return
                step.update(state="failed" if payload["is_error"] else "done", ended=time.time())
                asked = self._asking.pop(payload["tool_use_id"], None)
                if asked and not payload["is_error"]:
                    state["question"] = {"question": str(asked.get("question") or ""),
                                         "options": [str(option) for option in asked.get("options") or []]}
        self._changed()

    def _changed(self) -> None:
        self.publish({"runs": [], "documents": False, "launch": True})
