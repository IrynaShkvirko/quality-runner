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

import datetime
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
    live = {verdict: 0 for verdict in ("passed", "failed", "candidate", "refuted_static", "blocked", "not_executed")}
    out = {"total": 0, "static_only": 0, "deferred": 0, "no_verdict": 0}
    ids = {"deferred": [], "blocked": [], "not_executed": [], "no_verdict": [], "failed": []}
    for i in range(1, len(parts), 2):
        tid, sec = parts[i], parts[i + 1]
        out["total"] += 1
        match = LIVE.search(sec)
        if match:
            mark = next((bucket for bucket in BUCKETS if match.group(1).startswith(bucket)), None)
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


def drafted_title(wpath: Path, finding: str) -> str:
    """The bug's title in the drafts file next to the writes file, or a dash."""
    path = wpath.with_suffix(".drafts.md")
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    match = re.search(rf"^## {re.escape(finding)} · (.+?)\s*$", text, re.M)
    return match.group(1).replace("|", "\\|") if match else "—"


def gather(cfg, args) -> dict:
    tc_text = _common.read_text(args.tc, "test-case file")
    cases, ids = count_cases(tc_text)
    date = args.date or datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d")
    run = args.run or f"{date}-{args.platform or 'all'}"
    project = str(cfg.get("project.name") or "project")
    key_t = str(cfg.get("reports.key") or "{project}/{module}/{feature}/{run}")
    key = key_t.format(project=slug(project), module=slug(args.module), feature=slug(args.feature), run=slug(run),
                       date=date, platform=slug(args.platform or "all"))
    links = {"test_cases": cfg.rel(args.tc)}
    bugs, dups, writes_ok = [], [], False
    try:
        wpath = cfg.path("tracker.write_log", feature=args.feature)
    except _config.ConfigError:
        wpath = None
    if wpath and wpath.is_file():
        writes_text = wpath.read_text(encoding="utf-8")
        writes_ok = True
        links["writes"] = cfg.rel(wpath)
        for row in table(section(writes_text, "Bugs")):
            if len(row) >= 3:
                title = row[2]
                status = ("created" if re.fullmatch(r"[A-Z][A-Z0-9]+-\d+", title) else
                          "created by hand" if title.lower().startswith("human:") else "not filed")
                bugs.append({"finding": row[0], "title": row[1], "ticket": title, "status": status})
        listed = {bug["finding"] for bug in bugs}
        for row in table(section(writes_text, "Duplicate search")):
            if len(row) >= 5 and row[4].startswith("duplicate of"):
                dups.append({"finding": row[0], "of": row[4][len("duplicate of"):].strip()})
            elif len(row) >= 5 and row[4].startswith("new-bug") and row[0] not in listed:    # no ticket so far
                bugs.append({"finding": row[0], "title": drafted_title(wpath, row[0]), "ticket": "—",
                             "status": "waiting for approval"})
    gaps, fresh, prs = "Context gaps: no context file", "Context freshness: no context file", []
    try:
        cpath = cfg.path("context.file", feature=args.feature)
    except _config.ConfigError:
        cpath = None
    if cpath and cpath.is_file():
        links["context"] = cfg.rel(cpath)
        _, summ = _context.check_file(cfg, cpath)
        gaps = summ["gaps_line"]
        context_text = cpath.read_text(encoding="utf-8")
        prs = [match.group(1) for match in re.finditer(r"^### CTX-\d+ · pr · (.+?)\s*$", context_text, re.M)]
        log = table(section(context_text, "Freshness"))
        fresh = (log[-1][2] if log and len(log[-1]) > 2 and log[-1][2].startswith("Context freshness:")
                 else "Context freshness: not checked after Phase 1")
    try:
        links["note"] = cfg.rel(cfg.path("qa.feature_notes", module=args.module, feature=args.feature))
    except _config.ConfigError:
        pass
    ticket = args.feature if re.fullmatch(r"[A-Z][A-Z0-9]+-\d+", args.feature) else None
    return {"schema": SCHEMA, "project": project, "module": args.module, "feature": args.feature, "ticket": ticket,
            "pull_requests": prs, "platform": args.platform or "", "environment": args.env or "", "build": args.build or "",
            "date": date, "run": run, "key": key, "cases": cases, "bugs": bugs, "duplicates": dups,
            "bugs_recorded": writes_ok, "context": {"gaps": gaps, "freshness": fresh},
            "usage": usage_data(cfg, run, getattr(args, "upto", None)), "links": links,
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
    upto = upto or max((event.get("ts") or "" for event in evs), default="")
    summary = _events.summarize([event for event in evs if (event.get("ts") or "") <= upto])
    usage, prices = summary["usage"], _usage.Prices(cfg)
    run_acc = usage["run"]
    if not _usage.total(run_acc):
        return {"recorded": False, "reason": "the event file has no usage rows"}
    by_type = _usage.by_type(run_acc)
    out = {"recorded": True, "recorded_up_to": upto,
           "tokens": {"total": _usage.total(run_acc), "input": by_type["in"], "output": by_type["out"], "cache_write": by_type["cw"],
                      "cache_read": by_type["cr"], "without_split": run_acc["unsplit"]},
           "phases": {phase: _usage.total(acc) for phase, acc in usage["phases"].items()},
           "api_equivalent_cost": None, "cost_lower_bound": False, "unpriced_models": [],
           "currency": prices.currency, "prices_as_of": prices.as_of or None}
    if prices.table:
        cost, miss = prices.cost(run_acc)
        out.update(api_equivalent_cost=round(cost, 2), cost_lower_bound=bool(miss or run_acc["unsplit"]),
                   unpriced_models=miss, phase_costs={phase: round(prices.cost(acc)[0], 2) for phase, acc in usage["phases"].items()})
    return out


def usage_block(usage: dict) -> str:
    if not usage.get("recorded"):
        return f"Tokens: not recorded — {usage.get('reason')}."
    tokens, fmt = usage["tokens"], _usage.fmt_tokens
    cost = "not configured" if usage["api_equivalent_cost"] is None else \
        ("≥ " if usage["cost_lower_bound"] else "") + _usage.money(usage["api_equivalent_cost"], usage["currency"])
    rows = ("| Tokens | Input | Output | Cache write | Cache read | Without a split | API-equivalent cost |\n"
            "|---|---|---|---|---|---|---|\n"
            f"| {fmt(tokens['total'])} | {fmt(tokens['input'])} | {fmt(tokens['output'])} | {fmt(tokens['cache_write'])} | {fmt(tokens['cache_read'])} | "
            f"{fmt(tokens['without_split'])} | {cost} |")
    phase_costs = usage.get("phase_costs") or {}
    phases = " · ".join(f"{phase} {fmt(total)}" + (f" ({_usage.money(phase_costs[phase], usage['currency'])})" if phase in phase_costs else "")
                        for phase, total in usage["phases"].items())
    note = ("API-equivalent cost = tokens × list prices" + (f" as of {usage['prices_as_of']}" if usage["prices_as_of"] else "")
            + " — what the same calls would cost through the API, not a bill."
            if usage["api_equivalent_cost"] is not None else "No token prices configured ([pricing.models]).")
    if usage["unpriced_models"]:
        note += " No price for " + ", ".join(usage["unpriced_models"]) + "."
    return f"{rows}\n\nBy phase: {phases}\n\n{note} Recorded up to {usage['recorded_up_to']}."


def blocks(data: dict) -> dict[str, str]:
    cases, live = data["cases"], data["cases"]["live"]
    numbers = ("| Cases | Passed live | Failed live | Bug candidates | Refuted by live | Blocked | Not executed | "
               "Confirmed from the code only | Deferred | No verdict |\n|---|---|---|---|---|---|---|---|---|---|\n"
               f"| {cases['total']} | {live['passed']} | {live['failed']} | {live['candidate']} | {live['refuted_static']} | "
               f"{live['blocked']} | {live['not_executed']} | {cases['static_only']} | {cases['deferred']} | {cases['no_verdict']} |")
    if not data["bugs_recorded"]:
        bugs = "Bugs: not recorded — no writes file for this feature."
    elif not data["bugs"]:
        bugs = "No new bugs."
    else:
        bugs = "| Finding | Title | Ticket | Status |\n|---|---|---|---|\n" + "\n".join(
            f"| {bug['finding']} | {bug['title']} | {bug['ticket']} | {bug['status']} |" for bug in data["bugs"])
    if data["duplicates"]:
        bugs += "\n\nDuplicates of existing tickets: " + ", ".join(f"{dup['finding']} → {dup['of']}" for dup in data["duplicates"])
    ids = data["_ids"]
    not_closed = [f"- {label}: {len(ids[bucket])}" + (f" ({', '.join(ids[bucket])})" if ids[bucket] else "")
          for bucket, label in (("blocked", "Blocked by the environment"), ("not_executed", "Not executed"),
                           ("deferred", "Deferred"), ("no_verdict", "No verdict"))]
    sources = f"- {data['context']['gaps']}\n- {data['context']['freshness']}"
    links = "\n".join(f"- {bucket.replace('_', ' ').capitalize()}: `{value}`" for bucket, value in data["links"].items())
    return {"numbers": numbers, "bugs": bugs, "not-covered": "\n".join(not_closed), "usage": usage_block(data["usage"]),
            "sources": sources, "links": links}


def gen(name: str, body: str) -> str:
    return f"<!-- generated:{name} -->\n{body}\n<!-- /generated:{name} -->"


def render(data: dict) -> str:
    sections = blocks(data)
    head = " · ".join(part for part in (f"project {data['project']}", f"module {data['module']}",
                                  f"platform {data['platform']}" if data["platform"] else "",
                                  f"environment {data['environment']}" if data["environment"] else "",
                                  f"build {data['build']}" if data["build"] else "", f"date {data['date']}", f"run {data['run']}") if part)
    prs = f"\n> Pull requests: {', '.join(data['pull_requests'])}" if data["pull_requests"] else ""
    return (f"# Run report — {data['feature']}\n\n> {head}{prs}\n\n## Summary\n\n{SUMMARY_PH}\n\n## Numbers\n\n"
            f"{gen('numbers', sections['numbers'])}\n\n## Bugs\n\n{gen('bugs', sections['bugs'])}\n\n## Not covered\n\n"
            f"{gen('not-covered', sections['not-covered'])}\n\n## Risks and open questions\n\n{RISKS_PH}\n\n"
            f"## Tokens and API-equivalent cost\n\n{gen('usage', sections['usage'])}\n\n## Sources\n\n"
            f"{gen('sources', sections['sources'])}\n\n## Links\n\n{gen('links', sections['links'])}\n")


def paths(cfg, key: str) -> tuple[Path, Path]:
    base = cfg.abs(str(cfg.get("reports.dir") or "qa-work/reports/")) / key
    return base.with_suffix(".md"), base.with_suffix(".json")


def public(data: dict) -> dict:
    return {key: value for key, value in data.items() if not key.startswith("_")}


def check(cfg, data: dict, md_path: Path, json_path: Path) -> list[str]:
    text = _common.read_text(md_path, "run report")
    probs = []
    for name, body in blocks(data).items():
        match = re.search(rf"<!-- generated:{re.escape(name)} -->\n(.*?)\n<!-- /generated:{re.escape(name)} -->", text, re.S)
        if not match:
            probs.append(f"the generated block `{name}` is missing")
        elif match.group(1).strip() != body.strip():
            probs.append(f"the generated block `{name}` differs from the artifacts — run `build` again instead of editing it")
    for name, placeholder in (("Summary", SUMMARY_PH), ("Risks and open questions", RISKS_PH)):
        body = section(text, name).strip()
        if not body or placeholder in body:
            probs.append(f"`## {name}` is not written (replace the placeholder)")
            continue
        for pattern, what in ((_wording.FILE_LINE, "code address"), (_wording.JARGON, "method jargon")):
            hits = sorted(set(pattern.findall(body)))
            if hits:
                probs.append(f"`## {name}`: {what} — {', '.join(hits[:5])} (the report is for people outside the run)")
        data["summary" if name == "Summary" else "risks"] = body
    if not probs:
        json_path.write_text(json.dumps(public(data), ensure_ascii=False, indent=1), encoding="utf-8")
    return probs


def publish(cfg, data: dict, md_path: Path, json_path: Path, target: str, dry: bool) -> dict:
    pub = _publish.target(cfg, target)          # the target's kind decides how (_publish.KINDS)
    for path in (md_path, json_path):
        if not path.is_file():
            raise _common.InputError(f"{path} does not exist — run build and check first")
    return pub.publish({"md": md_path, "json": json_path}, {"md": str(md_path), "json": str(json_path), "key": data["key"],
                                                "feature": data["feature"]}, dry)


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("run-report.py", __doc__, "run-report.py build|check --feature KEY --module M --tc FILE "
                            "[...] | run-report.py publish --feature KEY --module M --target NAME [...]")
    parser.add_argument("mode", choices=["build", "check", "publish"])
    parser.add_argument("--feature", required=True)
    parser.add_argument("--module", required=True)
    parser.add_argument("--tc", help="build/check: the test-case file")
    parser.add_argument("--platform", default="")
    parser.add_argument("--env", default="")
    parser.add_argument("--build", default="")
    parser.add_argument("--run", default="")
    parser.add_argument("--date", default="")
    parser.add_argument("--target", help="publish: the [[reports.publish]] name")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    cfg = _config.load(cfg_arg)
    if args.mode == "publish":
        if not args.target:
            raise _common.UsageError("publish needs --target NAME")
        date = args.date or datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d")
        run = args.run or f"{date}-{args.platform or 'all'}"
        key = str(cfg.get("reports.key") or "{project}/{module}/{feature}/{run}").format(
            project=slug(str(cfg.get("project.name") or "project")), module=slug(args.module), feature=slug(args.feature),
            run=slug(run), date=date, platform=slug(args.platform or "all"))
        md_path, json_path = paths(cfg, key)
        out = publish(cfg, {"key": key, "feature": args.feature}, md_path, json_path, args.target, args.dry_run)
        _common.info(f"publish {args.target}: " + (" ".join(out["command"]) if args.dry_run else (out.get("url") or "done, no URL returned")))
        _common.emit({"gate": GATE, "mode": "publish", "status": "pass", **out})
        return _common.EXIT_OK
    if not args.tc:
        raise _common.UsageError(f"{args.mode} needs --tc FILE")
    if args.mode == "check":                               # recount the usage rows the page was built from
        args.upto = None
        previous = gather(cfg, args)
        md0 = paths(cfg, previous["key"])[0]
        match = UPTO.search(md0.read_text(encoding="utf-8")) if md0.is_file() else None
        args.upto = match.group(1) if match else None
    data = gather(cfg, args)
    md_path, json_path = paths(cfg, data["key"])
    if args.mode == "build":
        md_path.parent.mkdir(parents=True, exist_ok=True)
        if md_path.exists():
            text = md_path.read_text(encoding="utf-8")
            if "<!-- generated:usage -->" not in text and "\n## Sources" in text:   # a page built before T4
                text = text.replace("\n## Sources", "\n## Tokens and API-equivalent cost\n\n"
                                    + gen("usage", "") + "\n\n## Sources", 1)
            for name, body in blocks(data).items():         # keep the written sections, refresh the numbers
                text = re.sub(rf"(<!-- generated:{re.escape(name)} -->\n).*?(\n<!-- /generated:{re.escape(name)} -->)",
                              lambda match, body=body: match.group(1) + body + match.group(2), text, flags=re.S)
        else:
            text = render(data)
        md_path.write_text(text, encoding="utf-8")
        json_path.write_text(json.dumps(public(data), ensure_ascii=False, indent=1), encoding="utf-8")
        _common.info(f"run report: {cfg.rel(md_path)} (+ .json) · cases {data['cases']['total']} · bugs {len(data['bugs'])} — "
                     f"now write ## Summary and ## Risks and open questions, then run check")
        _common.emit({"gate": GATE, "mode": "build", "status": "pass", "md": cfg.rel(md_path), "json": cfg.rel(json_path),
                      "key": data["key"]})
        return _common.EXIT_OK
    probs = check(cfg, data, md_path, json_path)
    _common.info(f"run report check: {cfg.rel(md_path)} · problems {len(probs)}")
    return _common.verdict(GATE, probs, mode="check", md=cfg.rel(md_path), json=cfg.rel(json_path), key=data["key"])


if __name__ == "__main__":
    _common.run(main)
