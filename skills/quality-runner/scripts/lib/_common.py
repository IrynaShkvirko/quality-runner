"""Helpers shared by the quality-runner scripts: exit codes, CLI parser, JSON output, normalized events.

Script contract (CONTRIBUTING.md):
  * ``--help`` documents usage and exit codes;
  * JSON on stdout, diagnostics on stderr;
  * exit 0 = pass, 2 = gate violation, other non-zero = usage / config / input errors;
  * a missing config, journal or input file is an error with a message, never a silent pass.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import traceback
from pathlib import Path

import _pyguard

_pyguard.require()   # before anything 3.12-only: an old Python stops with one line and exit 3, not a traceback

import _config  # noqa: E402

EXIT_OK = 0
EXIT_ERROR = 1        # unexpected internal error
EXIT_VIOLATION = 2    # gate violation (hooks block on it)
EXIT_CONFIG = 3       # config missing / invalid
EXIT_INPUT = 4        # input file or event missing / unreadable
EXIT_USAGE = 64       # bad command line (argparse's own 2 is remapped so that 2 always means "violation")

EXIT_EPILOG = """\
exit codes:
  0   pass
  2   gate violation (reason on stderr and in the JSON on stdout)
  3   config missing or invalid (quality-runner.toml; see --config / QUALITY_RUNNER_CONFIG)
  4   input file or event missing / unreadable
  64  usage error
  1   unexpected internal error
"""


class InputError(Exception):
    """A required input (file, event, journal) is missing or unreadable. Exit code 4."""


class UsageError(Exception):
    """Bad command line. Exit code 64."""


class Parser(argparse.ArgumentParser):
    """argparse with exit code 64 on usage errors (2 is reserved for gate violations)."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("formatter_class", argparse.RawDescriptionHelpFormatter)
        kwargs["epilog"] = (kwargs.get("epilog") or "") + ("\n" if kwargs.get("epilog") else "") + EXIT_EPILOG
        super().__init__(*args, **kwargs)

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        sys.exit(EXIT_USAGE)


def make_parser(prog: str, doc: str, usage: str | None = None) -> "Parser":
    """Parser whose description is the docstring's first paragraph and whose epilog is the rest + config help."""
    first, _, rest = (doc or "").strip().partition("\n\n")
    parser = Parser(prog=prog, description=first, usage=usage, epilog=(rest + "\n\n" if rest else "") + CONFIG_HELP)
    return parser


def split_config_arg(argv: list[str]) -> tuple[str | None, list[str]]:
    """Remove ``--config <file>`` / ``--config=<file>`` from argv (it can appear anywhere) and return it."""
    cfg, rest, i = None, [], 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--config":
            if i + 1 >= len(argv):
                raise UsageError("--config needs a file argument")
            cfg, i = argv[i + 1], i + 2
            continue
        if arg.startswith("--config="):
            cfg, i = arg.split("=", 1)[1], i + 1
            continue
        rest.append(arg)
        i += 1
    return cfg, rest


CONFIG_HELP = ("  --config FILE   path to quality-runner.toml (default: $QUALITY_RUNNER_CONFIG, then search upward\n"
               "                  from the current directory)\n")


