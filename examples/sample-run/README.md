# Sample run: DEMO-12 "Rename an order", Phases 1–4

What qa-feature-flow produced on the [demo app](../demo-app/README.md), by following the
[README quick start](../../README.md#quick-start-the-demo-in-10-minutes) literally in a clean folder. Nothing here is
written by hand. The files are copied from that run folder with only two changes: machine paths are replaced by
`~/qa-demo` / `~/qa-feature-flow` / `{agent temp}`, and one host notice unrelated to the run is removed.

**Spoiler:** this shows the planted bug. Run the demo yourself first if you want to find it on your own.

> **Produced under the old routing rule.** This run predates 0.5.0. Then every finding a role could reach only by a
> direct request went to the security backlog — what `qa.no_ui_findings = "ui-only-bug-in-security"` does now — so
> the gate reports here keep the planted bug (a viewer renames through the server; the docs promise `403`) in the
> security backlog, "not in this run's bug list". With the 0.5.0 default `bug-with-oracle` the same finding is a bug of
> the feature: the docs state the refusal, so Phase 2 puts the rule on the decision list, Phase 3 writes a
> request-level case with a control, and Phase 6 drafts a ticket labeled `🔑 no UI · oracle`
> ([config.md](../../skills/qa-feature-flow/references/config.md) "No-UI findings"). The files are left as the run
> wrote them.

## How it was run

| | |
|---|---|
| Date | 2026-11-07 |
| Package version | pre-0.2.0, 2026-11-07 (file layout and markers are unchanged since; on 0.4.0 the coverage-map, decision-list and verdict checks below give the same results) |
| Agent | Claude Code 2.1.287, model `claude-opus-5-5`, plugin loaded with `--plugin-dir` (hooks active, level L2) |
| Mode | `claude -p` (non-interactive). Each phase ran in a **fresh session** with `/qa-feature-flow:qa-feature-flow DEMO-12 web`; the gate answer was given by resuming that session |
| The human | the answers were given by the maintainer who made the sample, playing the QA engineer; they are quoted verbatim in [gate-reports.md](gate-reports.md) |
| Permissions | file reads/writes in the run folder; shell limited to `python3`, `git`, `curl`, `cat`, `mktemp` |
| Cost | Phase 1 $2.70 · Phase 2 $3.78 · Phase 3 $4.21 · Phase 4 $6.16 (≈ $16.85 in total, API prices; each figure includes the resumed answer turn) |

The run folder's own git history (one commit per gate, as the method requires):

```
P4: static pre-flight of DEMO-12 order rename — 53 verdicts (12 pass, 7 bug, 29 partial, 5 live), remainder 41; gate passed
P3: test cases of DEMO-12 order rename — 53 cases, coverage map 150 rows, 3 bug candidates; gate passed
P2: business rules of DEMO-12 order rename — 17 rules, decision list, skeptic audit; gate passed
P1: add the run events file; correct the journal's enforcement-level line
P1: discovery of DEMO-12 order rename (web) — map, anchors, limits; scope agreed at gate
QA workspace for the orders demo
```

## Files

| File | Written by | What to look at |
|---|---|---|
| [gate-reports.md](gate-reports.md) | every phase | the report at each gate and the human's answer; in Phase 1 also the stop hook returning the turn |
| [qa/feature-notes/orders/DEMO-12.md](qa/feature-notes/orders/DEMO-12.md) | Phases 1–4 | §2 code map and anchors · §3 decision list, purpose, 17 rules · §5 knowledge limits · §6 bug candidates |
| [qa/test-cases/orders/regression-v1.0.md](qa/test-cases/orders/regression-v1.0.md) | Phases 3–4 | coverage map (150 rows) · 53 cases · a `Static verdict` under each case · the Remainder at the end |
| [qa/feature-flow/runs/2026-11-07-orders-web.md](qa/feature-flow/runs/2026-11-07-orders-web.md) | Phases 1–4 | the run journal: provenance of every measurement, what the skill got right, where it chafed |
| [qa/security-backlog.md](qa/security-backlog.md) | Phase 2 | the server-side finding no screen can reach (with the 0.5.0 default `qa.no_ui_findings = "bug-with-oracle"` it is a bug of the feature instead — see the note above) |

Not copied: the events file `{run}.events.jsonl` (machine names and session ids) and the tag dictionary (Phase 3 added
tags to it; the rest is the template).

## What the run found

| Finding | Phase | Planted? |
|---|---|---|
| A viewer can rename an order by calling the server directly; only the page hides the button, while the docs promise `403` | 1 (map), 2 (rule), 4 (confirmed by code); routed to the security backlog under the old rule; a feature bug with the 0.5.0 default setting | **yes** — the planted bug |
| A name with angle brackets is shown wrongly in the list, and markup in a name runs in colleagues' browsers (the list is built with `innerHTML`) | 2, 4 | no |
| The same-name check ignores case only for plain letters (accented capitals may pass) | 2 (to be decided live) | no |
| A cancelled order keeps its name forever: no other order of the shop can reuse it | 2 (question to the PM) | no |
| Pressing OK without editing shows "Saved" and records you as the last person who renamed the order | 3 | no |
| A direct request with `"name": null` renames the order to "None"; a malformed request gets no answer | 4 | no |

## Checks on the artifacts

Run in the run folder after Phase 4 (`S` = `skills/qa-feature-flow/scripts`):

| Command | Exit | Result |
|---|---|---|
| `python3 S/check-coverage-map.py qa/test-cases/orders/regression-v1.0.md --note qa/feature-notes/orders/DEMO-12.md --summary` | 0 | 53 cases · 150 map rows (rules 87 / human 12 / anchors 45 / boundary 2 / permission 4) · excluded 17 |
| `python3 S/check-tc-tags.py qa/test-cases/orders/regression-v1.0.md` | 0 | 53 cases, all tagged, no violations |
| `python3 S/check-decision-list.py` | 0 | 1 note checked, 0 problems |
| `python3 S/check-tc-verdicts.py qa/test-cases/orders/regression-v1.0.md` | 2 | 41 cases without a verdict — expected: they wait for Phase 5; 12 are closed statically |
| `python3 S/check-gate-report.py --file <the four reports>` | 2 | Phases 1, 3, 4 reports are 1533–2395 characters against the 1500 limit; Phase 2 passes. The agent did not run this check before showing the reports |
| `python3 S/run-events.py show qa/feature-flow/runs/2026-11-07-orders-web.md` | 0 | 4 sessions, 5 gate commits, 4 sub-agents (1 skeptic in Phase 2, 3 verdictors in Phase 4), gates with the human's answers |

## Phase 5 was not run

Phase 4 sent 41 cases to live verification. About 30 of them go through the order page (the Rename button and the
browser's prompt), and the demo config has no browser channel (`channels.web.tool = "none"`), so for this demo they are
a manual list for a person. The remaining API cases are possible with the demo's own channel (`curl` with a bearer
token, state read by `tools/query.py`); they were not run for this sample. To run Phase 5 yourself, start the app and
continue with the same command in a fresh session; with a browser tool in your agent, set `channels.web.tool` first.

## What the run taught about the skill

Found in this run (from the run journal and from following the README). The first three were defects of the package;
they were fixed before 0.2.0:

- `anchors-check.py` returned "pass" while checking no routes: it read routers only from `.js`/`.ts` files, and the
  demo is Python. The agent counted the four routes by hand and recorded it. Fixed: the script reads Python routers.
- `skeptic-guard.py arm` armed "green" while closing no code, because the demo config had no
  `guards.skeptic_zones_web`. The agent noticed it, re-armed with `--deny`, and the skeptic was then refused the code.
  Fixed: `arm` now reports an arm that closes nothing as a violation, and the demo config sets the zones.
- The closing line suggested `/qa-feature-flow DEMO-12 web`; with the plugin the command is
  `/qa-feature-flow:qa-feature-flow DEMO-12 web`. Fixed: the closing line repeats the command that started the run.

What the gates did in this run:

- The blocked-claim stop gate (L2) caught the Phase 1 report saying a script "can't read" something without naming the
  attempt; the agent added an `attempt:` line.
- Gate reports ran over the length limit in three phases (see the checks above): the agent did not run
  `check-gate-report.py` before showing them.
