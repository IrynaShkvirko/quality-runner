#!/usr/bin/env python3
"""The shareable run report: one Markdown page and a JSON sidecar per run, with every number taken from the artifacts.

WHY. The Phase 6 report is written for the gate and lives inside the feature note, next to code addresses. People who
were not at the gates need one page they can read and forward; a central store (a bucket, a repository, a dashboard)
needs the same facts as data. The model writes only the summary and the risks; the numbers come from here, so the page
cannot drift from the test-case file, the writes file and the context file.

  run-report.py build --feature KEY --module M --tc FILE [--platform P] [--env E] [--build B] [--run R] [--date D]
      Writes `<reports.dir>/<key>.md` and `<key>.json` (key: `reports.key`, default `{project}/{module}/{feature}/{run}`;
      run default `<date>-<platform>`). Counts every case of the test-case file into one bucket: the live labels
      ✅ 🔴 🟡 🟣 ⚪ ❌ (references/5-verdicts.md), `static only` (no live verdict, `**Static verdict:** ✅`), `deferred`
      (`Deferred reason`), `no verdict`. Bugs and duplicates come from the writes file (`tracker.write_log`), the
      `Context gaps:` line from the context file, the last `Context freshness:` result from its Freshness log, tokens and
      the API-equivalent cost from the run's event file (`<qa.runs>/<run>.events.jsonl`, counted up to the moment of
      the build, which the block names so `check` recounts the same rows; `[pricing]` in the config). The
      generated blocks sit between `<!-- generated:… -->` markers; `## Summary` and `## Risks and open questions` carry
      a `{write …}` placeholder for the agent.
  run-report.py check --feature KEY --module M --tc FILE [same options as build]
      Recomputes the blocks and compares them with the page (an edited number is a violation), requires both
      placeholders replaced, refuses code addresses and method jargon in the written sections, and copies the summary
      and the risks into the JSON. Exit 2 on any problem.
  run-report.py publish --feature KEY --module M --target NAME [--run R] [--date D] [--dry-run]
      Runs the `[[reports.publish]]` target NAME: its `command`, split like a shell line, with `{md}`, `{json}`,
      `{key}`, `{feature}` filled in (no shell, so no injection). The last line of its output that looks like a URL is
      returned as `url`. The agent asks the human before the first publish to a target and records it in the writes
      file (`publish`).

JSON schema `quality-runner/run-report@1`: project, module, feature, ticket, pull_requests, platform, environment,
build, date, run, key, cases {total, live: {passed, failed, candidate, refuted_static, blocked, not_executed},
static_only, deferred, no_verdict}, bugs [{finding, title, ticket, status}], duplicates [{finding, of}],
context {gaps, freshness}, usage {recorded, reason | recorded_up_to, tokens {total, input, output, cache_write,
cache_read, without_split}, phases {phase: tokens}, api_equivalent_cost, cost_lower_bound, unpriced_models, currency,
prices_as_of}, links {test_cases, note, context, writes}, summary, risks.

Exit codes: 0 pass · 2 violation · 3 config · 4 input missing · 64 usage · 1 internal error.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common
import _config
import _context
import _events
import _md
import _publish
import _usage
import _wording

GATE = "run-report"
SCHEMA = "quality-runner/run-report@1"
TC_HEAD = re.compile(r"^#{3,4} (TC-[0-9A-Z]+\.[0-9]+[a-z]?)\b", re.M)
LIVE = re.compile(r"\*\*Live verdict:\*\*\s*(\S+)")
BUCKETS = {"✅": "passed", "🔴": "failed", "⚠️": "failed", "🟡": "candidate", "🟣": "refuted_static",
           "⚪": "blocked", "❌": "not_executed"}
SUMMARY_PH = "{write the summary: 2–3 sentences — what was tested and the verdict}"
UPTO = re.compile(r"Recorded up to (\S+?)\.(?:\s|$)")
RISKS_PH = "{write the risks and open questions: unanswered decisions, rules that stayed code-only, blind spots}"


slug = _common.slug


def count_cases(text: str) -> tuple[dict, dict]:
    parts = TC_HEAD.split(text)
    live = {v: 0 for v in ("passed", "failed", "candidate", "refuted_static", "blocked", "not_executed")}
    out = {"total": 0, "static_only": 0, "deferred": 0, "no_verdict": 0}
    ids = {"deferred": [], "blocked": [], "not_executed": [], "no_verdict": [], "failed": []}
    for i in range(1, len(parts), 2):
        tid, sec = parts[i], parts[i + 1]
        out["total"] += 1
        m = LIVE.search(sec)
        if m:
            mark = next((k for k in BUCKETS if m.group(1).startswith(k)), None)
            bucket = BUCKETS.get(mark, "not_executed")
            live[bucket] += 1
            if bucket in ids:
                ids[bucket].append(tid)
        elif "**Static verdict:** ✅" in sec:
            out["static_only"] += 1
        elif "Deferred reason" in sec:
            out["deferred"] += 1
            ids["deferred"].append(tid)
        else:
            out["no_verdict"] += 1
            ids["no_verdict"].append(tid)
    out["live"] = live
    return out, ids


table = _md.table_rows
section = _md.section


def gather(cfg, a) -> dict:
    tc_text = _common.read_text(a.tc, "test-case file")
    cases, ids = count_cases(tc_text)
    date = a.date or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    run = a.run or f"{date}-{a.platform or 'all'}"
    project = str(cfg.get("project.name") or "project")
    key_t = str(cfg.get("reports.key") or "{project}/{module}/{feature}/{run}")
    key = key_t.format(project=slug(project), module=slug(a.module), feature=slug(a.feature), run=slug(run),
                       date=date, platform=slug(a.platform or "all"))
    links = {"test_cases": cfg.rel(a.tc)}
    bugs, dups, writes_ok = [], [], False
    try:
        wpath = cfg.path("tracker.write_log", feature=a.feature)
    except _config.ConfigError:
        wpath = None
    if wpath and wpath.is_file():
        wt = wpath.read_text(encoding="utf-8")
        writes_ok = True
        links["writes"] = cfg.rel(wpath)
        for r in table(section(wt, "Bugs")):
            if len(r) >= 3:
                t = r[2]
                status = ("created" if re.fullmatch(r"[A-Z][A-Z0-9]+-\d+", t) else
                          "created by hand" if t.lower().startswith("human:") else "not filed")
                bugs.append({"finding": r[0], "title": r[1], "ticket": t, "status": status})
        for r in table(section(wt, "Duplicate search")):
            if len(r) >= 5 and r[4].startswith("duplicate of"):
                dups.append({"finding": r[0], "of": r[4][len("duplicate of"):].strip()})
    gaps, fresh, prs = "Context gaps: no context file", "Context freshness: no context file", []
    try:
        cpath = cfg.path("context.file", feature=a.feature)
    except _config.ConfigError:
        cpath = None
    if cpath and cpath.is_file():
        links["context"] = cfg.rel(cpath)
        _, summ = _context.check_file(cfg, cpath)
        gaps = summ["gaps_line"]
        ct = cpath.read_text(encoding="utf-8")
        prs = [m.group(1) for m in re.finditer(r"^### CTX-\d+ · pr · (.+?)\s*$", ct, re.M)]
        log = table(section(ct, "Freshness"))
        fresh = (log[-1][2] if log and len(log[-1]) > 2 and log[-1][2].startswith("Context freshness:")
                 else "Context freshness: not checked after Phase 1")
    try:
        links["note"] = cfg.rel(cfg.path("qa.feature_notes", module=a.module, feature=a.feature))
    except _config.ConfigError:
        pass
    ticket = a.feature if re.fullmatch(r"[A-Z][A-Z0-9]+-\d+", a.feature) else None
    return {"schema": SCHEMA, "project": project, "module": a.module, "feature": a.feature, "ticket": ticket,
            "pull_requests": prs, "platform": a.platform or "", "environment": a.env or "", "build": a.build or "",
            "date": date, "run": run, "key": key, "cases": cases, "bugs": bugs, "duplicates": dups,
            "bugs_recorded": writes_ok, "context": {"gaps": gaps, "freshness": fresh},
            "usage": usage_data(cfg, run, getattr(a, "upto", None)), "links": links,
            "_ids": ids, "summary": "", "risks": ""}


def usage_data(cfg, run: str, upto: str | None = None) -> dict:
    """Tokens and API-equivalent cost of the run from its event file, counted up to ``upto`` (default: its last row)."""
    try:
        journal = cfg.abs(str(cfg.require("qa.runs"))) / f"{run}.md"
    except _config.ConfigError:
        return {"recorded": False, "reason": "qa.runs is not set"}
    path = Path(str(journal)[:-3] + ".events.jsonl")
    if not path.is_file():
        return {"recorded": False, "reason": f"no event file {cfg.rel(path)}"}
    evs = _events.read_events(str(path))
    upto = upto or max((e.get("ts") or "" for e in evs), default="")
    S = _events.summarize([e for e in evs if (e.get("ts") or "") <= upto])
    U, prices = S["usage"], _usage.Prices(cfg)
    run_acc = U["run"]
    if not _usage.total(run_acc):
        return {"recorded": False, "reason": "the event file has no usage rows"}
    t = _usage.by_type(run_acc)
    out = {"recorded": True, "recorded_up_to": upto,
           "tokens": {"total": _usage.total(run_acc), "input": t["in"], "output": t["out"], "cache_write": t["cw"],
                      "cache_read": t["cr"], "without_split": run_acc["unsplit"]},
           "phases": {k: _usage.total(v) for k, v in U["phases"].items()},
           "api_equivalent_cost": None, "cost_lower_bound": False, "unpriced_models": [],
           "currency": prices.currency, "prices_as_of": prices.as_of or None}
    if prices.table:
        c, miss = prices.cost(run_acc)
        out.update(api_equivalent_cost=round(c, 2), cost_lower_bound=bool(miss or run_acc["unsplit"]),
                   unpriced_models=miss, phase_costs={k: round(prices.cost(v)[0], 2) for k, v in U["phases"].items()})
    return out


def usage_block(u: dict) -> str:
    if not u.get("recorded"):
        return f"Tokens: not recorded — {u.get('reason')}."
    t, f = u["tokens"], _usage.fmt_tokens
    cost = "not configured" if u["api_equivalent_cost"] is None else \
        ("≥ " if u["cost_lower_bound"] else "") + _usage.money(u["api_equivalent_cost"], u["currency"])
    rows = ("| Tokens | Input | Output | Cache write | Cache read | Without a split | API-equivalent cost |\n"
            "|---|---|---|---|---|---|---|\n"
            f"| {f(t['total'])} | {f(t['input'])} | {f(t['output'])} | {f(t['cache_write'])} | {f(t['cache_read'])} | "
            f"{f(t['without_split'])} | {cost} |")
    pc = u.get("phase_costs") or {}
    phases = " · ".join(f"{k} {f(v)}" + (f" ({_usage.money(pc[k], u['currency'])})" if k in pc else "")
                        for k, v in u["phases"].items())
    note = ("API-equivalent cost = tokens × list prices" + (f" as of {u['prices_as_of']}" if u["prices_as_of"] else "")
            + " — what the same calls would cost through the API, not a bill."
            if u["api_equivalent_cost"] is not None else "No token prices configured ([pricing.models]).")
    if u["unpriced_models"]:
        note += " No price for " + ", ".join(u["unpriced_models"]) + "."
    return f"{rows}\n\nBy phase: {phases}\n\n{note} Recorded up to {u['recorded_up_to']}."


def blocks(d: dict) -> dict[str, str]:
    c, lv = d["cases"], d["cases"]["live"]
    numbers = ("| Cases | Passed live | Failed live | Bug candidates | Refuted by live | Blocked | Not executed | "
               "Confirmed from the code only | Deferred | No verdict |\n|---|---|---|---|---|---|---|---|---|---|\n"
               f"| {c['total']} | {lv['passed']} | {lv['failed']} | {lv['candidate']} | {lv['refuted_static']} | "
               f"{lv['blocked']} | {lv['not_executed']} | {c['static_only']} | {c['deferred']} | {c['no_verdict']} |")
    if not d["bugs_recorded"]:
        bugs = "Bugs: not recorded — no writes file for this feature."
    elif not d["bugs"]:
        bugs = "No new bugs."
    else:
        bugs = "| Finding | Title | Ticket | Status |\n|---|---|---|---|\n" + "\n".join(
            f"| {b['finding']} | {b['title']} | {b['ticket']} | {b['status']} |" for b in d["bugs"])
    if d["duplicates"]:
        bugs += "\n\nDuplicates of existing tickets: " + ", ".join(f"{x['finding']} → {x['of']}" for x in d["duplicates"])
    ids = d["_ids"]
    nc = [f"- {label}: {len(ids[k])}" + (f" ({', '.join(ids[k])})" if ids[k] else "")
          for k, label in (("blocked", "Blocked by the environment"), ("not_executed", "Not executed"),
                           ("deferred", "Deferred"), ("no_verdict", "No verdict"))]
    sources = f"- {d['context']['gaps']}\n- {d['context']['freshness']}"
    links = "\n".join(f"- {k.replace('_', ' ').capitalize()}: `{v}`" for k, v in d["links"].items())
    return {"numbers": numbers, "bugs": bugs, "not-covered": "\n".join(nc), "usage": usage_block(d["usage"]),
            "sources": sources, "links": links}


def gen(name: str, body: str) -> str:
    return f"<!-- generated:{name} -->\n{body}\n<!-- /generated:{name} -->"


def render(d: dict) -> str:
    b = blocks(d)
    head = " · ".join(x for x in (f"project {d['project']}", f"module {d['module']}",
                                  f"platform {d['platform']}" if d["platform"] else "",
                                  f"environment {d['environment']}" if d["environment"] else "",
                                  f"build {d['build']}" if d["build"] else "", f"date {d['date']}", f"run {d['run']}") if x)
    prs = f"\n> Pull requests: {', '.join(d['pull_requests'])}" if d["pull_requests"] else ""
    return (f"# Run report — {d['feature']}\n\n> {head}{prs}\n\n## Summary\n\n{SUMMARY_PH}\n\n## Numbers\n\n"
            f"{gen('numbers', b['numbers'])}\n\n## Bugs\n\n{gen('bugs', b['bugs'])}\n\n## Not covered\n\n"
            f"{gen('not-covered', b['not-covered'])}\n\n## Risks and open questions\n\n{RISKS_PH}\n\n"
            f"## Tokens and API-equivalent cost\n\n{gen('usage', b['usage'])}\n\n## Sources\n\n"
            f"{gen('sources', b['sources'])}\n\n## Links\n\n{gen('links', b['links'])}\n")


def paths(cfg, key: str) -> tuple[Path, Path]:
    base = cfg.abs(str(cfg.get("reports.dir") or "qa-work/reports/")) / key
    return base.with_suffix(".md"), base.with_suffix(".json")


def public(d: dict) -> dict:
    return {k: v for k, v in d.items() if not k.startswith("_")}


def check(cfg, d: dict, md_path: Path, json_path: Path) -> list[str]:
    text = _common.read_text(md_path, "run report")
    probs = []
    for name, body in blocks(d).items():
        m = re.search(rf"<!-- generated:{re.escape(name)} -->\n(.*?)\n<!-- /generated:{re.escape(name)} -->", text, re.S)
        if not m:
            probs.append(f"the generated block `{name}` is missing")
        elif m.group(1).strip() != body.strip():
            probs.append(f"the generated block `{name}` differs from the artifacts — run `build` again instead of editing it")
    for name, ph in (("Summary", SUMMARY_PH), ("Risks and open questions", RISKS_PH)):
        body = section(text, name).strip()
        if not body or ph in body:
            probs.append(f"`## {name}` is not written (replace the placeholder)")
            continue
        for rx, what in ((_wording.FILE_LINE, "code address"), (_wording.JARGON, "method jargon")):
            hits = sorted(set(rx.findall(body)))
            if hits:
                probs.append(f"`## {name}`: {what} — {', '.join(hits[:5])} (the report is for people outside the run)")
        d["summary" if name == "Summary" else "risks"] = body
    if not probs:
        json_path.write_text(json.dumps(public(d), ensure_ascii=False, indent=1), encoding="utf-8")
    return probs


def publish(cfg, d: dict, md: Path, js: Path, target: str, dry: bool) -> dict:
    pub = _publish.target(cfg, target)          # the target's kind decides how (_publish.KINDS)
    for p in (md, js):
        if not p.is_file():
            raise _common.InputError(f"{p} does not exist — run build and check first")
    return pub.publish({"md": md, "json": js}, {"md": str(md), "json": str(js), "key": d["key"],
                                                "feature": d["feature"]}, dry)


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    p = _common.make_parser("run-report.py", __doc__, "run-report.py build|check --feature KEY --module M --tc FILE "
                            "[...] | run-report.py publish --feature KEY --module M --target NAME [...]")
    p.add_argument("mode", choices=["build", "check", "publish"])
    p.add_argument("--feature", required=True)
    p.add_argument("--module", required=True)
    p.add_argument("--tc", help="build/check: the test-case file")
    p.add_argument("--platform", default="")
    p.add_argument("--env", default="")
    p.add_argument("--build", default="")
    p.add_argument("--run", default="")
    p.add_argument("--date", default="")
    p.add_argument("--target", help="publish: the [[reports.publish]] name")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)
    cfg = _config.load(cfg_arg)
    if a.mode == "publish":
        if not a.target:
            raise _common.UsageError("publish needs --target NAME")
        date = a.date or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
        run = a.run or f"{date}-{a.platform or 'all'}"
        key = str(cfg.get("reports.key") or "{project}/{module}/{feature}/{run}").format(
            project=slug(str(cfg.get("project.name") or "project")), module=slug(a.module), feature=slug(a.feature),
            run=slug(run), date=date, platform=slug(a.platform or "all"))
        md, js = paths(cfg, key)
        out = publish(cfg, {"key": key, "feature": a.feature}, md, js, a.target, a.dry_run)
        _common.info(f"publish {a.target}: " + (" ".join(out["command"]) if a.dry_run else (out.get("url") or "done, no URL returned")))
        _common.emit({"gate": GATE, "mode": "publish", "status": "pass", **out})
        return _common.EXIT_OK
    if not a.tc:
        raise _common.UsageError(f"{a.mode} needs --tc FILE")
    if a.mode == "check":                               # recount the usage rows the page was built from
        a.upto = None
        d0 = gather(cfg, a)
        md0 = paths(cfg, d0["key"])[0]
        m = UPTO.search(md0.read_text(encoding="utf-8")) if md0.is_file() else None
        a.upto = m.group(1) if m else None
    d = gather(cfg, a)
    md, js = paths(cfg, d["key"])
    if a.mode == "build":
        md.parent.mkdir(parents=True, exist_ok=True)
        if md.exists():
            text = md.read_text(encoding="utf-8")
            if "<!-- generated:usage -->" not in text and "\n## Sources" in text:   # a page built before T4
                text = text.replace("\n## Sources", "\n## Tokens and API-equivalent cost\n\n"
                                    + gen("usage", "") + "\n\n## Sources", 1)
            for name, body in blocks(d).items():         # keep the written sections, refresh the numbers
                text = re.sub(rf"(<!-- generated:{re.escape(name)} -->\n).*?(\n<!-- /generated:{re.escape(name)} -->)",
                              lambda m: m.group(1) + body + m.group(2), text, flags=re.S)
        else:
            text = render(d)
        md.write_text(text, encoding="utf-8")
        js.write_text(json.dumps(public(d), ensure_ascii=False, indent=1), encoding="utf-8")
        _common.info(f"run report: {cfg.rel(md)} (+ .json) · cases {d['cases']['total']} · bugs {len(d['bugs'])} — "
                     f"now write ## Summary and ## Risks and open questions, then run check")
        _common.emit({"gate": GATE, "mode": "build", "status": "pass", "md": cfg.rel(md), "json": cfg.rel(js),
                      "key": d["key"]})
        return _common.EXIT_OK
    probs = check(cfg, d, md, js)
    _common.info(f"run report check: {cfg.rel(md)} · problems {len(probs)}")
    return _common.verdict(GATE, probs, mode="check", md=cfg.rel(md), json=cfg.rel(js), key=d["key"])


if __name__ == "__main__":
    _common.run(main)
