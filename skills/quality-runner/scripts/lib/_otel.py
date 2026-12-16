"""QA-level traces and metrics of a run, built from its event file and sent as OTLP/HTTP JSON (stdlib only).

Claude Code's own telemetry (enabled by setup, references/setup.md §"Observability") shows the agent: API calls,
tools, tokens. This adds what only the package knows - phases, gates and the human's answers, sub-agent roles,
check-script results, guard refusals, tokens and API-equivalent cost per phase - and carries `session.id` so a QA span
leads to the Claude Code spans of the same session.

Traces: one trace per run (trace id from the journal name). A span per phase (run -> phase), and inside a phase a
span per turn, sub-agent, gate (ask -> answer), check-script run, guard refusal and compaction. Span ids are derived
from the rows, and the ids already sent are kept in a machine-local state file, so a second export sends only new
spans (a backend does not merge two copies of a span). A phase span is sent once its phase is closed (at the next
gate, or with `--final`); the run span is sent once, with `--final` (Phase 6 closure).

Metrics: gauges with the run's current totals (re-sent at each export; the last value wins): tokens by phase, model
and type; API-equivalent cost by phase; phase duration; gates, sub-agents, compactions, check runs and failures,
guard blocks. Run, phase, model, role, script and gate are data-point attributes (Prometheus labels `qr_run`,
`qr_phase`, ...), never resource attributes.

Content: metadata only. Gate questions and answers are cut to 120 characters and pass through the same redaction as
the event file; no prompt text, tool input or output is sent.
"""
from __future__ import annotations

import calendar
import hashlib
import json
import os
import time
import urllib.request

import _http
import _paths
import _tools
import _usage

SCOPE = {"name": "quality-runner", "version": "1"}


def hexid(*parts, n: int = 16) -> str:
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode()).hexdigest()[:n]