def utc_now() -> str:
    """Now, UTC, to the second: 2026-12-14T10:49:51Z (the timestamp form of journals, events and logs)."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def slug(text: str, empty: str = "none", unicode: bool = False) -> str:
    """A path- and key-safe form of a name: runs of other characters become `-`. `unicode` keeps non-ASCII letters."""
    return re.sub(r"[^\w.-]+" if unicode else r"[^A-Za-z0-9._-]+", "-", text.strip()).strip("-") or empty


def emit(obj) -> None:
    """The one JSON document a script writes to stdout."""
    print(json.dumps(obj, ensure_ascii=False, indent=1, default=str))


def info(msg: str) -> None:
    print(msg, file=sys.stderr)


def verdict(gate: str, violations: list[str] | None = None, **extra) -> int:
    """Print the standard JSON result; stderr gets the reasons. Returns the exit code."""
    violations = violations or []
    emit({"gate": gate, "status": "violation" if violations else "pass", "violations": violations, **extra})
    for violation in violations:
        info(violation)
    return EXIT_VIOLATION if violations else EXIT_OK


def run(main, argv: list[str] | None = None) -> None:
    """Entry-point wrapper: map the exception classes to exit codes."""
    try:
        code = main(sys.argv[1:] if argv is None else argv)
    except _config.ConfigError as error:
        info(f"{Path(sys.argv[0]).name}: config error: {error}")
        code = EXIT_CONFIG
    except InputError as error:
        info(f"{Path(sys.argv[0]).name}: input error: {error}")
        code = EXIT_INPUT
    except UsageError as error:
        info(f"{Path(sys.argv[0]).name}: usage error: {error}")
        code = EXIT_USAGE
    except BrokenPipeError:
        code = EXIT_OK
    except KeyboardInterrupt:
        code = 130
    except Exception:       # noqa: BLE001 - last resort: never look like a pass
        traceback.print_exc()
        code = EXIT_ERROR
    sys.exit(code if code is not None else EXIT_OK)


def read_text(path: str | os.PathLike, what: str = "file") -> str:
    file_path = Path(path)
    if not file_path.is_file():
        raise InputError(f"{what} {file_path} does not exist")
    try:
        return file_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise InputError(f"{what} {file_path} is unreadable ({error})") from error


# ---------------------------------------------------------------------------------------------------
# Phase markers: P1..P6.
# ---------------------------------------------------------------------------------------------------
PHASE_RE = r"P[1-6]"
PHASE_ANY_RE = PHASE_RE


def norm_phase(token: str) -> str:
    """'P5' / 'p5' -> 'P5'."""
    return token.strip().upper()


# ---------------------------------------------------------------------------------------------------
# Normalized events (docs/event-schema.md). Gates read exactly this shape from stdin; an adapter
# (adapters/claude-code/normalize.py, or hand-written for another agent) produces it.
# ---------------------------------------------------------------------------------------------------
EVENT_KINDS = ("session.start", "session.end", "prompt", "tool.before", "tool.after", "tool.failed",
               "turn.end", "actor.start", "actor.end", "compact", "guard.block")
TOOL_KINDS = ("read", "write", "edit", "shell", "search", "spawn", "ask_human", "gate", "web", "mcp", "other")


class Event:
    def __init__(self, data: dict):
        self.raw = data
        self.kind = data.get("kind")
        self.session_id = str(data.get("session_id") or "").strip()
        self.cwd = data.get("cwd") or None
        self.actor = (data.get("actor") or "main").strip() or "main"
        self.actor_id = data.get("actor_id")
        self.ts = data.get("ts")
        self.text = data.get("text") or ""
        self.transcript_path = data.get("transcript_path") or None
        self.in_followup_stop = bool(data.get("continuation"))   # a Stop that follows a gate's own reminder
        tool = data.get("tool") or {}
        self.tool_name = tool.get("name") or ""
        self.tool_kind = tool.get("kind") or "other"
        self.tool_input = tool.get("input") or {}
        self.tool_output = tool.get("output")
        self.tool_error = tool.get("error")

    @property
    def is_main(self) -> bool:
        return self.actor == "main"

    @property
    def path(self) -> str:
        i = self.tool_input
        return str(i.get("path") or "")

    @property
    def command(self) -> str:
        return str(self.tool_input.get("command") or "")


def parse_event(raw: str) -> Event:
    try:
        data = json.loads(raw)
    except (ValueError, TypeError) as error:
        raise InputError(f"stdin is not a JSON normalized event ({error}); see docs/event-schema.md") from error
    if not isinstance(data, dict):
        raise InputError("normalized event must be a JSON object; see docs/event-schema.md")
    if data.get("kind") not in EVENT_KINDS:
        raise InputError(f"event.kind {data.get('kind')!r} is not one of {', '.join(EVENT_KINDS)}")
    return Event(data)


def read_event(stream=None, *, want: tuple[str, ...] | None = None) -> Event:
    raw = (stream or sys.stdin).read()
    if not raw.strip():
        raise InputError("stdin is empty: expected one normalized event (JSON); see docs/event-schema.md")
    event = parse_event(raw)
    if want and event.kind not in want:
        raise InputError(f"event.kind {event.kind!r}: this gate handles {', '.join(want)}")
    return event


def git_toplevel(path: str | os.PathLike | None) -> Path | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=path or None, capture_output=True,
                             text=True, timeout=5)
        top = out.stdout.strip()
        return Path(top) if out.returncode == 0 and top else None
    except Exception:  # noqa: BLE001
        return None


def current_branch(cwd: str | os.PathLike | None) -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=cwd or None, capture_output=True,
                             text=True, timeout=3)
        return out.stdout.strip() if out.returncode == 0 else None
    except Exception:  # noqa: BLE001
        return None
