"""Starts one phase session from the web app: ``/quality-runner:quality-runner {arguments}``, headless.

The arguments are the CLI's, checked by the skill's own ``run/run-args.py``. The browser chooses nothing else: what the
run may do comes from your agent settings, plus what you named when you started the server (``--allow-tool``). One run
at a time, because the phases share the run's files.
"""
from __future__ import annotations

import importlib.util
import os
import shlex
import threading
import uuid
from collections.abc import Callable
from pathlib import Path

import _common
import _config
from _cli_args import RunSpec
from _cli_runner import ClaudeRun, child_env

PLUGIN = Path(__file__).resolve().parents[1]
SKILL = "/quality-runner:quality-runner"
MAX_ARGUMENTS = 500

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

    def state(self) -> dict | None:
        with self._lock:
            return None if self._state is None else dict(self._state)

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
                                   "message": "", "resume": f"cd {shlex.quote(str(self.cfg.root))} && {resume}"}
        spec = RunSpec(plugin_dir=str(PLUGIN), session_id=session, allowed_tools=self.allowed_tools)
        run = ClaudeRun(spec, state["command"], str(self.cfg.root), lambda item: self._hear(state, item),
                        command=self.command, env=child_env(os.environ, self.pass_env))
        with self._lock:
            self._run = run
        self._changed()
        return 202, {"launch": self.state()}

    def stop(self) -> None:
        with self._lock:
            run = self._run
        if run is not None:
            run.stop()

    def _hear(self, state: dict, item: dict) -> None:
        if item["type"] != "outcome":
            return
        ended = item["outcome"]
        if ended == "result":
            ended = "finished" if item.get("subtype") == "success" else "failed"
        elif ended == "exit":
            ended = "failed"
        with self._lock:
            state.update(state=ended, message=item.get("message") or item.get("subtype") or "")
        self._changed()

    def _changed(self) -> None:
        self.publish({"runs": [], "documents": False, "launch": True})
