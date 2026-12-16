"""Tokens and API-equivalent cost of a run, from its event file (run-events.py writes the usage rows).

Sources of usage in the event file (docs/event-schema.md, "Usage object"):
  * ``turn``      the main session's API calls of one turn, per model (``usage``);
  * ``end``       calls after the last turn end (an interrupted turn);
  * ``agent-end`` a sub-agent's calls per model, CUMULATIVE over its transcript - the last end of an agent counts;
  * a sub-agent that has only a total (``agent``/``agent-done`` ``tokens``, or ``usage_sum`` in event files written
    before per-model usage existed) adds to the token total as "without a split": no cost can be put on it.

API-equivalent cost = tokens x the list prices in ``[pricing.models]`` of quality-runner.toml (per million tokens).
It is what the same calls would cost billed through the API at those prices - not a bill: a subscription has no
per-token bill, and batch / priority tiers, long-context rates, the 1-hour cache-write rate, regional pricing and
per-call fees of server tools are not modelled. A model without a price is named in the line and left out of the
cost, which is then a lower bound (``≥``).
"""
from __future__ import annotations

import datetime as dt
import re
from typing import TypedDict

# -- the shapes this module passes around (plain dicts in JSON and in the event file; these name their keys) ------
# Tokens of one model: input, output, cache write, cache read ("in" is a Python keyword, hence the functional form).
ModelUsage = TypedDict("ModelUsage", {"in": int, "out": int, "cw": int, "cr": int})


class Usage(TypedDict):
    """Tokens of a turn, a sub-agent, a phase or a run: per model, plus sub-agent tokens reported only as a total."""
    models: dict[str, ModelUsage]
    unsplit: int

RELAUNCH = re.compile(r"\b(?:retry|re-?run|resume[d]?|relaunch(?:ed)?|again|restart(?:ed)?)\b", re.I)

KEYS = ("in", "out", "cw", "cr")
PRICE_KEYS = {"in": "input", "out": "output", "cw": "cache_write", "cr": "cache_read"}
LABELS = {"in": "input", "out": "output", "cw": "cache write", "cr": "cache read"}
ACTIONS = ("warn", "ask")


def empty() -> Usage:
    return {"models": {}, "unsplit": 0}


def add(acc: Usage, usage: dict[str, ModelUsage] | None) -> None:
    for model, row in (usage or {}).items():
        if not isinstance(row, dict):
            continue
        m = acc["models"].setdefault(model, dict.fromkeys(KEYS, 0))
        for k in KEYS:
            m[k] += int(row.get(k) or 0)


def merge(acc: Usage, other: Usage) -> None:
    add(acc, other["models"])
    acc["unsplit"] += other["unsplit"]


def by_type(acc: Usage) -> ModelUsage:
    return {k: sum(m[k] for m in acc["models"].values()) for k in KEYS}


def total(acc: Usage) -> int:
    return sum(by_type(acc).values()) + acc["unsplit"]


