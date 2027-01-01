"""Runs one headless ``claude`` process: start it, send it text, stop it. Resuming is ``RunSpec(resume=...)``.

The listener gets every item of ``_stream_json.parse_line`` in order, then the final ``outcome``. It is called from the
runner's reading thread; an exception in it is logged and the run goes on. The final outcome is what ``wait`` returns:
``result``, ``rate_limited``, ``stopped``, or ``exit`` (the process ended or never started, with a ``message``).

The child gets an allowlist of environment variables, so a secret of the calling process (the UI server's token) does
not reach the agent unless the caller names it.
"""
from __future__ import annotations

import json
import logging
import os
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Iterable, Mapping, Sequence

from _cli_args import RunSpec, build_run_args
from _stream_json import parse_line

# Listed by name, not by prefix: a future QUALITY_RUNNER_* secret must not be inherited by accident.
INHERITED = (
    "PATH", "HOME", "LANG", "LC_ALL", "TERM", "USER", "SHELL", "TMPDIR", "CLAUDE_CONFIG_DIR",
    "QUALITY_RUNNER_CONFIG", "QUALITY_RUNNER_HOME", "QA_RUN_EVENTS_DIR", "QA_STOP_GATE_STATE", "QA_SKEPTIC_DIR",
    "QA_HYGIENE_STATE", "QA_CLAUDE_PROJECTS",
)
STDERR_TAIL_CHARS = 4096
KILL_GRACE_SECONDS = 5.0
LINGER_SECONDS = 60.0    # how long a process may stay, quiet, after its result

log = logging.getLogger(__name__)


def child_env(source: Mapping[str, str], extra: Iterable[str] = ()) -> dict[str, str]:
    """The inherited variables, plus those named in ``extra`` (e.g. a token the config's ``secret_env`` names)."""
    return {name: source[name] for name in (*INHERITED, *extra) if name in source}


