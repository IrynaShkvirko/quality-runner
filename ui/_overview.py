"""What the Overview page shows, from the run journals and their event files: the runs that are not finished, today's
tokens and the latest events.
"""
from __future__ import annotations

from datetime import UTC, datetime

import _config
import _events
import _phases
import _runs
import _usage

FINISHED = ("closed", "provisional")
MAX_EVENTS = 100


def overview(cfg: _config.Config, today: str = "") -> dict:
    """``{active, finished, tokens, cost, events}``; a run whose files cannot be read is left out of what needs them."""
    today = today or datetime.now(UTC).date().isoformat()
    prices = _usage.Prices(cfg)
    spent = _usage.empty()
    active: list[dict] = []
    events: list[dict] = []
    finished = 0
    for summary, journal, path in _runs.each_run(cfg):
        try:
            text = journal.read_text(encoding="utf-8", errors="replace")
            rows = _events.read_events(str(path)) if path.is_file() else []
        except OSError:
            continue
        if summary["status"] in FINISHED:
            finished += 1
        else:
            active.append(_active(summary, text, rows))
        try:
            events += [{"run": summary["id"], **entry} for entry in map(_entry, rows) if entry]
            fresh = [row for row in rows if str(row.get("ts") or "").startswith(today)]
            _usage.merge(spent, _usage.collect(fresh, _events.phase_labeller(rows))["run"])
        except (AttributeError, KeyError, TypeError, ValueError):
            continue    # one damaged event file does not hide the other runs
    cost = ""
    if prices.table and not prices.problems():
        amount, missing = prices.cost(spent)
        cost = ("\u2265 " if missing or spent["unsplit"] else "") + _usage.money(amount, prices.currency)
    events.sort(key=lambda entry: entry["ts"], reverse=True)
    return {"active": active, "finished": finished, "tokens": _usage.fmt_tokens(_usage.total(spent)), "cost": cost,
            "events": events[:MAX_EVENTS]}


def _active(summary: dict, journal: str, rows: list[dict]) -> dict:
    found = _phases.timeline(journal, rows, summary["status"], summary["phases"])
    phase = next((f"{item['id']} {item['name']}" for item in found["phases"]
                  if item["state"] in ("waiting", "running")), "")
    return {"id": summary["id"], "phase": phase, "waiting": found["waiting"], "modified": summary["modified"]}


def _entry(row: dict) -> dict | None:
    """The event as one line, None for the rows that are only counters."""
    kind = row.get("ev")
    if kind == "gate":
        answer = f" → {row['answer']}" if row.get("answer") else ""
        found = ("gate", f"{row.get('ask') or 'Gate'}{answer}")
    elif kind == "commit":
        found = ("phase", str(row.get("subject") or "commit"))
    elif kind == "guard":
        tool = f" ({row['tool']})" if row.get("tool") else ""
        found = ("guard", f"Blocked by {', '.join(map(str, row.get('gates') or ['a guard']))}{tool}")
    elif kind == "check" and row.get("status") not in (None, "pass", "released", "ok"):
        found = ("check", f"{row.get('script') or 'check'}: {row['status']}")
    elif kind == "agent":
        found = ("agent", f"Launched {row.get('type') or 'a sub-agent'}")
    else:
        return None
    return {"ts": str(row.get("ts") or ""), "type": found[0], "text": found[1]}
