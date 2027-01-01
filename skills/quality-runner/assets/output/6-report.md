# P6 · Report — phase output

## Closing gate

Skeleton — [_gate-report.md](_gate-report.md). Phase question: **is the feature good and what do we file.** The
conclusion is the vision verdict: the only thing a manager will read.

**Numbers line:** bugs → tickets · awaiting decision · cases live · closed by code.

**Table:** one row per bug — left the essence and severity, right the consequence for the human. Bugs that
await a decision — also a row, with a note. As many rows as there are bugs.

**Security backlog line** (fixed string, before the module matrix line): `Security backlog: N — {each entry this run
added, a few words}`, `Security backlog: 0` when none. The human can move any entry to the bugs at this gate (one
decision item says so); with `qa.no_ui_findings = ask` each no-UI finding is a decision item of its own.
`check-gate-report.py` fails a Phase 6 report without this line.

**Module matrix line** (fixed string, right before `Details:`): `Module matrix: {what the closure does with
cfg.qa.coverage_matrix — the row it updates after your OK | skipped — the reason}`, e.g. `skipped — no module matrix
(qa.coverage_matrix = none)`. The closure step is easy to drop when nothing reminds of it; `check-gate-report.py`
fails a Phase 6 report without this line.

**Decision:** a separate number for each bug, with a recommended severity — approval is one by one, not
in bulk (`single-approval`: one closing OK, [SKILL.md](../../SKILL.md)). Decision items beyond the first do not count toward the 15-line limit. The full report (5 blocks, repro
steps) — in note §6; ticket drafts — in chat, in `cfg.project.language` ([6-report.md](../../phases/6-report.md) Step 6).

The example is in English; the report's prose is written in `cfg.project.language`, the fixed strings stay as shown.

<example>
## P6 · Report — order-rename
`5 bugs → 4 tickets · 1 awaits PM · 23 cases live · 5 by code`

**Conclusion:** Renaming your own orders works. The weak spot is the rules for the name itself, and the ticket's main question awaits a PM decision.

| What we found | Why it matters |
|---|---|
| Two orders can have the same name — **Normal** | Orders of one customer share a number, so the name is the only thing that tells them apart |
| Name has no length limit — Low | The header stretches to 4–7 lines |
| "null" in the delete dialog — Low | The manager sees meaningless text |
| Edit saves the name after a colleague completed or deleted the order — Low | Orders that are already closed get changed |
| A name in one organization blocks an imported order of another — needs-info | Awaits a PM decision together with the question about the import |

**Decision:**
1. Duplicate names — Normal, file it? *I recommend yes.*
2. Length limit — Low, file it? *I recommend yes.*
3. "null" in the delete dialog — Low, file it? *I recommend yes.*
4. Edit after completion or deletion — Low, file it? *I recommend yes.*
5. Blocking of imported orders — hold until the PM answers? *I recommend yes.*

Security backlog: 0
Module matrix: After your OK, the orders row becomes deep-tested with 23 live cases and 4 bugs
Context freshness: unchanged since 2026-11-07T10:15Z
Tokens: P6 0.96M (input 8.1k · output 52k · cache write 140k · cache read 760k) · run 12.10M · API-equivalent cost: P6 $2.31 · run $25.11 (list prices as of 2026-12-01)
Security: quarantined 2 (released 1 · kept 1) · code suspects 2 · blocked hosts 1 (cdn.tracker.example) · blocked commands 0

Details: Note, section 6 (bugs with repro steps) · ticket drafts in chat
</example>
