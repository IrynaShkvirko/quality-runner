"""The conversation of a started run, kept from one phase session to the next: what you sent, what the agent wrote, and
its tool calls in between, gathered into one group of work. Secrets are masked before anything is kept. It is held in
memory and saved with the run (``_saved``); a new run starts it again.
"""
from __future__ import annotations

import time
from collections.abc import Callable

MAX_ITEMS = 1000
MAX_CALLS = 200      # of one group of work
MAX_TEXT = 8000


class Thread:
    def __init__(self, mask: Callable[[str], str], items: list[dict] | None = None) -> None:
        """``items``: a conversation saved before; what was running then got no result."""
        self._mask = mask
        self._items: list[dict] = list(items or [])
        self._calls: dict[str, dict] = {}
        self._seq = self._items[-1]["seq"] + 1 if self._items else 0
        for call in (call for item in self._items if item["kind"] == "work" for call in item["calls"]):
            if call["state"] == "running":
                call["state"] = "stopped"

    def mask_with(self, mask: Callable[[str], str]) -> None:
        """A new session has secrets of its own."""
        self._mask = mask

    def _add(self, kind: str, **fields: object) -> dict:
        item = {"seq": self._seq, "kind": kind, **fields}
        self._seq += 1
        self._items.append(item)
        del self._items[:-MAX_ITEMS]
        return item

    def _text(self, text: str) -> str:
        text = self._mask(text)    # before the cut, so that no half of a secret stays
        return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "\n[truncated]"

    def you(self, text: str, files: list[str]) -> None:
        self._add("you", text=self._text(text), files=list(files))

    def answered(self, options: list[str], answer: str) -> None:
        """What was picked for a question that offered choices; ``you`` follows it with the message itself."""
        self._add("answered", at=time.time(), chosen=self._text(answer),
                  others=[self._text(option) for option in options if option.strip() != answer])

    def unanswered(self) -> None:
        """The last message did not answer: the question waits again, so nothing shows it as answered."""
        sent = next((index for index in range(len(self._items) - 1, -1, -1) if self._items[index]["kind"] == "you"), 0)
        if sent and self._items[sent - 1]["kind"] == "answered":
            del self._items[sent - 1]

    def next_phase(self) -> None:
        self._add("phase")

    def said(self, text: str) -> None:
        if text.strip():
            self._add("claude", text=self._text(text))

    def call(self, call_id: str, name: str, detail: str) -> None:
        now = time.time()
        if not self._items or self._items[-1]["kind"] != "work":
            self._add("work", calls=[], started=now, ended=now)
        group = self._items[-1]
        call = {"name": name, "detail": self._mask(detail), "state": "running"}
        group["calls"].append(call)
        del group["calls"][:-MAX_CALLS]
        group["ended"] = now
        self._calls[call_id] = {"call": call, "group": group}

    def result(self, call_id: str, failed: bool) -> None:
        if found := self._calls.pop(call_id, None):
            found["call"]["state"] = "failed" if failed else "ok"
            found["group"]["ended"] = time.time()

    def stopped(self) -> None:
        """The session ended: a call without a result will not get one."""
        for found in self._calls.values():
            found["call"]["state"] = "stopped"
        self._calls.clear()

    def items(self) -> list[dict]:
        return [{**item, "calls": [dict(call) for call in item["calls"]]} if item["kind"] == "work" else dict(item)
                for item in self._items]
