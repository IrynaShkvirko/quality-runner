"""Tokens and cost per run and per phase, as the strings ``run-events.py usage`` prints: the arithmetic, the number
format and the prices are the skill's own (``lib/_events.py``, ``lib/_usage.py``), so the two cannot disagree.
"""
from __future__ import annotations

from pathlib import Path

import _events
import _usage


def _row(acc: dict, prices: _usage.Prices, priced: bool) -> dict:
    by_type = _usage.by_type(acc)
    cost = ""
    if priced:
        amount, missing = prices.cost(acc)
        cost = ("\u2265 " if missing or acc["unsplit"] else "") + _usage.money(amount, prices.currency)
    return {"counts": [_usage.fmt_tokens(by_type[key]) for key in _usage.KEYS],
            "unsplit": _usage.fmt_tokens(acc["unsplit"]) if acc["unsplit"] else "",
            "total": _usage.fmt_tokens(_usage.total(acc)), "cost": cost}


def table(cfg: object, runs: list[tuple[dict, Path, Path]]) -> dict:
    """``runs``: (summary, journal, event file), in the order to show them."""
    prices = _usage.Prices(cfg)
    priced = bool(prices.table) and not prices.problems()
    rows = []
    for summary, journal, events in runs:
        row = {"id": summary["id"], "status": summary["status"], "usage": None, "phases": [], "note": ""}
        rows.append(row)
        if not events.is_file():
            row["note"] = "no event file"
            continue
        try:
            usage = _events.summarize(_events.read_events(str(events)),
                                      journal.read_text(encoding="utf-8", errors="replace"))["usage"]
            if not _usage.total(usage["run"]):
                row["note"] = "no token counts recorded"
                continue
            row["usage"] = _row(usage["run"], prices, priced)
            row["phases"] = [{"phase": label, **_row(acc, prices, priced)} for label, acc in usage["phases"].items()]
        except (AttributeError, KeyError, TypeError, ValueError, OSError):
            row["note"] = "the event file cannot be read"    # one damaged file does not hide the other runs
    return {"columns": [_usage.LABELS[key] for key in _usage.KEYS], "priced": priced, "runs": rows}
