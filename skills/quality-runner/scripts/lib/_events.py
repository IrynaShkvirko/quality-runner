"""Run events as data: read an event file, attribute rows to phases, summarize a run.

One place for what several scripts need from `<run>.events.jsonl` (written by run-events.py):
  read_events(path)     rows deduplicated (a union merge from two machines), a replay's rows in place of the hook's
                        rows up to the replay moment (adapters/claude-code/transcript.py), sorted by time
  phase_commits(evs)    [(ts, phase)] - commits whose subject names a phase (`P3: …`, `P2→P3 …`)
  phase_labeller(evs)   ts -> the phase of the NEXT phase commit; after the last one `after P<n>`; none at all `-`
  is_open(label, phase) / is_tail(label)
                        True when a row labelled `label` belongs to the phase whose gate is being shown: its own label,
                        or the open tail (`-`, `after …`) that has no phase commit yet
  summarize(evs, text)  sessions, phases, sub-agents, channels, gates, compactions, prompts, markers, checks, guard
                        blocks and token usage of a run (`run-events.py show --json`)

Every reader of the event file goes through here, so the gate's `Tokens:` line, the run report, the telemetry export
and `run-events.py show` attribute the same row to the same phase.
"""
from __future__ import annotations

import json
import re
from typing import TypedDict

import _tools
import _usage


class EventRow(TypedDict, total=False):
    """One row of `<run>.events.jsonl` (run-events.py writes it; docs at the top of run-events.py). Every row has
    ts, sid and ev; the rest depends on `ev`."""
    ts: str
    sid: str
    ev: str                 # session | prompt | turn | gate | agent | agent-start | agent-end | agent-done | tools |
    #                         skill | journal | marker | commit | compact | check | guard | end
    src: str                # "transcript" for a replayed row
    replayed_at: str
    usage: dict[str, _usage.ModelUsage]
    ctx: int
    id: str
    type: str
    desc: str
    subject: str
    sha: str

_PH = r"P[1-6]"
PHASE = re.compile(r"(?<![\w-])(" + _PH + r"(?:\s*[→+–-]\s*" + _PH + r")?)(?!\d)")


def event_file(journal_or_events: str) -> str:
    """`<run>.md` or `<run>.events.jsonl` -> the event file path."""
    p = journal_or_events
    return p[:-3] + ".events.jsonl" if p.endswith(".md") else p


def phase_commits(evs: list[EventRow]) -> list[tuple[str, str]]:
    return [(e["ts"], m.group(1)) for e in evs if e.get("ev") == "commit"
            for m in [PHASE.search((e.get("subject") or "")[:80])] if m]


def phase_labeller(evs: list[EventRow]):
    phases = phase_commits(evs)

    def phase_of(ts):
        for t, ph in phases:
            if (ts or "") <= t:
                return ph
        return f"after {phases[-1][1]}" if phases else "-"
    return phase_of


is_open = _usage.open_phase          # one rule, defined beside the token arithmetic that uses it
is_tail = _usage.is_tail


def read_events(path: str) -> list[EventRow]:
    evs = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                evs.append(json.loads(line))
            except Exception:  # noqa: BLE001
                pass
    seen, out = set(), []
    for e in evs:                           # a union merge from two machines can duplicate a row
        k = json.dumps(e, sort_keys=True, ensure_ascii=False)
        if k not in seen:
            seen.add(k)
            out.append(e)
    # A session replayed from its transcript (adapters/claude-code/transcript.py extract --into) has, up to the moment
    # of the replay, its rows replaced by the replayed ones: the replay sees failed calls, every message, the tail after
    # the last commit. What the hook recorded and the replay cannot restore stays: a commit the replay did not find
    # (subject outside the command), `session`/`end` rows (restarts, end reason - without counters, the replay supplied
    # them) and everything the hook wrote AFTER the replay moment (a replay of a live session must not hide its
    # later commits). A replay without `replayed_at` replaces nothing.
    upto = {}                               # the replay moment: what the hook wrote before it, the transcript already had
    for e in out:
        if e.get("src") == "transcript" and e.get("replayed_at"):
            upto[e.get("sid")] = max(upto.get(e.get("sid"), ""), e["replayed_at"])
    shas = {e.get("sha") for e in out if e.get("src") == "transcript" and e.get("ev") == "commit"}
    branch = {e.get("sha"): e.get("branch") for e in out if e.get("ev") == "commit" and e.get("branch")}
    keep = []
    for e in out:
        sid = e.get("sid")
        if sid not in upto or e.get("src") == "transcript" or (e.get("ts") or "") > upto[sid]:
            keep.append(e)
        elif e.get("ev") == "commit" and e.get("sha") not in shas:
            keep.append(e)
        elif e.get("ev") in ("session", "end"):
            keep.append({k: v for k, v in e.items() if k != "tools"})
    out = keep
    for e in out:
        if e.get("ev") == "commit" and not e.get("branch") and branch.get(e.get("sha")):
            e["branch"] = branch[e["sha"]]
    out.sort(key=lambda e: e.get("ts") or "")
    return out


