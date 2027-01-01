"""Normalized events: the JSON an adapter hands to a gate or recorder on stdin (docs/event-schema.md).

Every factory returns a plain dict; keyword arguments add or override envelope fields (`ts=`, `text=`,
`transcript_path=`, `data={...}`), so a test names only what its case is about.
"""
from __future__ import annotations

from pathlib import Path

SESSION = "sess-1"


def event(kind: str, cwd: str | Path, session_id: str = SESSION, **fields) -> dict:
    return {"kind": kind, "session_id": session_id, "cwd": str(cwd), **fields}


def session_start(cwd, session_id: str = SESSION, source: str = "startup", **fields) -> dict:
    return event("session.start", cwd, session_id, data={"source": source, **fields.pop("data", {})}, **fields)


def prompt(cwd, text: str, session_id: str = SESSION, **fields) -> dict:
    return event("prompt", cwd, session_id, text=text, **fields)


def turn_end(cwd, session_id: str = SESSION, **fields) -> dict:
    return event("turn.end", cwd, session_id, **fields)


def tool(name: str, tool_kind: str, tool_input: dict | None = None, **extra) -> dict:
    """The `tool` block: name, kind, input (+ output / error)."""
    return {"name": name, "kind": tool_kind, "input": tool_input or {}, **extra}


def tool_before(cwd, name: str, tool_kind: str, tool_input: dict | None = None, actor: str | None = "main",
                session_id: str = SESSION, **fields) -> dict:
    """actor=None leaves the field out (it then defaults to main in the scripts)."""
    who = {} if actor is None else {"actor": actor}
    return event("tool.before", cwd, session_id, **who, tool=tool(name, tool_kind, tool_input), **fields)


def tool_after(cwd, name: str, tool_kind: str, tool_input: dict | None = None, actor: str | None = "main",
               session_id: str = SESSION, output=None, **fields) -> dict:
    who = {} if actor is None else {"actor": actor}
    extra = {} if output is None else {"output": output}
    return event("tool.after", cwd, session_id, **who, tool=tool(name, tool_kind, tool_input, **extra), **fields)


def shell(cwd, command: str, actor: str = "main", session_id: str = SESSION, **fields) -> dict:
    return tool_before(cwd, "Bash", "shell", {"command": command}, actor=actor, session_id=session_id, **fields)
