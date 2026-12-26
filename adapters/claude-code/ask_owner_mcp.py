#!/usr/bin/env python3
"""An MCP server for a run started from the web app, with two tools.

``ask_owner`` is how the run asks its gate question. ``approve`` is offered only when the web app set
``QR_PERMISSION_URL``: the CLI calls it (``--permission-prompt-tool``) when a tool needs permission, and it waits for
what the human decides in the page. Anything that goes wrong is a denial.

``ask_owner`` changes nothing by itself. Calling it is what matters: the hooks see the call, run-events.py records a ``gate``
event with the question and its answers, and the gate-wait guard then blocks writes until the human answers.
Speaks MCP over stdio: one JSON-RPC message per line. Standard library only.

The ideas are adapted from jarvis-agent, ``engine/src/application/tasks/ask-owner.ts`` and
``engine/src/application/permissions/`` at commit 741cd75, Copyright (c) 2026 Ivan Lapa, MIT License.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import urllib.request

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
APPROVE = {
    "name": "approve",
    "description": "The permission prompt of a web-started run. The CLI calls it; do not call it yourself.",
    "inputSchema": {"type": "object", "properties": {"tool_name": {"type": "string"}, "input": {"type": "object"}},
                    "required": ["tool_name", "input"]},
}
MAX_INPUT = 64 * 1024    # what the page can show whole; nothing is approved unseen
WAIT = 31 * 60    # seconds: longer than the web app waits for the human
RECORDED = ("The question is recorded; the answer comes as the human's next message. Now end your turn, with the gate "
            "report as your last message.")


def _call(params: dict) -> dict:
    given = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
    question, options = given.get("question"), given.get("options")
    valid = isinstance(question, str) and question.strip() and isinstance(options, list) and options \
        and all(isinstance(option, str) and option.strip() for option in options)
    text = RECORDED if valid else "ask_owner needs a question and at least one answer in options"
    return {"content": [{"type": "text", "text": text}], "isError": not valid}


def _decide(given: dict) -> dict:
    """What the CLI expects from a permission prompt: allow with the input, or deny with a reason."""
    tool, asked = given.get("tool_name"), given.get("input")
    if not isinstance(tool, str) or not isinstance(asked, dict):
        return {"behavior": "deny", "message": "not a permission request"}
    body = json.dumps({"tool": tool, "input": asked}).encode()
    if len(body) > MAX_INPUT:
        return {"behavior": "deny", "message": "too large to show to the human: do it in smaller steps"}
    request = urllib.request.Request(os.environ["QR_PERMISSION_URL"], data=body, headers={
        "Authorization": f"Bearer {os.environ.get('QR_PERMISSION_TICKET', '')}", "Content-Type": "application/json"})
    try:
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))    # the server is on this machine
        with direct.open(request, timeout=WAIT) as response:
            decided = json.load(response)
        if decided["allow"] is True:
            return {"behavior": "allow", "updatedInput": asked}
        return {"behavior": "deny", "message": str(decided.get("message") or "denied")}
    except (OSError, ValueError, KeyError, TypeError):
        return {"behavior": "deny", "message": "the web app could not be asked"}


def _approve(params: dict) -> dict:
    given = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
    return {"content": [{"type": "text", "text": json.dumps(_decide(given))}]}


def _offered() -> dict:
    """Tool name -> (description, handler)."""
    tools = {TOOL["name"]: (TOOL, _call)}
    if os.environ.get("QR_PERMISSION_URL"):
        tools[APPROVE["name"]] = (APPROVE, _approve)
    return tools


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
        return {**reply, "result": {"tools": [tool for tool, _ in _offered().values()]}}
    if method == "tools/call" and params.get("name") in _offered():
        return {**reply, "result": _offered()[params["name"]][1](params)}
    return {**reply, "error": {"code": -32601, "message": "not supported"}}


def main() -> int:
    writing = threading.Lock()

    def serve(message: dict) -> None:
        reply = answer(message)
        if reply is not None:
            with writing:
                print(json.dumps(reply), flush=True)

    for line in sys.stdin:
        try:
            message = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(message, dict):
            continue
        params = message.get("params")
        if isinstance(params, dict) and params.get("name") == APPROVE["name"]:    # its wait must not block the rest
            threading.Thread(target=serve, args=(message,), daemon=True).start()
        else:
            serve(message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
