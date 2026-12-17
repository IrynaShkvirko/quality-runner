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
    path = journal_or_events
    return path[:-3] + ".events.jsonl" if path.endswith(".md") else path


def phase_commits(evs: list[EventRow]) -> list[tuple[str, str]]:
    return [(event["ts"], match.group(1)) for event in evs if event.get("ev") == "commit"
            for match in [PHASE.search((event.get("subject") or "")[:80])] if match]


def phase_labeller(evs: list[EventRow]):
    phases = phase_commits(evs)

    def phase_of(ts):
        for commit_ts, phase in phases:
            if (ts or "") <= commit_ts:
                return phase
        return f"after {phases[-1][1]}" if phases else "-"
    return phase_of


is_open = _usage.open_phase          # one rule, defined beside the token arithmetic that uses it
is_tail = _usage.is_tail


def read_events(path: str) -> list[EventRow]:
    evs = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            try:
                evs.append(json.loads(line))
            except Exception:  # noqa: BLE001
                pass
    seen, out = set(), []
    for event in evs:                           # a union merge from two machines can duplicate a row
        key = json.dumps(event, sort_keys=True, ensure_ascii=False)
        if key not in seen:
            seen.add(key)
            out.append(event)
    # A session replayed from its transcript (adapters/claude-code/transcript.py extract --into) has, up to the moment
    # of the replay, its rows replaced by the replayed ones: the replay sees failed calls, every message, the tail after
    # the last commit. What the hook recorded and the replay cannot restore stays: a commit the replay did not find
    # (subject outside the command), `session`/`end` rows (restarts, end reason - without counters, the replay supplied
    # them) and everything the hook wrote AFTER the replay moment (a replay of a live session must not hide its
    # later commits). A replay without `replayed_at` replaces nothing.
    upto = {}                               # the replay moment: what the hook wrote before it, the transcript already had
    for event in out:
        if event.get("src") == "transcript" and event.get("replayed_at"):
            upto[event.get("sid")] = max(upto.get(event.get("sid"), ""), event["replayed_at"])
    shas = {event.get("sha") for event in out if event.get("src") == "transcript" and event.get("ev") == "commit"}
    branch = {event.get("sha"): event.get("branch") for event in out if event.get("ev") == "commit" and event.get("branch")}
    keep = []
    for event in out:
        sid = event.get("sid")
        if sid not in upto or event.get("src") == "transcript" or (event.get("ts") or "") > upto[sid]:
            keep.append(event)
        elif event.get("ev") == "commit" and event.get("sha") not in shas:
            keep.append(event)
        elif event.get("ev") in ("session", "end"):
            keep.append({key: value for key, value in event.items() if key != "tools"})
    out = keep
    for event in out:
        if event.get("ev") == "commit" and not event.get("branch") and branch.get(event.get("sha")):
            event["branch"] = branch[event["sha"]]
    out.sort(key=lambda event: event.get("ts") or "")
    return out


