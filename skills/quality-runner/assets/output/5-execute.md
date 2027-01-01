# P5 · Execute — phase output

## Pre-run gate (permission for actions in the live system)

Skeleton — [_gate-report.md](_gate-report.md). Question: **what exactly I will do on the environment, under which roles and with what data.**

**Numbers line** (in `cfg.project.language`): cards · cases · roles (accounts) · environment · test-data marker (`<channels.test_data_prefix>{date}-…`).

**In the table — first of all:** actions that change data; what we do not touch on the environment; plan risks (shared
org, an action that cannot be rolled back).

**Decision:** permission for the whole card plan with one OK.

**For cross-check** (under the report, mandatory) — the PLAN table of each card, fixed form:

**CARD-N "{flow name}" — PLAN (before the run)**

| # | Case idea / suspicion | Run role | Expected result |
|---|-----------------------|----------|-----------------|
| TC-X | {what we check, in one line} | **{role}** | {oracle; for a bug suspicion — *oracle:* … · *suspicion:* …} |

## Gate P5 → P6

Phase question: **what was confirmed live and what was left unverified.**

**Numbers line — always with two counters, even when they are zero:** cards · cases: ✅ · 🔴 · 🟡 ·
🟣 · ⚪ (scale — [principles.md](../../references/principles.md) "Glossary") · `❌ not executed: N` · `⚠️ unverified: N`.

**In the table — first of all:** what works in the main scenario; code suspicions that were confirmed;
new bugs; unexecuted and unverified — by name, with the reason in a few words. The rest of the 🚨 block (wrong run
role, test data not cleaned up, environment blind spots) — one line "What went wrong",
items separated by ` · `, a few words each; in full — in note §7.

**Decision:** what to do with the unexecuted (rerun or a deliberate blind spot — the human decides) and with
the test data. The RESULT tables per card and the "What went wrong" block are in note §7 (`Live execution log`).

<example>
## P5 · Live check — order-rename
`7 cards · 28 cases: 23 ✅ · 4 🔴 · ❌ not executed: 1 · ⚠️ unverified: 0`

**Conclusion:** Renaming your own orders works. All 3 suspicions from the code were confirmed, and one new bug was found.

| What we found | Why it matters |
|---|---|
| Saving, display everywhere, search, activity log, permissions, the ban for imported and completed orders — ✅ | The manager's main scenario works |
| Confirmed live: duplicates, the length limit, "null" | A regression against the old form |
| New bug: an open Edit window renames an already completed or deleted order and reports "success" | Data changes where the system promised "no further edits" |
| The "service bay" order type was not executed: the QA org has no such order, and creating one means changing the settings of a shared org | Low risk |

**Decision:**
1. "Service bay": enable it for the duration of the case or leave it as a blind spot? *I recommend leaving it.*
2. Keep the test orders until the tickets are filed? *I recommend keeping them: they are evidence for the developers.*

Context freshness: unchanged since 2026-11-07T10:15Z
Tokens: P5 2.71M (input 25k · output 88k · cache write 540k · cache read 2.06M) · run 11.14M · API-equivalent cost: P5 $4.48 · run $22.80 (list prices as of 2026-12-01)
Security: quarantined 2 (released 1 · kept 1) · code suspects 2 · blocked hosts 1 (cdn.tracker.example) · blocked commands 0

Details: Note, section 6 (findings with evidence), section 7 (cards) · run journal
</example>