class ClaudeRun:
    """One process. It starts when the object is made; ``wait`` or ``stop`` ends it."""

    def __init__(self, spec: RunSpec, prompt: str, cwd: str, listener: Callable[[dict], None],
                 command: Sequence[str] = ("claude",), env: Mapping[str, str] | None = None,
                 redact: Callable[[str], str] = lambda text: text, grace: float = KILL_GRACE_SECONDS,
                 linger: float = LINGER_SECONDS) -> None:
        self._listener = listener
        self._redact = redact
        self._grace = grace
        self._linger = linger
        self._quiet_since: float | None = None    # set by the result, moved by whatever comes after it
        self._open_calls: set[str] = set()
        self._input_lock = threading.Lock()
        self._done = threading.Event()
        self._stop_requested = False
        self._outcome: dict | None = None
        self._stderr_tail = ""
        self._process: subprocess.Popen | None = None
        try:
            # Its own process group, so that stop() also reaches what claude started (MCP servers, shells).
            self._process = subprocess.Popen(
                [*command, *build_run_args(spec)], cwd=cwd, env=child_env(os.environ) if env is None else dict(env),
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                encoding="utf-8", errors="replace", start_new_session=True)
        except OSError as error:
            self._finish({"type": "outcome", "outcome": "exit", "code": None,
                          "message": f"Cannot start {command[0]!r}: {error} (is it installed and on PATH?)"})
            return
        self._readers = [threading.Thread(target=target, daemon=True)
                         for target in (self._read_stdout, self._read_stderr)]
        for reader in self._readers:
            reader.start()
        threading.Thread(target=self._watch, daemon=True).start()
        self.send(prompt)

    def send(self, text: str) -> bool:
        """Write one user message. False when the run no longer takes input."""
        message = {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": text}]}}
        with self._input_lock:
            if self._process is None or self._process.stdin.closed:
                return False
            try:
                self._process.stdin.write(json.dumps(message) + "\n")
                self._process.stdin.flush()
            except (OSError, ValueError):
                return False
        return True

    def wait(self, timeout: float | None = None) -> dict | None:
        """The final outcome, or None if the run is still going after ``timeout`` seconds."""
        return self._outcome if self._done.wait(timeout) else None

    def stop(self) -> dict | None:
        """Terminate the run, kill it if it does not end within the grace time, and return the outcome."""
        if not self._done.is_set():
            self._stop_requested = True
            self._signal(signal.SIGTERM)
            if not self._done.wait(self._grace):
                self._signal(getattr(signal, "SIGKILL", signal.SIGTERM))
        return self.wait(self._grace * 2)

    def _signal(self, number: int) -> None:
        try:
            if hasattr(os, "killpg"):
                os.killpg(self._process.pid, number)
            else:
                self._process.send_signal(number)
        except (ProcessLookupError, PermissionError):
            pass  # already gone

    def _end_input(self) -> None:
        with self._input_lock:
            try:
                self._process.stdin.close()
            except OSError:
                pass  # the process closed its end first

    def _emit(self, item: dict) -> None:
        try:
            self._listener(item)
        except Exception:
            log.exception("run listener failed on %s", item.get("type"))

    def _read_stdout(self) -> None:
        for line in self._process.stdout:
            if not line.strip():
                continue
            for item in parse_line(line.rstrip("\r\n")):
                if item["type"] == "outcome":
                    self._outcome = item  # held back: it is final only when the process has ended
                    self._quiet_since = time.monotonic()
                    self._end_input()
                else:
                    self._note(item)
                    self._emit(item)

    def _note(self, item: dict) -> None:
        """Keep track of what is still at work after the result: a background subagent goes on printing."""
        kind = item.get("kind")
        if kind == "tool_use":
            self._open_calls.add(item["payload"]["tool_use_id"])
        elif kind == "tool_result":
            self._open_calls.discard(item["payload"]["tool_use_id"])
        if self._quiet_since is not None and kind in ("text", "tool_use", "tool_result"):
            self._quiet_since = time.monotonic()

    def _exit_code(self) -> int:
        """Wait for the process to end. One that gave its result and stays, quiet, is ended: something it started
        (a dev server, a watcher) keeps it alive, and the session would count as running for good."""
        while True:
            try:
                return self._process.wait(0.2)
            except subprocess.TimeoutExpired:
                since = self._quiet_since
                if since is None or self._open_calls or time.monotonic() - since < self._linger:
                    continue
                log.warning("claude did not exit after its result; ending it")
                self._signal(signal.SIGTERM)
                try:
                    return self._process.wait(self._grace)
                except subprocess.TimeoutExpired:
                    self._signal(getattr(signal, "SIGKILL", signal.SIGTERM))
                    return self._process.wait()

    def _read_stderr(self) -> None:
        for line in self._process.stderr:
            self._stderr_tail = (self._stderr_tail + self._redact(line))[-STDERR_TAIL_CHARS:]

    def _watch(self) -> None:
        code = self._exit_code()
        for reader in self._readers:
            reader.join(self._grace)
        if any(reader.is_alive() for reader in self._readers):
            # Something claude started still holds the pipes.
            self._signal(getattr(signal, "SIGKILL", signal.SIGTERM))
            for reader in self._readers:
                reader.join(self._grace)
        self._end_input()
        if self._outcome is not None:    # the turn was over, whatever ended the process
            outcome = self._outcome
        elif self._stop_requested:
            outcome = {"type": "outcome", "outcome": "stopped"}
        else:
            how = f"was killed by signal {-code}" if code < 0 else f"exited with code {code}"
            tail = self._stderr_tail.strip()
            outcome = {"type": "outcome", "outcome": "exit", "code": code,
                       "message": f"claude {how} without a result" + (f": {tail}" if tail else "")}
        self._finish(outcome)

    def _finish(self, outcome: dict) -> None:
        self._outcome = outcome
        self._emit(outcome)
        self._done.set()
