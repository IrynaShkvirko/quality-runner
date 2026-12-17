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

import datetime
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
        model_row = acc["models"].setdefault(model, dict.fromkeys(KEYS, 0))
        for token_type in KEYS:
            model_row[token_type] += int(row.get(token_type) or 0)


def merge(acc: Usage, other: Usage) -> None:
    add(acc, other["models"])
    acc["unsplit"] += other["unsplit"]


def by_type(acc: Usage) -> ModelUsage:
    return {token_type: sum(row[token_type] for row in acc["models"].values()) for token_type in KEYS}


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
    for event in evs:
        ts = event.get("ts") or ""
        if upto and ts > upto:
            continue
        kind = event.get("ev")
        if kind == "turn" and event.get("ctx"):
            phase = phase_of(ts)
            peak[phase] = max(peak.get(phase, 0), int(event["ctx"]))
        if kind in ("turn", "end") and event.get("usage"):
            acc_turn = empty()
            add(acc_turn, event["usage"])
            turns.append((total(acc_turn), ts, phase_of(ts), event.get("sid"), event.get("ctx")))
            for bucket in (run, phases.setdefault(phase_of(ts), empty()), sessions.setdefault(event.get("sid"), empty())):
                merge(bucket, acc_turn)
        elif kind in ("agent", "agent-start", "agent-end", "agent-done") and event.get("id"):
            if event.get("desc"):
                desc[event["id"]] = (event.get("type") or "?", event["desc"])
            first_ts, phase, sid, usage, tot = last_agent.get(event["id"], (ts, phase_of(ts), event.get("sid"), None, None))
            if kind == "agent-end" and event.get("usage"):
                usage = event["usage"]
            token_total = event.get("usage_sum") or event.get("tokens")
            if token_total:
                tot = token_total if kind == "agent-end" or tot is None else tot
            last_agent[event["id"]] = (first_ts, phase, sid, usage, tot)
    for aid, (_, phase, sid, usage, tot) in last_agent.items():
        acc_turn = empty()
        if usage:
            add(acc_turn, usage)
        elif tot:
            acc_turn["unsplit"] = int(tot)
        else:
            continue
        agents[aid] = acc_turn
        for bucket in (run, phases.setdefault(phase, empty()), sessions.setdefault(sid, empty())):
            merge(bucket, acc_turn)
    relaunch: dict = {}
    top_agents = []
    for aid, acc_turn in agents.items():
        phase = last_agent[aid][1]
        token_total, desc_text = desc.get(aid, ("?", ""))
        top_agents.append((total(acc_turn), last_agent[aid][0], phase, token_total, desc_text))
        if RELAUNCH.search(desc_text or ""):
            relaunch[phase] = relaunch.get(phase, 0) + total(acc_turn)
    return {"run": run, "phases": phases, "sessions": sessions, "agents": agents, "peak": peak,
            "relaunch": relaunch, "top_turns": sorted(turns, reverse=True), "top_agents": sorted(top_agents, reverse=True)}


# -- prices ------------------------------------------------------------------------------------------------------

class Prices:
    def __init__(self, cfg):
        setting = (lambda key, default=None: cfg.get(f"pricing.{key}", default)) if cfg is not None else (lambda key, default=None: default)
        self.table = {str(model): row for model, row in (setting("models", {}) or {}).items() if isinstance(row, dict)}
        self.currency = str(setting("currency", "USD") or "USD")
        self.as_of = str(setting("as_of", "") or "")
        self.source = str(setting("source", "") or "")
        self.stale_days = int(setting("stale_days", 90) or 0)
        self.budget_phase = float(setting("budget_per_phase", 0) or 0)
        self.budget_run = float(setting("budget_per_run", 0) or 0)
        self.warn_at = float(setting("budget_warn_at", 0.8) or 0.8)
        self.action = str(setting("budget_action", "warn") or "warn")

    def problems(self) -> list[str]:
        out = []
        for name, row in self.table.items():
            for price_key in PRICE_KEYS.values():
                value = row.get(price_key)
                if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
                    out.append(f"pricing.models.{name}.{price_key} = {value!r}: expected a number >= 0 (price per 1M tokens)")
        if self.action not in ACTIONS:
            out.append(f"pricing.budget_action = {self.action!r}: expected one of {', '.join(ACTIONS)}")
        if self.as_of:
            try:
                datetime.date.fromisoformat(self.as_of)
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
        cands = [key for key in self.table if model.startswith(key)] or \
                [key for key in self.table if f"-{key}-" in f"-{model}-"]
        return self.table[max(cands, key=len)] if cands else None

    def cost(self, acc: dict) -> tuple[float, list[str]]:
        """(cost of the priced models, models without a price)."""
        total, missing = 0.0, []
        for model, row in acc["models"].items():
            price = self.price_for(model)
            if price is None:
                missing.append(model)
                continue
            total += sum(row[token_type] * float(price.get(PRICE_KEYS[token_type]) or 0) for token_type in KEYS) / 1_000_000
        return total, sorted(missing)

    def stale(self, today: datetime.date | None = None) -> int | None:
        """Age in days when older than ``stale_days`` (or no date at all: -1), else None."""
        if not self.as_of:
            return -1
        try:
            age = ((today or datetime.date.today()) - datetime.date.fromisoformat(self.as_of)).days
        except ValueError:
            return -1
        return age if self.stale_days and age > self.stale_days else None


