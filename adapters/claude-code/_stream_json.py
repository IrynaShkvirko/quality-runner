"""Reads what ``claude -p --output-format stream-json`` prints: one JSON object per line.

Adapted from jarvis-agent, ``engine/src/infrastructure/claude/stream-json.ts`` at commit 741cd75,
Copyright (c) 2026 Ivan Lapa, MIT License (THIRD_PARTY_NOTICES.md).

``LineSplitter`` turns chunks of output into lines; ``parse_line`` turns one line into a list of dicts, each with a
``type``: ``event`` (something to show), ``session`` (the session id), ``usage`` (one assistant message's tokens),
``outcome`` (how the run ended) or ``subscription_limits``. ``parse_line`` never raises: the output is not ours, so an
unknown or broken line becomes a ``system`` event.
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone

TOOL_RESULT_LIMIT = 64 * 1024
TRUNCATED_MARKER = "\n[truncated]"
RATE_LIMIT = re.compile(r"usage limit|limit reached|rate.?limit", re.I)


class LineSplitter:
    """Splits a text stream into complete lines; the tail waits for its newline (or ``flush``)."""

    def __init__(self) -> None:
        self._tail = ""

    def push(self, chunk: str) -> list[str]:
        *lines, self._tail = (self._tail + chunk).split("\n")
        return [line.rstrip("\r") for line in lines if line.strip()]

    def flush(self) -> list[str]:
        rest, self._tail = self._tail.strip(), ""
        return [rest] if rest else []


def _dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value: object) -> list:
    return value if isinstance(value, list) else []


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _finite(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _number(value: object) -> float:
    """A positive finite number, else 0."""
    return value if _finite(value) and value > 0 else 0


def _event(kind: str, parent: dict, **payload: object) -> dict:
    return {"type": "event", "kind": kind, **parent, "payload": payload}


def _usage(value: object) -> dict:
    usage = _dict(value)
    return {"input": _number(usage.get("input_tokens")), "output": _number(usage.get("output_tokens")),
            "cache_read": _number(usage.get("cache_read_input_tokens")),
            "cache_write": _number(usage.get("cache_creation_input_tokens"))}


def _model_usage(value: object) -> dict:
    """``modelUsage`` maps a model id to camelCase counters. The field names follow the Agent SDK's type and are not
    verified against a recorded run; anything else reads as zeros."""
    totals = {}
    for model, raw in _dict(value).items():
        entry = _dict(raw)
        totals[model] = {"input": round(_number(entry.get("inputTokens"))),
                         "output": round(_number(entry.get("outputTokens"))),
                         "cache_read": round(_number(entry.get("cacheReadInputTokens"))),
                         "cache_write": round(_number(entry.get("cacheCreationInputTokens"))),
                         "cost_usd": _number(entry.get("costUSD"))}
    return totals


def _flatten(content: object) -> str:
    """Tool result content is a string or a list of blocks; only text survives."""
    if isinstance(content, str):
        return content
    parts = []
    for block in _list(content):
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict):
            text = block.get("text")
            parts.append(text if isinstance(text, str) else f"[{_text(block.get('type')) or 'block'}]")
    return "\n".join(part for part in parts if part)


def _truncate(text: str) -> str:
    return text if len(text) <= TOOL_RESULT_LIMIT else text[:TOOL_RESULT_LIMIT] + TRUNCATED_MARKER


def _message(line: dict, parent: dict) -> list[dict]:
    message = _dict(line.get("message"))
    found = []
    for block in _list(message.get("content")):
        block = _dict(block)
        kind = block.get("type")
        if line["type"] == "assistant":
            if kind == "text" and _text(block.get("text")):
                found.append(_event("text", parent, text=block["text"]))
            elif kind == "tool_use" and _text(block.get("id")) and _text(block.get("name")):
                found.append(_event("tool_use", parent, tool_use_id=block["id"], name=block["name"],
                                    input=_dict(block.get("input"))))
        elif kind == "tool_result" and _text(block.get("tool_use_id")):
            found.append(_event("tool_result", parent, tool_use_id=block["tool_use_id"],
                                content=_truncate(_flatten(block.get("content"))),
                                is_error=block.get("is_error") is True))
    message_id = _text(message.get("id"))
    if line["type"] == "assistant" and message_id and isinstance(message.get("usage"), dict):
        # One message spans several lines: the reader keeps one usage per message id.
        found.append({"type": "usage", "message_id": message_id, "usage": _usage(message["usage"])})
    return found


def _result(line: dict, parent: dict) -> list[dict]:
    subtype = _text(line.get("subtype")) or "unknown"
    is_error = line.get("is_error") is True
    text = _text(line.get("result"))
    totals = {"turns": round(_number(line.get("num_turns"))), "cost_usd": _number(line.get("total_cost_usd")),
              "usage": _usage(line.get("usage"))}
    message = {"message": text} if text else {}
    found = [_event("result", parent, subtype=subtype, is_error=is_error,
                    duration_ms=round(_number(line.get("duration_ms"))), **totals,
                    **({"text": text} if text else {}))]
    if _text(line.get("session_id")):
        found.append({"type": "session", "session_id": line["session_id"]})
    if is_error and RATE_LIMIT.search(text):
        found.append({"type": "outcome", "outcome": "rate_limited", "message": text})
    else:
        found.append({"type": "outcome", "outcome": "result", "subtype": subtype, **message, **totals,
                      "model_usage": _model_usage(line.get("modelUsage"))})
    return found


def _window(raw: object) -> dict | None:
    window = _dict(raw)
    utilization, resets_at = window.get("utilization"), window.get("resetsAt")
    if not _finite(utilization) or utilization < 0 or not _number(resets_at):
        return None
    try:
        resets = datetime.fromtimestamp(resets_at, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None
    return {"utilization": utilization, "resets_at": resets.isoformat(),
            "status": _text(window.get("status")) or "unknown"}


def _rate_limit(line: dict, observed_at: datetime) -> list[dict]:
    """The subscription's windows: 5 hours and 7 days."""
    info = _dict(line.get("rate_limit_info"))
    unified = _dict(info.get("unifiedWindows"))
    windows = {name: _window(unified.get(name)) for name in ("five_hour", "seven_day")}
    # Without `unifiedWindows` the top level describes the one window named by `rateLimitType`.
    named = _text(info.get("rateLimitType"))
    if named in windows and windows[named] is None:
        windows[named] = _window(info)
    if not any(windows.values()):
        return [_event("system", {}, subtype="rate_limit_event")]
    return [{"type": "subscription_limits", **windows, "observed_at": observed_at.isoformat()}]


def parse_line(raw: str, now: datetime | None = None) -> list[dict]:
    """One line of output as a list of dicts (module docstring)."""
    try:
        line = json.loads(raw)
    except (ValueError, RecursionError):
        line = None
    if not isinstance(line, dict):
        return [_event("system", {}, subtype="unparsed_line", message=raw[:500])]
    kind = _text(line.get("type")) or "unknown"
    parent = {"parent_tool_use_id": line["parent_tool_use_id"]} if _text(line.get("parent_tool_use_id")) else {}
    if kind in ("assistant", "user"):
        return _message(line, parent)
    if kind == "result":
        return _result(line, parent)
    if kind == "rate_limit_event":
        return _rate_limit(line, now or datetime.now(timezone.utc))
    if kind == "system":
        subtype = _text(line.get("subtype")) or "system"
        model = _text(line.get("model"))
        found = [_event("system", parent, subtype=subtype, **({"message": f"model {model}"} if model else {}))]
        if subtype == "init" and _text(line.get("session_id")):
            found.append({"type": "session", "session_id": line["session_id"]})
        return found
    return [_event("system", parent, subtype=kind)]
