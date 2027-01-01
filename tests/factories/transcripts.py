"""Claude Code transcript records (one JSON object per line of a session or agent transcript)."""
from __future__ import annotations

import json
from pathlib import Path


def assistant(request_id: str, model: str, tokens_in: int, tokens_out: int, cache_write: int = 0, cache_read: int = 0,
              sidechain: bool = False, ts: str = "2026-12-11T10:00:00Z", content: list | None = None) -> dict:
    """An assistant message record with its usage block."""
    return {"type": "assistant", "requestId": request_id, "isSidechain": sidechain, "timestamp": ts,
            "message": {"model": model,
                        "usage": {"input_tokens": tokens_in, "output_tokens": tokens_out,
                                  "cache_creation_input_tokens": cache_write, "cache_read_input_tokens": cache_read},
                        "content": content if content is not None else [{"type": "text", "text": "x"}]}}


def write_jsonl(path: str | Path, records: list[dict], append: bool = False) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a" if append else "w", encoding="utf-8") as handle:
        handle.writelines(json.dumps(record) + "\n" for record in records)
    return path


def tool_use(number: int, name: str, tool_input: dict, ts: str, model: str = "m") -> dict:
    """An assistant record that calls one tool (id t<number>)."""
    return {"type": "assistant", "timestamp": ts, "requestId": f"r{number}",
            "message": {"model": model, "content": [{"type": "tool_use", "id": f"t{number}", "name": name, "input": tool_input}]}}


def tool_result(number: int, ts: str, content="ok", error: bool = False) -> dict:
    """The user record with the result of tool call t<number>."""
    return {"type": "user", "timestamp": ts,
            "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{number}", "content": content, "is_error": error}]}}


def text_message(text: str) -> dict:
    """An assistant record with one text block (no usage)."""
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


def context_record(request_id: str, cache_read: int, tokens_in: int = 10, tokens_out: int = 5) -> dict:
    """An assistant record whose usage says how big the context was (input + cache read)."""
    return {"type": "assistant", "requestId": request_id, "message": {"usage": {
        "input_tokens": tokens_in, "cache_creation_input_tokens": 0, "cache_read_input_tokens": cache_read,
        "output_tokens": tokens_out}}}


COMPACT_BOUNDARY = {"type": "system", "subtype": "compact_boundary"}