def nanos(ts: str | None) -> str:
    if not ts:
        return str(int(time.time() * 1e9))
    try:
        return str(calendar.timegm(time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S")) * 1_000_000_000)
    except ValueError:
        return str(int(time.time() * 1e9))


def kv(attrs: dict) -> list[dict]:
    out = []
    for k, v in attrs.items():
        if v is None or v == "" or v == [] or v == {}:
            continue
        if isinstance(v, bool):
            val = {"boolValue": v}
        elif isinstance(v, int):
            val = {"intValue": str(v)}
        elif isinstance(v, float):
            val = {"doubleValue": v}
        elif isinstance(v, (list, dict)):
            val = {"stringValue": json.dumps(v, ensure_ascii=False)}
        else:
            val = {"stringValue": str(v)}
        out.append({"key": k, "value": val})
    return out


def short(t, n: int = 120) -> str | None:
    t = str(t or "").strip()
    return (t[:n - 1] + "…") if len(t) > n else (t or None)


def tools_attr(tc: dict | None, n: int = 8) -> str | None:
    """`Read 12, Bash|git 3, mcp__playwright__browser_click 2 (1 failed)` - the heaviest tools of a span."""
    if not tc:
        return None
    rows = sorted(tc.items(), key=lambda kv: -kv[1][0])[:n]
    return ", ".join(f"{k} {r[0]}" + (f" ({r[1]} failed)" if r[1] else "") + (f" ({r[2]} denied)" if r[2] else "")
                     for k, r in rows) + (" …" if len(tc) > n else "")


class Builder:
    """Spans and metrics of one run. ``phase_of(ts)`` labels a row; ``open_phase`` names the phase the open tail
    (rows after the last phase commit) belongs to - the phase whose gate is being shown."""

    def __init__(self, run: str, project: str, evs: list[dict], summary: dict, phase_of, open_phase: str | None,
                 prices: _usage.Prices, browser_prefixes=()):
        self.run, self.project, self.evs, self.S, self.prices = run, project, evs, summary, prices
        self.browser_prefixes = list(browser_prefixes or [])
        self.trace = hexid("qr-run", run, n=32)
        self.root = hexid("run", run)
        self._phase_of, self.open_phase = phase_of, open_phase
        self.spans: list[dict] = []

    def phase(self, ts: str) -> str | None:
        p = self._phase_of(ts or "")
        return self.open_phase if _usage.is_tail(p) else p

    def span(self, key, name, start, end, parent, attrs, error: str | None = None) -> None:
        s = {"traceId": self.trace, "spanId": hexid(self.run, *key), "parentSpanId": parent, "name": name,
             "kind": 1, "startTimeUnixNano": nanos(start), "endTimeUnixNano": nanos(end or start),
             "attributes": kv({"qr.run": self.run, "qr.project": self.project, **attrs})}
        if error is not None:
            s["status"] = {"code": 2, "message": error[:200]}
        self.spans.append(s)

    def phase_span_id(self, ph: str) -> str:
        return hexid(self.run, "phase", ph)

    # -- spans -------------------------------------------------------------------------------------------------
    def build_spans(self, final: bool) -> None:
        evs = self.evs
        phases: dict[str, list[str]] = {}
        for e in evs:
            ph = self.phase(e.get("ts"))
            if ph:
                phases.setdefault(ph, []).append(e.get("ts") or "")
        for ph, tss in phases.items():
            if ph == self.open_phase and not final:
                continue                       # the gate answer and the phase commit come later: sent by a later export
            acc = self.S["usage"]["phases"].get(ph)
            attrs = {"qr.phase": ph}
            if acc:
                attrs["qr.tokens"] = _usage.total(acc)
                if self.prices.table:
                    attrs["qr.cost.api_equivalent"] = round(self.prices.cost(acc)[0], 4)
            self.span(("phase", ph), f"phase {ph}", min(tss), max(tss), self.root, attrs)
        last_prompt: dict[str, str] = {}
        agents: dict[str, dict] = {}
        seen: dict[tuple, int] = {}
        for e in evs:
            ev, ts, sid = e.get("ev"), e.get("ts") or "", e.get("sid") or ""
            k0 = (ev, sid, ts, e.get("script") or "")
            seen[k0] = seen.get(k0, 0) + 1
            i = f"{e.get('script') or ''}#{seen[k0]}"     # stable across exports (rows only ever get added)
            ph = self.phase(ts)
            if not ph:
                continue
            parent = self.phase_span_id(ph)
            base = {"qr.phase": ph, "session.id": sid}
            if ev == "prompt":
                last_prompt[sid] = ts
            elif ev == "turn":
                t = _usage.empty()
                _usage.add(t, e.get("usage"))
                bt = _usage.by_type(t)
                self.span(("turn", sid, ts, i), "turn", last_prompt.get(sid, ts), ts, parent,
                          {**base, "qr.context.peak": e.get("ctx"), "qr.tokens": _usage.total(t) or None,
                           "qr.tokens.input": bt["in"] or None, "qr.tokens.output": bt["out"] or None,
                           "qr.tokens.cache_write": bt["cw"] or None, "qr.tokens.cache_read": bt["cr"] or None,
                           "qr.asked": bool(e.get("q")) or None, "qr.gate": bool(e.get("gate") or e.get("gate_form")) or None,
                           "qr.tools": tools_attr(e.get("tc"))})
                last_prompt[sid] = ts
            elif ev in ("agent", "agent-start", "agent-end") and e.get("id"):
                a = agents.setdefault(e["id"], {"start": ts, "phase": ph, "sid": sid})
                for k in ("type", "model", "effort", "calls", "ms", "bg"):
                    if e.get(k) not in (None, ""):
                        a[k] = e[k]
                if ev == "agent-end":
                    a["end"] = ts
                    a["tc"] = e.get("tc") or a.get("tc")
                    a["usage"] = e.get("usage") or a.get("usage")
                    a["total"] = e.get("usage_sum") or a.get("total")
            elif ev == "check":
                bad = e.get("status") not in (None, "pass", "released", "ok")
                self.span(("check", sid, ts, i), f"check {e.get('script')}", ts, ts, parent,
                          {**base, "qr.script": e.get("script"), "qr.subcommand": e.get("sub"),
                           "qr.exit_code": e.get("exit"), "qr.status": e.get("status"), "qr.actor": e.get("by")},
                          error=short(e.get("reason")) or str(e.get("status")) if bad else None)
            elif ev == "guard":
                self.span(("guard", sid, ts, i), "guard block", ts, ts, parent,
                          {**base, "qr.gates": ",".join(e.get("gates") or []), "qr.tool": e.get("tool"),
                           "qr.actor": e.get("by")}, error=short(e.get("reason")) or "blocked")
            elif ev == "compact":
                self.span(("compact", sid, ts, i), "compaction", ts, ts, parent,
                          {**base, "qr.trigger": e.get("trigger"), "qr.tokens.before": e.get("pre"),
                           "qr.tokens.after": e.get("post")})
            elif ev == "commit":
                self.span(("commit", e.get("sha"), ts), "commit", ts, ts, parent,
                          {**base, "qr.commit": e.get("sha"), "qr.subject": short(e.get("subject"))})
        for aid, a in agents.items():
            if not a.get("end"):
                continue                       # still running: sent by a later export
            acc = _usage.empty()
            _usage.add(acc, a.get("usage"))
            if not a.get("usage") and a.get("total"):
                acc["unsplit"] = int(a["total"])
            self.span(("agent", aid), f"sub-agent {a.get('type', '?')}", a["start"], a["end"],
                      self.phase_span_id(a["phase"]),
                      {"qr.phase": a["phase"], "session.id": a["sid"], "qr.agent.id": aid, "qr.role": a.get("type"),
                       "gen_ai.request.model": a.get("model"), "qr.effort": a.get("effort"),
                       "qr.tool_calls": a.get("calls"), "qr.tokens": _usage.total(acc) or None,
                       "qr.background": a.get("bg"), "qr.tools": tools_attr(a.get("tc"))})
        for g in self.S["gates"]:
            ph = self.phase(g["ts"])
            if not ph or not g.get("answer_ts") and g.get("via") != "ask":
                continue                       # unanswered: sent once answered
            self.span(("gate", g["ts"]), "gate", g["ts"], g.get("answer_ts") or g["ts"], self.phase_span_id(ph),
                      {"qr.phase": ph, "qr.gate.via": g.get("via"), "qr.gate.question": short(g.get("ask")),
                       "qr.gate.answer": short(g.get("answer")), "qr.gate.answer_kind": g.get("kind")})
        if final and evs:
            run_acc = self.S["usage"]["run"]
            attrs = {"qr.tokens": _usage.total(run_acc) or None, "qr.sessions": len(self.S["sessions"])}
            if self.prices.table:
                attrs["qr.cost.api_equivalent"] = round(self.prices.cost(run_acc)[0], 4)
            self.spans.append({"traceId": self.trace, "spanId": self.root, "name": f"run {self.run}", "kind": 1,
                               "startTimeUnixNano": nanos(evs[0].get("ts")), "endTimeUnixNano": nanos(evs[-1].get("ts")),
                               "attributes": kv({"qr.run": self.run, "qr.project": self.project, **attrs})})

    # -- metrics -----------------------------------------------------------------------------------------------
    def metrics(self) -> list[dict]:
        now = nanos(None)
        series: dict[str, list[dict]] = {}

        def point(name, value, **attrs):
            dp = {"attributes": kv({"qr.run": self.run, "qr.project": self.project, **attrs}), "timeUnixNano": now}
            dp["asDouble" if isinstance(value, float) else "asInt"] = value if isinstance(value, float) else str(int(value))
            series.setdefault(name, []).append(dp)

        U = self.S["usage"]
        labelled = {}
        for k, acc in U["phases"].items():
            ph = self.phase_label(k)
            labelled.setdefault(ph, _usage.empty())
            _usage.merge(labelled[ph], acc)
        for ph, acc in labelled.items():
            for model, row in acc["models"].items():
                for t in _usage.KEYS:
                    if row[t]:
                        point("qr.tokens", row[t], **{"qr.phase": ph, "gen_ai.request.model": model,
                                                      "qr.token.type": _usage.LABELS[t].replace(" ", "_")})
            if acc["unsplit"]:
                point("qr.tokens", acc["unsplit"], **{"qr.phase": ph, "gen_ai.request.model": "unknown",
                                                      "qr.token.type": "without_split"})
            if self.prices.table:
                point("qr.cost.api_equivalent", round(self.prices.cost(acc)[0], 4), **{"qr.phase": ph,
                                                                                        "qr.currency": self.prices.currency})
        spans_by_phase: dict[str, list[str]] = {}
        for e in self.evs:
            spans_by_phase.setdefault(self.phase_label(self._phase_of(e.get("ts") or "")), []).append(e.get("ts") or "")
        for ph, tss in spans_by_phase.items():
            d = (int(nanos(max(tss))) - int(nanos(min(tss)))) // 1_000_000_000
            point("qr.phase.duration", d, **{"qr.phase": ph, "qr.unit": "s"})
        gates: dict[str, int] = {}
        for g in self.S["gates"]:
            ph = self.phase_label(self._phase_of(g["ts"]))
            gates[ph] = gates.get(ph, 0) + 1
        for ph, n in gates.items():
            point("qr.gates", n, **{"qr.phase": ph})
        roles: dict[tuple, int] = {}
        for a in self.S["agents"]:
            k = (self.phase_label(a["phase"]), a.get("type") or "?")
            roles[k] = roles.get(k, 0) + 1
        for (ph, role), n in roles.items():
            point("qr.agents", n, **{"qr.phase": ph, "qr.role": role})
        point("qr.compactions", len(self.S["compacts"]))
        for name, c in self.S["checks"].items():
            point("qr.checks", c["runs"], **{"qr.script": name})
            point("qr.check.failures", c["failed"], **{"qr.script": name})
        for g, n in self.S["guards"].items():
            point("qr.guard.blocks", n, **{"qr.gate": g})
        tool_rows = [{**r, "phase": self.phase_label(r["phase"])} for r in self.S.get("tools") or []]
        for r in tool_rows:
            tool, server, prog = _tools.split(r["key"])
            lab = {"qr.phase": r["phase"], "qr.actor": r["actor"], "qr.tool": tool, "qr.mcp_server": server,
                   "qr.program": prog}
            for outcome, n in (("ok", r["calls"] - r["failed"] - r["denied"]), ("failed", r["failed"]),
                               ("denied", r["denied"])):
                if n:
                    point("qr.tool.calls", n, **lab, **{"qr.outcome": outcome})
            if r["ms"]:
                point("qr.tool.duration", round(r["ms"] / 1000, 3), **lab)
                point("qr.tool.duration.max", round(r["max_ms"] / 1000, 3), **lab)
        for c in _tools.choices(tool_rows, self.browser_prefixes):
            point("qr.tool.choice", c["calls"], **{"qr.phase": c["phase"], "qr.job": c["job"], "qr.tool": c["tool"],
                                                   "qr.expected": c["expected"]})
        return [{"name": n, "unit": "", "gauge": {"dataPoints": dps}} for n, dps in series.items()]

    def phase_label(self, p: str) -> str:
        return (self.open_phase or p) if _usage.is_tail(p) else p


def payloads(service: str, resource: dict, spans: list[dict], metrics: list[dict]) -> tuple[dict, dict]:
    res = {"attributes": kv({"service.name": service, **resource})}
    traces = {"resourceSpans": [{"resource": res, "scopeSpans": [{"scope": SCOPE, "spans": spans}]}]}
    mets = {"resourceMetrics": [{"resource": res, "scopeMetrics": [{"scope": SCOPE, "metrics": metrics}]}]}
    return traces, mets


def headers_from_env(name: str) -> dict:
    """``k=v,k2=v2`` from the named environment variable (the OTEL_EXPORTER_OTLP_HEADERS form)."""
    raw = os.environ.get(name, "") if name else ""
    out = {}
    for part in raw.split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = urllib.request.unquote(v.strip())
    return out


def post(url: str, body: dict, headers: dict, timeout: float) -> None:
    _http.send_json(url, body, headers, timeout)


class OtlpHttpExporter:
    """Where the payloads go. The exporter is the one place that knows the transport (OTLP/HTTP JSON): another
    backend (a file, OTLP/gRPC) is another class with the same `endpoint` and `send(traces, metrics, on_traces)`."""

    def __init__(self, cfg):
        self.endpoint = str(cfg.get("observability.endpoint") or "http://localhost:4318").rstrip("/")
        self.headers = headers_from_env(str(cfg.get("observability.headers_env") or ""))
        self.timeout = float(cfg.get("observability.timeout_s") or 5)

    def send(self, traces: dict | None, metrics: dict, on_traces=None) -> None:
        """Traces first (then `on_traces()` - the caller records the sent spans), then metrics. Raises on failure."""
        if traces is not None:
            post(self.endpoint + "/v1/traces", traces, self.headers, self.timeout)
            if on_traces:
                on_traces()
        post(self.endpoint + "/v1/metrics", metrics, self.headers, self.timeout)


def state_file(run: str) -> str:
    return str(_paths.state("otel") / (hexid("state", run) + ".json"))


def load_sent(run: str) -> set:
    try:
        with open(state_file(run), encoding="utf-8") as f:
            return set(json.load(f).get("sent") or [])
    except (OSError, ValueError):
        return set()


def save_sent(run: str, sent: set) -> None:
    p = state_file(run)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"run": run, "sent": sorted(sent)}, f)
