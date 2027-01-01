"""The event list of the started session, for the web app's Console page: what was said, each tool call with its input
and result, and the tokens. Kept in memory for the last started session only.

Secrets are masked before anything is stored: by the key they sit under, by the shape of the text and by value for
what the server passed to the session. A secret that looks like any other word, in a tool's output, cannot be
recognised.
"""
from __future__ import annotations

import json
import re
import time

MAX_EVENTS = 300
MAX_TEXT = 4000
MASK = "«…»"
SECRET_KEY = re.compile(r"(?i)pass(word|wd)?$|secret|token$|api[_-]?key|authorization|cookie|credential")
# Narrower than the telemetry's patterns (``run-events.py``): those also hide any long path or commit id.
SECRET = re.compile(
    r"eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]+|Bearer\s+[^\s\"']+|\b(?:sk|pk|rk)_(?:live|test)_\w+"
    r"|\b(?:gh[pousr]_\w{16,}|github_pat_\w{20,}|sk-[\w-]{16,}|AKIA[0-9A-Z]{16}|xox[abpr]-[\w-]{10,})"
    r"|(?<=://)[^/\s:@]+:[^/\s@]+(?=@)"
    r"|(?i:--?(?:password|token|secret|api[_-]?key)[ =]+)[^\s\"']+"
    r"|(?i:(?:password|passwd|token|secret|api[_-]?key)[\"']?\s*[:=]\s*[\"']?)[^\s\"',}]+"
    r"|\b(?=[A-Za-z0-9+]*\d)(?=[A-Za-z0-9+]*[A-Z])(?=[A-Za-z0-9+]*[a-z])[A-Za-z0-9+]{40,}={0,2}")
NOISE = ("thinking_tokens", "hook_started", "hook_progress", "hook_response")    # many, and say nothing
COUNTS = ("input", "output", "cache_read", "cache_write")


class Console:
    def __init__(self, known: tuple[str, ...] = ()) -> None:
        self.known = tuple(value for value in known if len(value) >= 6)
        self.events: list[dict] = []
        self.dropped = 0
        self.model = ""
        self.sends = 0
        self.totals = {"turns": 0, "duration_ms": 0, "cost_usd": 0.0, **dict.fromkeys(COUNTS, 0)}
        self._tools: dict[str, dict] = {}
        self._usage: dict[str, dict] = {}    # of the turn going on, by message id

    def mask(self, text: str) -> str:
        for value in self.known:
            text = text.replace(value, MASK)
        return SECRET.sub(MASK, text)

    def _text(self, text: str) -> str:
        text = self.mask(text)    # before the cut, so that no half of a secret stays
        return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "\n[truncated]"

    def _hidden(self, value: object) -> object:
        if isinstance(value, dict):
            return {key: MASK if SECRET_KEY.search(str(key)) else self._hidden(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self._hidden(item) for item in value]
        return self.mask(value) if isinstance(value, str) else value

    def _add(self, kind: str, **fields: object) -> dict:
        event = {"seq": self.dropped + len(self.events), "at": time.time(), "kind": kind, **fields}
        self.events.append(event)
        if len(self.events) > MAX_EVENTS:
            del self.events[0]
            self.dropped += 1
        return event

    def sent(self, text: str) -> None:
        self.sends += 1
        self._add("message", who="you", text=self._text(text))

    def hear(self, item: dict) -> bool:
        """Take one item of the run's output. True when the page has something new to show."""
        if item["type"] == "usage":
            self._usage[item["message_id"]] = item["usage"]
            return False
        if item["type"] == "outcome":
            self._end(item)
            return True
        if item["type"] != "event":
            return False
        kind, payload = item["kind"], item["payload"]
        if kind == "text":
            self._add("message", who="claude", text=self._text(payload["text"]))
        elif kind == "tool_use":
            given = json.dumps(self._hidden(payload["input"]), ensure_ascii=False, indent=2)
            self._tools[payload["tool_use_id"]] = self._add(
                "tool", name=payload["name"], input=self._text(given), output="", state="running", ms=None,
                sub=bool(item.get("parent_tool_use_id")))
        elif kind == "tool_result" and (call := self._tools.pop(payload["tool_use_id"], None)):
            call.update(output=self._text(payload["content"]), state="failed" if payload["is_error"] else "ok",
                        ms=round((time.time() - call["at"]) * 1000))
        elif kind == "system" and payload.get("subtype") not in NOISE:
            message = str(payload.get("message") or "")
            if message.startswith("model "):
                self.model = message.removeprefix("model ")
            self._add("system", text=self._text(f"{payload.get('subtype', '')} {message}".strip()))
        elif kind == "result":
            self._add("finished", failed=payload["is_error"],
                      text=f"{payload['subtype']} · {payload['turns']} turns · {payload['duration_ms'] / 1000:.1f} s")
            self.totals["duration_ms"] += payload["duration_ms"]
        else:
            return False
        return True

    def _end(self, outcome: dict) -> None:
        reported = outcome.get("usage") or {}
        for name in COUNTS:
            self.totals[name] += round(reported.get(name) or sum(row[name] for row in self._usage.values()))
        self._usage.clear()
        self.totals["turns"] += outcome.get("turns") or 0
        self.totals["cost_usd"] += outcome.get("cost_usd") or 0
        for call in self._tools.values():
            call["state"] = "stopped"
        self._tools.clear()
        if outcome["outcome"] != "result":
            self._add("error", text=self._text(f"{outcome['outcome']}: {outcome.get('message') or ''}".rstrip(": ")))

    def snapshot(self) -> dict:
        totals = dict(self.totals)
        for name in COUNTS:    # what the turn going on has used so far
            totals[name] += round(sum(row[name] for row in self._usage.values()))
        return {"events": [dict(event) for event in self.events], "dropped": self.dropped, "model": self.model,
                "sends": self.sends, **totals}
