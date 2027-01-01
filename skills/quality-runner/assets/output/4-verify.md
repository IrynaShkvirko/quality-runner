# P4 · Verify — phase output

## Gate P4 → P5

Skeleton — [_gate-report.md](_gate-report.md). Phase question: **what the code shows before the first click and what
is left for live verification.**

**Numbers line:** cases · ✅ closed by the code · 🔴 the code shows a bug · 🟡 partial · 🔵 live only → how many go to
live verification.

**In the table — first of all:** bugs visible from the code — as a consequence for the human; bugs wider than the
ticket; cases that "pass" only because the check does not exist yet (repeat after the fix); cases that must be
rewritten because they expect a state the system does not create (`REQUIRES CASE REWORD`).

**Decision:** OK on the live verification plan — how many cases, under which roles, what test data and what on the
environment we do not touch. The remainder list with reasons is in the TC file.

The example is in English; the report's prose is written in `cfg.project.language`, the fixed strings stay as shown.

<example>
## P4 · By the code — order-rename
`33 cases: 5 ✅ · 4 🔴 · 15 🟡 · 9 🔵 → 28 to live verification`

**Conclusion:** Even before the first click the code shows 3 bugs. Two of them are wider than they seemed: they also affect creating an order.

| What we found | Why it matters |
|---|---|
| The delete dialog of an order without a name will show "null" | The manager sees technical garbage instead of the order number |
| There is no length limit and duplicates are allowed — both on rename and on create | The ticket must be wider than just "rename" |
| 4 cases "pass" only because the check does not exist yet | After the fix they must be repeated |

**Decision:** OK on the live verification plan? 28 cases, 3 accounts, test orders with the `QA-LIVE-{date}-` marker (the `channels.test_data_prefix` of the project), nothing is changed in the test org. *I recommend this.*

Context freshness: unchanged since 2026-11-07T10:15Z
Tokens: P4 3.05M (input 30k · output 120k · cache write 610k · cache read 2.29M) · run 8.43M · API-equivalent cost: P4 $5.40 · run $18.32 (list prices as of 2026-12-01) · ⚠ budget: run $18.32 of $20.00 (92%)
Security: quarantined 1 (kept 1) · code suspects 2 · blocked hosts 0 · blocked commands 0

Details: Test-case file (a verdict next to each case, the remainder at the end) · note, section 6
</example>
