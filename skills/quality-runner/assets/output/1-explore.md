# P1 · Explore — phase output

## Gate P1 → P2

Skeleton — [_gate-report.md](_gate-report.md). Phase question: **what the feature does now and where the boundary of
what we test lies.**

**Numbers line:** commits under the ticket · roles · surfaces (places in the UI) · task requirements found in the map
("N of the task's requirements, X in the map"; no task — do not show) · not covered by the checks (from the output of
`scripts/cases/anchors-check.py` and `scripts/checks/task-commits-check.py`; no verdict — say so) · context items from the output of
`scripts/checks/check-context.py` (complete · truncated · not accessible · skipped) · data volume on the environment, if it
matters for the feature.

**In the table — first of all:**
- whether there are code changes under the ticket (none — we test behavior that already exists);
- discrepancies between the old and the new implementation;
- prohibitions held only by the UI (the server does not check → a no-UI finding; Phase 2 routes it by
  `cfg.qa.no_ui_findings`);
- what the checks did not cover and task requirements missing from the map — by name;
- a run started from a pull request: which PR, its head commit, whether the environment runs it; without a ticket —
  a row saying that rules can be confirmed only from the code;
- context gaps that change what can be tested (a source that did not connect, a linked ticket that could not be read)
  — as rows, when they matter for the decision;
- the "⚠️ SCOPE BOUNDARY" line from the check — as a scope question;
- what gets in the way of testing: environment defects, "System boundaries" that cannot be checked here, "Knowledge
  limits", a source of truth other than the one in the ticket.

**Decision:** scope — what is in, what is regression only, what is excluded and why. This is exactly what the human
decides: code completeness is proven by the checks, not by the human.

**Context gaps line** (mandatory, `scripts/checks/check-gate-report.py` checks it): the `Context gaps:` line exactly as
`scripts/checks/check-context.py check` printed it — `Context gaps: none`, or every source that is not connected, every item
not read fully and every link not read, with the reason. No context file → `Context gaps: no context file — {reason}`.

**For cross-check** (under the report, mandatory): surfaces in the user's words — one line, comma-separated.

The example is in English; the report's prose is written in `cfg.project.language`, the fixed strings stay as shown.
Its numbers line omits "task requirements in the map" and "not covered by the checks"; a live report has them.

<example>
## P1 · As is — order-rename
`0 commits under the ticket · 3 roles · 14 places where the name is shown · 186 CRM-imported orders in the test org`

**Conclusion:** Only an order created in the product can be renamed. An order imported from the external CRM cannot be renamed, and that is deliberate.

| What we found | Why it matters |
|---|---|
| There is not a single commit under the ticket | We test behavior that already exists |
| The new form accepts an empty, a very long and a duplicate name; the old one did not | Regression: two orders can have the same name |
| The ban for User is held only by the interface | The server does not check it, while the docs promise a refusal; Phase 2 decides bug or security backlog by the project setting |

**Decision:** Scope — renaming, the restriction for imported orders and the places where the name is shown. Due date and Tag — regression only. *I recommend this.*

Context gaps: github not-configured (fallback: none · no pull requests read)
Tokens: P1 1.86M (input 21k · output 64k · cache write 412k · cache read 1.36M) · run 1.86M · API-equivalent cost: P1 $4.12 · run $4.12 (list prices as of 2026-12-01)
Security: quarantined 1 (kept 1) · code suspects 2 · blocked hosts 0 · blocked commands 0

Details: Note, section 2 (map, anchors, system boundaries) · note, section 4 (scope)

**For cross-check:** the name is changed via Edit in the "⋮" menu of the order header; it is shown in the order header, breadcrumbs, the delete dialog, order tables, cards, the kanban board, global search, "My orders", the order report and print, Activity, notifications.
</example>
