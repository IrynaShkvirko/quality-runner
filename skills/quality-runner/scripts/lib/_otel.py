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


def hexid(*parts, length: int = 16) -> str:
    return hashlib.sha256("\x1f".join(str(part) for part in parts).encode()).hexdigest()[:length]


def nanos(ts: str | None) -> str:
    if not ts:
        return str(int(time.time() * 1e9))
    try:
        return str(calendar.timegm(time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S")) * 1_000_000_000)
    except ValueError:
        return str(int(time.time() * 1e9))


def otlp_attributes(attrs: dict) -> list[dict]:
    out = []
    for key, value in attrs.items():
        if value is None or value == "" or value == [] or value == {}:
            continue
        if isinstance(value, bool):
            val = {"boolValue": value}
        elif isinstance(value, int):
            val = {"intValue": str(value)}
        elif isinstance(value, float):
            val = {"doubleValue": value}
        elif isinstance(value, (list, dict)):
            val = {"stringValue": json.dumps(value, ensure_ascii=False)}
        else:
            val = {"stringValue": str(value)}
        out.append({"key": key, "value": val})
    return out


def short(text, limit: int = 120) -> str | None:
    text = str(text or "").strip()
    return (text[:limit - 1] + "…") if len(text) > limit else (text or None)


def tools_attr(tally: dict | None, limit: int = 8) -> str | None:
    """`Read 12, Bash|git 3, mcp__playwright__browser_click 2 (1 failed)` - the heaviest tools of a span."""
    if not tally:
        return None
    rows = sorted(tally.items(), key=lambda item: -item[1][0])[:limit]
    return ", ".join(f"{key} {row[0]}" + (f" ({row[1]} failed)" if row[1] else "") + (f" ({row[2]} denied)" if row[2] else "")
                     for key, row in rows) + (" …" if len(tally) > limit else "")


class Builder:
    """Spans and metrics of one run. ``phase_of(ts)`` labels a row; ``open_phase`` names the phase the open tail
    (rows after the last phase commit) belongs to - the phase whose gate is being shown."""

    def __init__(self, run: str, project: str, evs: list[dict], summary: dict, phase_of, open_phase: str | None,
                 prices: _usage.Prices, browser_prefixes=()):
        self.run, self.project, self.evs, self.summary, self.prices = run, project, evs, summary, prices
        self.browser_prefixes = list(browser_prefixes or [])
        self.trace = hexid("qr-run", run, length=32)
        self.root = hexid("run", run)
        self._phase_of, self.open_phase = phase_of, open_phase
        self.spans: list[dict] = []

    def phase(self, ts: str) -> str | None:
        label = self._phase_of(ts or "")
        return self.open_phase if _usage.is_tail(label) else label

    def span(self, key, name, start, end, parent, attrs, error: str | None = None) -> None:
        span = {"traceId": self.trace, "spanId": hexid(self.run, *key), "parentSpanId": parent, "name": name,
             "kind": 1, "startTimeUnixNano": nanos(start), "endTimeUnixNano": nanos(end or start),
             "attributes": otlp_attributes({"qr.run": self.run, "qr.project": self.project, **attrs})}
        if error is not None:
            span["status"] = {"code": 2, "message": error[:200]}
        self.spans.append(span)

    def phase_span_id(self, phase: str) -> str:
        return hexid(self.run, "phase", phase)

    # -- spans -------------------------------------------------------------------------------------------------
    def build_spans(self, final: bool) -> None:
        evs = self.evs
        phases: dict[str, list[str]] = {}
        for event in evs:
            phase = self.phase(event.get("ts"))
            if phase:
                phases.setdefault(phase, []).append(event.get("ts") or "")
        for phase, tss in phases.items():
            if phase == self.open_phase and not final:
                continue                       # the gate answer and the phase commit come later: sent by a later export
            acc = self.summary["usage"]["phases"].get(phase)
            attrs = {"qr.phase": phase}
            if acc:
                attrs["qr.tokens"] = _usage.total(acc)
                if self.prices.table:
                    attrs["qr.cost.api_equivalent"] = round(self.prices.cost(acc)[0], 4)
            self.span(("phase", phase), f"phase {phase}", min(tss), max(tss), self.root, attrs)
        last_prompt: dict[str, str] = {}
        agents: dict[str, dict] = {}
        seen: dict[tuple, int] = {}
        for event in evs:
            kind, ts, sid = event.get("ev"), event.get("ts") or "", event.get("sid") or ""
            check_key = (kind, sid, ts, event.get("script") or "")
            seen[check_key] = seen.get(check_key, 0) + 1
            i = f"{event.get('script') or ''}#{seen[check_key]}"     # stable across exports (rows only ever get added)
            phase = self.phase(ts)
            if not phase:
                continue
            parent = self.phase_span_id(phase)
            base = {"qr.phase": phase, "session.id": sid}
            if kind == "prompt":
                last_prompt[sid] = ts
            elif kind == "turn":
                turn_usage = _usage.empty()
                _usage.add(turn_usage, event.get("usage"))
                by_type = _usage.by_type(turn_usage)
                self.span(("turn", sid, ts, i), "turn", last_prompt.get(sid, ts), ts, parent,
                          {**base, "qr.context.peak": event.get("ctx"), "qr.tokens": _usage.total(turn_usage) or None,
                           "qr.tokens.input": by_type["in"] or None, "qr.tokens.output": by_type["out"] or None,
                           "qr.tokens.cache_write": by_type["cw"] or None, "qr.tokens.cache_read": by_type["cr"] or None,
                           "qr.asked": bool(event.get("q")) or None, "qr.gate": bool(event.get("gate") or event.get("gate_form")) or None,
                           "qr.tools": tools_attr(event.get("tc"))})
                last_prompt[sid] = ts
            elif kind in ("agent", "agent-start", "agent-end") and event.get("id"):
                agent = agents.setdefault(event["id"], {"start": ts, "phase": phase, "sid": sid})
                for key in ("type", "model", "effort", "calls", "ms", "bg"):
                    if event.get(key) not in (None, ""):
                        agent[key] = event[key]
                if kind == "agent-end":
                    agent["end"] = ts
                    agent["tc"] = event.get("tc") or agent.get("tc")
                    agent["usage"] = event.get("usage") or agent.get("usage")
                    agent["total"] = event.get("usage_sum") or agent.get("total")
            elif kind == "check":
                bad = event.get("status") not in (None, "pass", "released", "ok")
                self.span(("check", sid, ts, i), f"check {event.get('script')}", ts, ts, parent,
                          {**base, "qr.script": event.get("script"), "qr.subcommand": event.get("sub"),
                           "qr.exit_code": event.get("exit"), "qr.status": event.get("status"), "qr.actor": event.get("by")},
                          error=short(event.get("reason")) or str(event.get("status")) if bad else None)
            elif kind == "guard":
                self.span(("guard", sid, ts, i), "guard block", ts, ts, parent,
                          {**base, "qr.gates": ",".join(event.get("gates") or []), "qr.tool": event.get("tool"),
                           "qr.actor": event.get("by")}, error=short(event.get("reason")) or "blocked")
            elif kind == "compact":
                self.span(("compact", sid, ts, i), "compaction", ts, ts, parent,
                          {**base, "qr.trigger": event.get("trigger"), "qr.tokens.before": event.get("pre"),
                           "qr.tokens.after": event.get("post")})
            elif kind == "commit":
                self.span(("commit", event.get("sha"), ts), "commit", ts, ts, parent,
                          {**base, "qr.commit": event.get("sha"), "qr.subject": short(event.get("subject"))})
        for aid, agent in agents.items():
            if not agent.get("end"):
                continue                       # still running: sent by a later export
            acc = _usage.empty()
            _usage.add(acc, agent.get("usage"))
            if not agent.get("usage") and agent.get("total"):
                acc["unsplit"] = int(agent["total"])
            self.span(("agent", aid), f"sub-agent {agent.get('type', '?')}", agent["start"], agent["end"],
                      self.phase_span_id(agent["phase"]),
                      {"qr.phase": agent["phase"], "session.id": agent["sid"], "qr.agent.id": aid, "qr.role": agent.get("type"),
                       "gen_ai.request.model": agent.get("model"), "qr.effort": agent.get("effort"),
                       "qr.tool_calls": agent.get("calls"), "qr.tokens": _usage.total(acc) or None,
                       "qr.background": agent.get("bg"), "qr.tools": tools_attr(agent.get("tc"))})
        for gate in self.summary["gates"]:
            phase = self.phase(gate["ts"])
            if not phase or not gate.get("answer_ts") and gate.get("via") != "ask":
                continue                       # unanswered: sent once answered
            self.span(("gate", gate["ts"]), "gate", gate["ts"], gate.get("answer_ts") or gate["ts"], self.phase_span_id(phase),
                      {"qr.phase": phase, "qr.gate.via": gate.get("via"), "qr.gate.question": short(gate.get("ask")),
                       "qr.gate.answer": short(gate.get("answer")), "qr.gate.answer_kind": gate.get("kind")})
        if final and evs:
            run_acc = self.summary["usage"]["run"]
            attrs = {"qr.tokens": _usage.total(run_acc) or None, "qr.sessions": len(self.summary["sessions"])}
            if self.prices.table:
                attrs["qr.cost.api_equivalent"] = round(self.prices.cost(run_acc)[0], 4)
            self.spans.append({"traceId": self.trace, "spanId": self.root, "name": f"run {self.run}", "kind": 1,
                               "startTimeUnixNano": nanos(evs[0].get("ts")), "endTimeUnixNano": nanos(evs[-1].get("ts")),
                               "attributes": otlp_attributes({"qr.run": self.run, "qr.project": self.project, **attrs})})

    # -- metrics -----------------------------------------------------------------------------------------------
    def metrics(self) -> list[dict]:
        now = nanos(None)
        series: dict[str, list[dict]] = {}

        def point(name, value, **attrs):
            data_point = {"attributes": otlp_attributes({"qr.run": self.run, "qr.project": self.project, **attrs}), "timeUnixNano": now}
            data_point["asDouble" if isinstance(value, float) else "asInt"] = value if isinstance(value, float) else str(int(value))
            series.setdefault(name, []).append(data_point)

        usage_all = self.summary["usage"]
        labelled = {}
        for key, acc in usage_all["phases"].items():
            phase = self.phase_label(key)
            labelled.setdefault(phase, _usage.empty())
            _usage.merge(labelled[phase], acc)
        for phase, acc in labelled.items():
            for model, row in acc["models"].items():
                for token_type in _usage.KEYS:
                    if row[token_type]:
                        point("qr.tokens", row[token_type], **{"qr.phase": phase, "gen_ai.request.model": model,
                                                      "qr.token.type": _usage.LABELS[token_type].replace(" ", "_")})
            if acc["unsplit"]:
                point("qr.tokens", acc["unsplit"], **{"qr.phase": phase, "gen_ai.request.model": "unknown",
                                                      "qr.token.type": "without_split"})
            if self.prices.table:
                point("qr.cost.api_equivalent", round(self.prices.cost(acc)[0], 4), **{"qr.phase": phase,
                                                                                        "qr.currency": self.prices.currency})
        spans_by_phase: dict[str, list[str]] = {}
        for event in self.evs:
            spans_by_phase.setdefault(self.phase_label(self._phase_of(event.get("ts") or "")), []).append(event.get("ts") or "")
        for phase, tss in spans_by_phase.items():
            duration = (int(nanos(max(tss))) - int(nanos(min(tss)))) // 1_000_000_000
            point("qr.phase.duration", duration, **{"qr.phase": phase, "qr.unit": "s"})
        gates: dict[str, int] = {}
        for gate in self.summary["gates"]:
            phase = self.phase_label(self._phase_of(gate["ts"]))
            gates[phase] = gates.get(phase, 0) + 1
        for phase, count in gates.items():
            point("qr.gates", count, **{"qr.phase": phase})
        roles: dict[tuple, int] = {}
        for agent in self.summary["agents"]:
            key = (self.phase_label(agent["phase"]), agent.get("type") or "?")
            roles[key] = roles.get(key, 0) + 1
        for (phase, role), count in roles.items():
            point("qr.agents", count, **{"qr.phase": phase, "qr.role": role})
        point("qr.compactions", len(self.summary["compacts"]))
        for name, check in self.summary["checks"].items():
            point("qr.checks", check["runs"], **{"qr.script": name})
            point("qr.check.failures", check["failed"], **{"qr.script": name})
        for gate, count in self.summary["guards"].items():
            point("qr.guard.blocks", count, **{"qr.gate": gate})
        tool_rows = [{**tool_row, "phase": self.phase_label(tool_row["phase"])} for tool_row in self.summary.get("tools") or []]
        for tool_row in tool_rows:
            tool, server, prog = _tools.split(tool_row["key"])
            lab = {"qr.phase": tool_row["phase"], "qr.actor": tool_row["actor"], "qr.tool": tool, "qr.mcp_server": server,
                   "qr.program": prog}
            for outcome, count in (("ok", tool_row["calls"] - tool_row["failed"] - tool_row["denied"]), ("failed", tool_row["failed"]),
                               ("denied", tool_row["denied"])):
                if count:
                    point("qr.tool.calls", count, **lab, **{"qr.outcome": outcome})
            if tool_row["ms"]:
                point("qr.tool.duration", round(tool_row["ms"] / 1000, 3), **lab)
                point("qr.tool.duration.max", round(tool_row["max_ms"] / 1000, 3), **lab)
        for check in _tools.choices(tool_rows, self.browser_prefixes):
            point("qr.tool.choice", check["calls"], **{"qr.phase": check["phase"], "qr.job": check["job"], "qr.tool": check["tool"],
                                                   "qr.expected": check["expected"]})
        return [{"name": count, "unit": "", "gauge": {"dataPoints": dps}} for count, dps in series.items()]

    def phase_label(self, label: str) -> str:
        return (self.open_phase or label) if _usage.is_tail(label) else label


def payloads(service: str, resource: dict, spans: list[dict], metrics: list[dict]) -> tuple[dict, dict]:
    res = {"attributes": otlp_attributes({"service.name": service, **resource})}
    traces = {"resourceSpans": [{"resource": res, "scopeSpans": [{"scope": SCOPE, "spans": spans}]}]}
    mets = {"resourceMetrics": [{"resource": res, "scopeMetrics": [{"scope": SCOPE, "metrics": metrics}]}]}
    return traces, mets


def headers_from_env(name: str) -> dict:
    """``k=v,k2=v2`` from the named environment variable (the OTEL_EXPORTER_OTLP_HEADERS form)."""
    raw = os.environ.get(name, "") if name else ""
    out = {}
    for part in raw.split(","):
        if "=" in part:
            key, value = part.split("=", 1)
            out[key.strip()] = urllib.request.unquote(value.strip())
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
        with open(state_file(run), encoding="utf-8") as handle:
            return set(json.load(handle).get("sent") or [])
    except (OSError, ValueError):
        return set()


def save_sent(run: str, sent: set) -> None:
    path = state_file(run)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"run": run, "sent": sorted(sent)}, handle)