# -- the line ----------------------------------------------------------------------------------------------------

def fmt_tokens(tokens: int) -> str:
    if tokens >= 1_000_000:
        return f"{tokens / 1_000_000:.2f}M"
    if tokens >= 10_000:
        return f"{tokens / 1000:.0f}k"
    if tokens >= 1000:
        return f"{tokens / 1000:.1f}k"
    return str(tokens)


def money(amount: float, cur: str) -> str:
    sym = {"USD": "$", "EUR": "€", "GBP": "£"}.get(cur)
    return f"{sym}{amount:.2f}" if sym else f"{amount:.2f} {cur}"


def describe(acc: dict) -> str:
    by_kind = by_type(acc)
    parts = [f"{LABELS[token_type]} {fmt_tokens(by_kind[token_type])}" for token_type in KEYS]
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


def open_phase(label: str, phase: str) -> bool:
    """Does a row labelled `k` count for `phase` (the gate being shown, or `run` for everything)?"""
    return phase == "run" or label == phase or is_tail(label)


def context_flags(usage_all: dict, phase: str, budget: int) -> str:
    """` · ⚠ peak context 342k > budget 150k · re-launched sub-agents 19.5M` for the phase, or ''."""
    out = ""
    peak = max([value for label, value in (usage_all.get("peak") or {}).items() if open_phase(label, phase)] or [0])
    if budget and peak > budget:
        out += f" · ⚠ peak context {fmt_tokens(peak)} > budget {fmt_tokens(budget)}"
    relaunched = sum(value for label, value in (usage_all.get("relaunch") or {}).items() if open_phase(label, phase))
    if relaunched:
        out += f" · re-launched sub-agents {fmt_tokens(relaunched)}"
    return out


def gate_line(usage_all: dict, prices: Prices, phase: str, today: datetime.date | None = None,
              context_budget: int = 0) -> tuple[str, str]:
    """(the `Tokens:` line, status ok | warn | over). ``phase``: the phase the gate closes; its rows are those already
    labelled with it plus the open tail after the last phase commit."""
    phase_acc = empty()
    for label, acc in usage_all["phases"].items():
        if open_phase(label, phase):
            merge(phase_acc, acc)
    run = usage_all["run"]
    if not total(run):
        return "Tokens: not recorded - the event file has no usage rows yet (hooks with --scan, or a replay)", "ok"
    line = f"Tokens: {phase} {describe(phase_acc)} · run {fmt_tokens(total(run))}"
    status = "ok"
    flags = context_flags(usage_all, phase, context_budget)
    if not prices.table:
        line += " · API-equivalent cost: not configured ([pricing.models] is empty)" + flags
        return line, status
    c_ph, miss_ph = prices.cost(phase_acc)
    c_run, miss = prices.cost(run)
    lower = "≥ " if miss or run["unsplit"] else ""
    lower_ph = "≥ " if miss_ph or phase_acc["unsplit"] else ""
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
        budget_state = budget(spent, limit, prices.warn_at)
        if budget_state:
            pct = round(spent / limit * 100)
            bflags.append(f"{name} {money(spent, prices.currency)} of {money(limit, prices.currency)} ({pct}%)")
            status = "over" if budget_state == "over" or status == "over" else "warn"
    if bflags:
        line += (" · ⛔ over budget: " if status == "over" else " · ⚠ budget: ") + "; ".join(bflags)
    return line + flags, status