def collect(evs: list[dict], phase_of, upto: str | None = None) -> dict:
    """{run, phases: {phase: acc}, sessions: {sid: acc}, agents: {id: acc}} over the event rows (``upto``: rows with a
    timestamp <= upto only - a report built at one moment recomputes the same numbers later)."""
    run, phases, sessions, agents = empty(), {}, {}, {}
    last_agent: dict = {}                      # id -> (ts, phase, sid, usage or None, total or None)
    peak: dict = {}                            # phase -> highest context of a main-session turn
    turns: list = []                           # (tokens, ts, phase, sid, ctx)
    desc: dict = {}
    for e in evs:
        ts = e.get("ts") or ""
        if upto and ts > upto:
            continue
        ev = e.get("ev")
        if ev == "turn" and e.get("ctx"):
            ph = phase_of(ts)
            peak[ph] = max(peak.get(ph, 0), int(e["ctx"]))
        if ev in ("turn", "end") and e.get("usage"):
            a = empty()
            add(a, e["usage"])
            turns.append((total(a), ts, phase_of(ts), e.get("sid"), e.get("ctx")))
            for bucket in (run, phases.setdefault(phase_of(ts), empty()), sessions.setdefault(e.get("sid"), empty())):
                merge(bucket, a)
        elif ev in ("agent", "agent-start", "agent-end", "agent-done") and e.get("id"):
            if e.get("desc"):
                desc[e["id"]] = (e.get("type") or "?", e["desc"])
            first_ts, ph, sid, usage, tot = last_agent.get(e["id"], (ts, phase_of(ts), e.get("sid"), None, None))
            if ev == "agent-end" and e.get("usage"):
                usage = e["usage"]
            t = e.get("usage_sum") or e.get("tokens")
            if t:
                tot = t if ev == "agent-end" or tot is None else tot
            last_agent[e["id"]] = (first_ts, ph, sid, usage, tot)
    for aid, (_, ph, sid, usage, tot) in last_agent.items():
        a = empty()
        if usage:
            add(a, usage)
        elif tot:
            a["unsplit"] = int(tot)
        else:
            continue
        agents[aid] = a
        for bucket in (run, phases.setdefault(ph, empty()), sessions.setdefault(sid, empty())):
            merge(bucket, a)
    relaunch: dict = {}
    top_agents = []
    for aid, a in agents.items():
        ph = last_agent[aid][1]
        t, d = desc.get(aid, ("?", ""))
        top_agents.append((total(a), last_agent[aid][0], ph, t, d))
        if RELAUNCH.search(d or ""):
            relaunch[ph] = relaunch.get(ph, 0) + total(a)
    return {"run": run, "phases": phases, "sessions": sessions, "agents": agents, "peak": peak,
            "relaunch": relaunch, "top_turns": sorted(turns, reverse=True), "top_agents": sorted(top_agents, reverse=True)}


# -- prices ------------------------------------------------------------------------------------------------------

class Prices:
    def __init__(self, cfg):
        g = (lambda k, d=None: cfg.get(f"pricing.{k}", d)) if cfg is not None else (lambda k, d=None: d)
        self.table = {str(k): v for k, v in (g("models", {}) or {}).items() if isinstance(v, dict)}
        self.currency = str(g("currency", "USD") or "USD")
        self.as_of = str(g("as_of", "") or "")
        self.source = str(g("source", "") or "")
        self.stale_days = int(g("stale_days", 90) or 0)
        self.budget_phase = float(g("budget_per_phase", 0) or 0)
        self.budget_run = float(g("budget_per_run", 0) or 0)
        self.warn_at = float(g("budget_warn_at", 0.8) or 0.8)
        self.action = str(g("budget_action", "warn") or "warn")

    def problems(self) -> list[str]:
        out = []
        for name, row in self.table.items():
            for k in PRICE_KEYS.values():
                v = row.get(k)
                if not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0:
                    out.append(f"pricing.models.{name}.{k} = {v!r}: expected a number >= 0 (price per 1M tokens)")
        if self.action not in ACTIONS:
            out.append(f"pricing.budget_action = {self.action!r}: expected one of {', '.join(ACTIONS)}")
        if self.as_of:
            try:
                dt.date.fromisoformat(self.as_of)
            except ValueError:
                out.append(f"pricing.as_of = {self.as_of!r}: expected a date YYYY-MM-DD")
        if not 0 < self.warn_at <= 1:
            out.append(f"pricing.budget_warn_at = {self.warn_at}: expected a share in (0, 1]")
        return out

    def price_for(self, model: str) -> dict | None:
        """Exact key, else the longest key the model id starts with, else a key that is a whole word of the id
        (``opus`` for ``claude-opus-5-5``)."""
        if model in self.table:
            return self.table[model]
        cands = [k for k in self.table if model.startswith(k)] or \
                [k for k in self.table if f"-{k}-" in f"-{model}-"]
        return self.table[max(cands, key=len)] if cands else None

    def cost(self, acc: dict) -> tuple[float, list[str]]:
        """(cost of the priced models, models without a price)."""
        c, missing = 0.0, []
        for model, row in acc["models"].items():
            p = self.price_for(model)
            if p is None:
                missing.append(model)
                continue
            c += sum(row[k] * float(p.get(PRICE_KEYS[k]) or 0) for k in KEYS) / 1_000_000
        return c, sorted(missing)

    def stale(self, today: dt.date | None = None) -> int | None:
        """Age in days when older than ``stale_days`` (or no date at all: -1), else None."""
        if not self.as_of:
            return -1
        try:
            age = ((today or dt.date.today()) - dt.date.fromisoformat(self.as_of)).days
        except ValueError:
            return -1
        return age if self.stale_days and age > self.stale_days else None


