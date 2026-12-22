"""Token usage: the per-model usage object, and a run's rows with usage around one phase commit."""
from __future__ import annotations

from factories.journal import row

P1_COMMIT = "2026-12-11T10:00:00Z"


def usage_of(model: str, tokens_in: int = 0, tokens_out: int = 0, cache_write: int = 0, cache_read: int = 0) -> dict:
    """{"<model>": {"in", "out", "cw", "cr"}}."""
    return {model: {"in": tokens_in, "out": tokens_out, "cw": cache_write, "cr": cache_read}}


def usage_rows() -> list[dict]:
    """P1 commit at 10:00; a turn and an agent before it; an open tail after it (the phase being closed)."""
    return [
        row("turn", "2026-12-11T09:00:00Z", "s1", usage=usage_of("claude-sonnet-5-6", 1000, 2000, 100_000, 400_000)),
        row("agent", "2026-12-11T09:10:00Z", "s1", id="a1", tokens=50_000),
        row("agent-end", "2026-12-11T09:20:00Z", "s1", id="a1", usage_sum=60_000,
            usage=usage_of("claude-sonnet-5-6", 0, 10_000, 50_000, 0)),
        row("agent-end", "2026-12-11T09:30:00Z", "s1", id="a1", usage_sum=70_000,
            usage=usage_of("claude-sonnet-5-6", 0, 20_000, 50_000, 0)),        # resumed: cumulative, the last one counts
        row("commit", P1_COMMIT, "s1", sha="abc", subject="P1: gate passed"),
        row("turn", "2026-12-11T11:00:00Z", "s2", usage=usage_of("claude-opus-5-6-20261101", 0, 1_000_000, 0, 0)),
        row("agent-done", "2026-12-11T11:05:00Z", "s2", id="a2", tokens=30_000),                          # no split
        row("end", "2026-12-11T11:10:00Z", "s2", usage=usage_of("mystery-model", 500, 0, 0, 0)),
    ]


def phase_of(ts: str) -> str:
    """The phase labeller for usage_rows: P1 up to its commit, `after P1` later."""
    return "P1" if ts <= P1_COMMIT else "after P1"


SONNET_PRICE = {"input": 3, "output": 15, "cache_write": 3.75, "cache_read": 0.3}
OPUS_PRICE = {"input": 5, "output": 25, "cache_write": 6.25, "cache_read": 0.5}
