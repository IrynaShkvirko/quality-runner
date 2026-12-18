"""Claude Code hook payloads (what Claude Code sends the adapter, before normalize.py turns it into an event)."""
from __future__ import annotations

SESSION = "sess-1"


def hook(event_name: str, session_id: str = SESSION, **fields) -> dict:
    return {"hook_event_name": event_name, "session_id": session_id, **fields}


def stop(session_id: str = SESSION, **fields) -> dict:
    return hook("Stop", session_id, **fields)


def session_end(session_id: str = SESSION, reason: str = "exit", **fields) -> dict:
    return hook("SessionEnd", session_id, reason=reason, **fields)


def pre_tool_use(tool_name: str, tool_input: dict | None = None, session_id: str = SESSION, cwd=None,
                 agent_type: str | None = None, agent_id: str = "agent-1", **fields) -> dict:
    payload = hook("PreToolUse", session_id, tool_name=tool_name, tool_input=tool_input or {}, **fields)
    if cwd is not None:
        payload["cwd"] = str(cwd)
    if agent_type:
        payload |= {"agent_type": agent_type, "agent_id": agent_id}
    return payload


def post_tool_use(tool_name: str, tool_input: dict | None = None, tool_response=None, session_id: str = SESSION,
                  cwd=None, **fields) -> dict:
    payload = hook("PostToolUse", session_id, tool_name=tool_name, tool_input=tool_input or {}, **fields)
    if tool_response is not None:
        payload["tool_response"] = tool_response
    if cwd is not None:
        payload["cwd"] = str(cwd)
    return payload