def summarize(evs: list[dict], journal_text: str = "") -> dict:
    phases = phase_commits(evs)
    phase_of = phase_labeller(evs)

    sessions = {}
    for event in evs:
        session = sessions.setdefault(event["sid"], {"sid": event["sid"], "first": event["ts"], "last": event["ts"]})
        session["last"] = event["ts"]
        if event["ev"] == "session" and "host" not in session:
            session.update({key: event.get(key) for key in ("host", "branch", "source")})
        if event["ev"] == "end":
            session["end"] = event.get("reason")
    agents, order = {}, []
    for event in evs:
        if event["ev"] in ("agent", "agent-start", "agent-end", "agent-done") and event.get("id"):
            agent = agents.get(event["id"])
            if agent is None:
                agent = agents[event["id"]] = {"id": event["id"], "ts": event["ts"], "phase": phase_of(event["ts"]), "nested": event["ev"] != "agent"}
                order.append(event["id"])
            if event["ev"] == "agent":
                agent["nested"] = False
            for key in ("type", "model", "effort", "desc", "tokens", "usage_sum", "calls", "ms", "bg"):
                if event.get(key) not in (None, "", {}) and (key not in agent or event["ev"] == "agent-end"):
                    agent[key] = event[key]
            # A sub-agent resumed several times ends several times, and each `agent-end` carries only its own
            # segment of channel counts (the counter is reset on the previous end): sum them, do not keep the last.
            if event["ev"] == "agent-end":
                commit_ts = agent.setdefault("tools", {})
                for key, count in (event.get("tools") or {}).items():
                    commit_ts[key] = commit_ts.get(key, 0) + count
    ch_main, ch_sub = {}, {}
    for event in evs:
        if event["ev"] in ("turn", "end"):
            for key, count in (event.get("tools") or {}).items():
                ch_main[key] = ch_main.get(key, 0) + count
    for agent in agents.values():
        for key, count in (agent.get("tools") or {}).items():
            ch_sub[key] = ch_sub.get(key, 0) + count
    gates, pend = [], None
    for event in evs:
        if event["ev"] == "gate":
            pend = {"ts": event["ts"], "phase": phase_of(event["ts"]), "via": event.get("via"), "ask": event.get("ask"),
                    "options": event.get("options"), "answer": event.get("answer")}
            if event.get("via") == "ask":
                gates.append(pend)
                pend = None
        elif event["ev"] == "turn" and event.get("q") and not event.get("gate") and not (event.get("cont") and pend):
            pend = {"ts": event["ts"], "phase": phase_of(event["ts"]), "via": "text",
                    "ask": event.get("ask") or event.get("tail", "")[-160:]}
        elif event["ev"] == "turn" and not event.get("gate") and not event.get("cont"):
            pend = None             # a continuation (a stop hook sent the turn back) keeps the gate it follows
        elif event["ev"] == "prompt" and event.get("kind") in ("human", "click", "relayed") and pend:
            pend["answer"] = event.get("label") if event["kind"] == "click" else event.get("text")
            pend["kind"] = event["kind"]
            pend["answer_ts"] = event["ts"]
            gates.append(pend)
            pend = None
    compacts = [{"ts": event["ts"], "trigger": event.get("trigger"), "pre": event.get("pre"), "post": event.get("post")}
                for event in evs if event["ev"] == "compact"]
    peak = {}
    for event in evs:
        if event["ev"] == "turn" and event.get("ctx"):
            peak[event["sid"]] = max(peak.get(event["sid"], 0), event["ctx"])
    for sid, count in peak.items():
        sessions[sid]["peak_ctx"] = count
    # A journal names its sessions in several forms: `session=<id>` in markers, `> session: <uuid>` in a header, prose.
    # Without the word session next to it an id is not taken - it may be an org or a record.
    mentioned = {mention[:8] for mention in re.findall(r"session[\s:=`*]{1,4}([0-9a-f]{8})(?:-[0-9a-f-]{27})?\b",
                                            journal_text)}
    known = set(sessions)
    missing = sorted(mention for mention in mentioned if not any(key.startswith(mention) or mention.startswith(key) for key in known))
    checks, guards = {}, {}
    for event in evs:
        if event["ev"] == "check":
            check = checks.setdefault(event.get("script") or "?", {"runs": 0, "failed": 0, "last": None})
            check["runs"] += 1
            if event.get("status") not in (None, "pass", "released", "ok"):
                check["failed"] += 1
            if event.get("status"):
                check["last"] = event["status"]
        elif event["ev"] == "guard":
            for gate in event.get("gates") or ["?"]:
                guards[gate] = guards.get(gate, 0) + 1
    usage_all = _usage.collect(evs, phase_of)
    usage = {"run": usage_all["run"], "phases": usage_all["phases"], "sessions": usage_all["sessions"], "peak": usage_all["peak"],
             "relaunch": usage_all["relaunch"], "top_turns": usage_all["top_turns"][:20], "top_agents": usage_all["top_agents"][:20]}
    for sid, acc in usage_all["sessions"].items():
        if sid in sessions:
            sessions[sid]["tokens"] = _usage.total(acc)
    for aid, acc in usage_all["agents"].items():
        if aid in agents:
            agents[aid]["usage_total"] = _usage.total(acc)
    return {"events": len(evs), "sessions": list(sessions.values()),
            "phases": [{"ts": commit_ts, "phase": phase} for commit_ts, phase in phases],
            "agents": [agents[i] for i in order], "channels": {"main": ch_main, "subagents": ch_sub},
            "gates": gates, "compacts": compacts, "tools": _tools.collect(evs, phase_of),
            "prompts": {key: sum(1 for event in evs if event["ev"] == "prompt" and event.get("kind") == key)
                        for key in ("human", "click", "relayed", "command", "session-msg", "agent-msg", "system")},
            "markers": [{key: event.get(key) for key in ("ts", "phase", "kind", "n")} for event in evs if event["ev"] == "marker"],
            "journal_sessions_without_events": missing,
            "replayed": sorted({event["sid"] for event in evs if event.get("replayed_at")}), "usage": usage,
            "checks": checks, "guards": guards}
