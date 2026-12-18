"""Rows of a run's event file (run.events.jsonl), as run-events.py writes them."""
from __future__ import annotations

import json
from pathlib import Path

SESSION_ID = "aaaa1111-0000-0000-0000-000000000001"


def row(event: str, ts: str, sid: str = SESSION_ID, **fields) -> dict:
    """A row the hook wrote: {"ts", "sid", "ev", ...}."""
    return {"ts": ts, "sid": sid, "ev": event, **fields}


def replay_row(event: str, ts: str, sid: str = SESSION_ID, **fields) -> dict:
    """A row the transcript replay wrote (src=transcript)."""
    return row(event, ts, sid, src="transcript", **fields)


def write_rows(path: str | Path, rows: list[dict]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(item) + "\n" for item in rows), encoding="utf-8")
    return path


def read_rows(path: str | Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