def summarize(evs: list[dict], journal_text: str = "") -> dict:
    phases = phase_commits(evs)
    phase_of = phase_labeller(evs)

    sessions = {}
    for e in evs:
        s = sessions.setdefault(e["sid"], {"sid": e["sid"], "first": e["ts"], "last": e["ts"]})
        s["last"] = e["ts"]
        if e["ev"] == "session" and "host" not in s:
            s.update({k: e.get(k) for k in ("host", "branch", "source")})
        if e["ev"] == "end":
            s["end"] = e.get("reason")
    agents, order = {}, []
    for e in evs:
        if e["ev"] in ("agent", "agent-start", "agent-end", "agent-done") and e.get("id"):
            a = agents.get(e["id"])
            if a is None:
                a = agents[e["id"]] = {"id": e["id"], "ts": e["ts"], "phase": phase_of(e["ts"]), "nested": e["ev"] != "agent"}
                order.append(e["id"])
            if e["ev"] == "agent":
                a["nested"] = False
            for k in ("type", "model", "effort", "desc", "tokens", "usage_sum", "calls", "ms", "bg"):
                if e.get(k) not in (None, "", {}) and (k not in a or e["ev"] == "agent-end"):
                    a[k] = e[k]
            # A sub-agent resumed several times ends several times, and each `agent-end` carries only its own
            # segment of channel counts (the counter is reset on the previous end): sum them, do not keep the last.
            if e["ev"] == "agent-end":
                t = a.setdefault("tools", {})
                for k, v in (e.get("tools") or {}).items():
                    t[k] = t.get(k, 0) + v
    ch_main, ch_sub = {}, {}
    for e in evs:
        if e["ev"] in ("turn", "end"):
            for k, v in (e.get("tools") or {}).items():
                ch_main[k] = ch_main.get(k, 0) + v
    for a in agents.values():
        for k, v in (a.get("tools") or {}).items():
            ch_sub[k] = ch_sub.get(k, 0) + v
    gates, pend = [], None
    for e in evs:
        if e["ev"] == "gate":
            pend = {"ts": e["ts"], "phase": phase_of(e["ts"]), "via": e.get("via"), "ask": e.get("ask"),
                    "options": e.get("options"), "answer": e.get("answer")}
            if e.get("via") == "ask":
                gates.append(pend)
                pend = None
        elif e["ev"] == "turn" and e.get("q") and not e.get("gate") and not (e.get("cont") and pend):
            pend = {"ts": e["ts"], "phase": phase_of(e["ts"]), "via": "text",
                    "ask": e.get("ask") or e.get("tail", "")[-160:]}
        elif e["ev"] == "turn" and not e.get("gate") and not e.get("cont"):
            pend = None             # a continuation (a stop hook sent the turn back) keeps the gate it follows
        elif e["ev"] == "prompt" and e.get("kind") in ("human", "click", "relayed") and pend:
            pend["answer"] = e.get("label") if e["kind"] == "click" else e.get("text")
            pend["kind"] = e["kind"]
            pend["answer_ts"] = e["ts"]
            gates.append(pend)
            pend = None
    compacts = [{"ts": e["ts"], "trigger": e.get("trigger"), "pre": e.get("pre"), "post": e.get("post")}
                for e in evs if e["ev"] == "compact"]
    peak = {}
    for e in evs:
        if e["ev"] == "turn" and e.get("ctx"):
            peak[e["sid"]] = max(peak.get(e["sid"], 0), e["ctx"])
    for sid, v in peak.items():
        sessions[sid]["peak_ctx"] = v
    # A journal names its sessions in several forms: `session=<id>` in markers, `> session: <uuid>` in a header, prose.
    # Without the word session next to it an id is not taken - it may be an org or a record.
    mentioned = {m[:8] for m in re.findall(r"session[\s:=`*]{1,4}([0-9a-f]{8})(?:-[0-9a-f-]{27})?\b",
                                            journal_text)}
    known = set(sessions)
    missing = sorted(m for m in mentioned if not any(k.startswith(m) or m.startswith(k) for k in known))
    checks, guards = {}, {}
    for e in evs:
        if e["ev"] == "check":
            c = checks.setdefault(e.get("script") or "?", {"runs": 0, "failed": 0, "last": None})
            c["runs"] += 1
            if e.get("status") not in (None, "pass", "released", "ok"):
                c["failed"] += 1
            if e.get("status"):
                c["last"] = e["status"]
        elif e["ev"] == "guard":
            for g in e.get("gates") or ["?"]:
                guards[g] = guards.get(g, 0) + 1
    U = _usage.collect(evs, phase_of)
    usage = {"run": U["run"], "phases": U["phases"], "sessions": U["sessions"], "peak": U["peak"],
             "relaunch": U["relaunch"], "top_turns": U["top_turns"][:20], "top_agents": U["top_agents"][:20]}
    for sid, acc in U["sessions"].items():
        if sid in sessions:
            sessions[sid]["tokens"] = _usage.total(acc)
    for aid, acc in U["agents"].items():
        if aid in agents:
            agents[aid]["usage_total"] = _usage.total(acc)
    return {"events": len(evs), "sessions": list(sessions.values()),
            "phases": [{"ts": t, "phase": ph} for t, ph in phases],
            "agents": [agents[i] for i in order], "channels": {"main": ch_main, "subagents": ch_sub},
            "gates": gates, "compacts": compacts, "tools": _tools.collect(evs, phase_of),
            "prompts": {k: sum(1 for e in evs if e["ev"] == "prompt" and e.get("kind") == k)
                        for k in ("human", "click", "relayed", "command", "session-msg", "agent-msg", "system")},
            "markers": [{k: e.get(k) for k in ("ts", "phase", "kind", "n")} for e in evs if e["ev"] == "marker"],
            "journal_sessions_without_events": missing,
            "replayed": sorted({e["sid"] for e in evs if e.get("replayed_at")}), "usage": usage,
            "checks": checks, "guards": guards}
