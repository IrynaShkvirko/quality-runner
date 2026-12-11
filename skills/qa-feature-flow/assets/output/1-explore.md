# P1 · Explore — phase output

## Gate P1 → P2

Skeleton — [_gate-report.md](_gate-report.md). Phase question: **what the feature does now and where the boundary of
what we test lies.**

**Numbers line:** commits under the ticket · roles · surfaces (places in the UI) · task requirements found in the map
("N of the task's requirements, X in the map"; no task — do not show) · not covered by the checks (from the output of
`scripts/anchors-check.py` and `scripts/task-commits-check.py`; no verdict — say so) · data volume on the environment,
if it matters for the feature.

**In the table — first of all:**
- whether there are code changes under the ticket (none — we test behavior that already exists);
- discrepancies between the old and the new implementation;
- prohibitions held only by the UI (the server does not check → a no-UI finding; Phase 2 routes it by
  `cfg.qa.no_ui_findings`);
- what the checks did not cover and task requirements missing from the map — by name;
- the "⚠️ SCOPE BOUNDARY" line from the check — as a scope question;
- what gets in the way of testing: environment defects, "System boundaries" that cannot be checked here, "Knowledge
  limits", a source of truth other than the one in the ticket.

**Decision:** scope — what is in, what is regression only, what is excluded and why. This is exactly what the human
decides: code completeness is proven by the checks, not by the human.

**For cross-check** (under the report, mandatory): surfaces in the user's words — one line, comma-separated.

The example is in English; the report's prose is written in `cfg.project.language`, the fixed strings stay as shown.
Its numbers line omits "task requirements in the map" and "not covered by the checks"; a live report has them.

<example>
## P1 · As is — order-rename
`0 commits under the ticket · 3 roles · 14 places where the name is shown · 186 CRM-imported orders in the demo org`

**Conclusion:** only an order created in the product can be renamed. An order imported from the external CRM cannot be renamed, and that is deliberate.

| What we found | Why it matters |
|---|---|
| There is not a single commit under the ticket | We test behavior that already exists |
| The new form accepts an empty, a very long and a duplicate name; the old one did not | Regression: two orders can have the same name |
| The ban for User is held only by the interface | The server does not check it, while the docs promise a refusal; Phase 2 decides bug or security backlog by the project setting |

**Decision:** scope — renaming, the restriction for imported orders and the places where the name is shown. Due date and Tag — regression only. *I recommend this.*

Details: note §2 (map, anchors, system boundaries) · note §4 (scope)

**For cross-check:** the name is changed via Edit in the "⋮" menu of the order header; it is shown in the order header, breadcrumbs, the delete dialog, order tables, cards, the kanban board, global search, "My orders", the order report and print, Activity, notifications.
</example>
