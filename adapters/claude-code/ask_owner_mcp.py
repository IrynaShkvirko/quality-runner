#!/usr/bin/env python3
"""An MCP server with one tool, ``ask_owner``: how a run started from the web app asks its gate question.

The tool changes nothing by itself. Calling it is what matters: the hooks see the call, run-events.py records a ``gate``
event with the question and its answers, and the gate-wait guard then blocks writes until the human answers.
Speaks MCP over stdio: one JSON-RPC message per line. Standard library only.

The idea is adapted from jarvis-agent, ``engine/src/application/tasks/ask-owner.ts`` at commit 741cd75,
Copyright (c) 2026 Ivan Lapa, MIT License.
"""
from __future__ import annotations

import json
import sys

TOOL = {
    "name": "ask_owner",
    "description": "Ask the human the first decision of a phase gate, with the answers to choose from. Call it once, "
                   "when the gate report is ready, then end your turn with the report. Do not answer it yourself.",
    "inputSchema": {
        "type": "object",
        "properties": {"question": {"type": "string", "minLength": 1},
                       "options": {"type": "array", "items": {"type": "string", "minLength": 1}, "minItems": 1}},
        "required": ["question", "options"],
    },
}
RECORDED = ("The question is recorded; the answer comes as the human's next message. Now end your turn, with the gate "
            "report as your last message.")


def _call(params: dict) -> dict:
    given = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
    question, options = given.get("question"), given.get("options")
    valid = isinstance(question, str) and question.strip() and isinstance(options, list) and options \
        and all(isinstance(option, str) and option.strip() for option in options)
    text = RECORDED if valid else "ask_owner needs a question and at least one answer in options"
    return {"content": [{"type": "text", "text": text}], "isError": not valid}


def answer(message: dict) -> dict | None:
    """The reply to one message; None for a notification."""
    if "id" not in message:
        return None
    method, params = message.get("method"), message.get("params")
    params = params if isinstance(params, dict) else {}
    reply = {"jsonrpc": "2.0", "id": message["id"]}
    if method == "initialize":
        return {**reply, "result": {"protocolVersion": params.get("protocolVersion") or "2025-06-18",
                                    "capabilities": {"tools": {}},
                                    "serverInfo": {"name": "quality-runner", "version": "1"}}}
    if method == "ping":
        return {**reply, "result": {}}
    if method == "tools/list":
        return {**reply, "result": {"tools": [TOOL]}}
    if method == "tools/call" and params.get("name") == TOOL["name"]:
        return {**reply, "result": _call(params)}
    return {**reply, "error": {"code": -32601, "message": "not supported"}}


def main() -> int:
    for line in sys.stdin:
        try:
            message = json.loads(line)
        except (ValueError, RecursionError):
            continue
        reply = answer(message) if isinstance(message, dict) else None
        if reply is not None:
            print(json.dumps(reply), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