# -- the line ----------------------------------------------------------------------------------------------------

def fmt_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 10_000:
        return f"{n / 1000:.0f}k"
    if n >= 1000:
        return f"{n / 1000:.1f}k"
    return str(n)


def money(v: float, cur: str) -> str:
    sym = {"USD": "$", "EUR": "€", "GBP": "£"}.get(cur)
    return f"{sym}{v:.2f}" if sym else f"{v:.2f} {cur}"


def describe(acc: dict) -> str:
    t = by_type(acc)
    parts = [f"{LABELS[k]} {fmt_tokens(t[k])}" for k in KEYS]
    if acc["unsplit"]:
        parts.append(f"without a split {fmt_tokens(acc['unsplit'])}")
    return f"{fmt_tokens(total(acc))} ({' · '.join(parts)})"


def budget(spent: float, limit: float, warn_at: float) -> str | None:
    """None (no budget or below the warning share) | 'warn' | 'over'."""
    if not limit:
        return None
    return "over" if spent > limit else "warn" if spent >= limit * warn_at else None


def is_tail(label: str) -> bool:
    """A row after the last phase commit (`after P<n>`) or in a run with none (`-`): it belongs to the phase whose
    gate is being shown, which has no phase commit yet."""
    return label == "-" or label.startswith("after ")


def open_phase(k: str, phase: str) -> bool:
    """Does a row labelled `k` count for `phase` (the gate being shown, or `run` for everything)?"""
    return phase == "run" or k == phase or is_tail(k)


def context_flags(U: dict, phase: str, budget: int) -> str:
    """` · ⚠ peak context 342k > budget 150k · re-launched sub-agents 19.5M` for the phase, or ''."""
    out = ""
    pk = max([v for k, v in (U.get("peak") or {}).items() if open_phase(k, phase)] or [0])
    if budget and pk > budget:
        out += f" · ⚠ peak context {fmt_tokens(pk)} > budget {fmt_tokens(budget)}"
    rl = sum(v for k, v in (U.get("relaunch") or {}).items() if open_phase(k, phase))
    if rl:
        out += f" · re-launched sub-agents {fmt_tokens(rl)}"
    return out


def gate_line(U: dict, prices: Prices, phase: str, today: dt.date | None = None,
              context_budget: int = 0) -> tuple[str, str]:
    """(the `Tokens:` line, status ok | warn | over). ``phase``: the phase the gate closes; its rows are those already
    labelled with it plus the open tail after the last phase commit."""
    ph = empty()
    for k, acc in U["phases"].items():
        if open_phase(k, phase):
            merge(ph, acc)
    run = U["run"]
    if not total(run):
        return "Tokens: not recorded - the event file has no usage rows yet (hooks with --scan, or a replay)", "ok"
    line = f"Tokens: {phase} {describe(ph)} · run {fmt_tokens(total(run))}"
    status = "ok"
    flags = context_flags(U, phase, context_budget)
    if not prices.table:
        line += " · API-equivalent cost: not configured ([pricing.models] is empty)" + flags
        return line, status
    c_ph, miss_ph = prices.cost(ph)
    c_run, miss = prices.cost(run)
    lower = "≥ " if miss or run["unsplit"] else ""
    lower_ph = "≥ " if miss_ph or ph["unsplit"] else ""
    line += (f" · API-equivalent cost: {phase} {lower_ph}{money(c_ph, prices.currency)} · "
             f"run {lower}{money(c_run, prices.currency)}")
    notes = []
    if miss:
        notes.append("no price for " + ", ".join(miss))
    age = prices.stale(today)
    notes.append("list prices, no date" if age == -1 else
                 f"list prices as of {prices.as_of}, {age} days old" if age else f"list prices as of {prices.as_of}")
    line += f" ({'; '.join(notes)})"
    bflags = []
    for name, spent, limit in ((phase, c_ph, prices.budget_phase), ("run", c_run, prices.budget_run)):
        b = budget(spent, limit, prices.warn_at)
        if b:
            pct = round(spent / limit * 100)
            bflags.append(f"{name} {money(spent, prices.currency)} of {money(limit, prices.currency)} ({pct}%)")
            status = "over" if b == "over" or status == "over" else "warn"
    if bflags:
        line += (" · ⛔ over budget: " if status == "over" else " · ⚠ budget: ") + "; ".join(bflags)
    return line + flags, status
