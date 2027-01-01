# P3 · Design — phase output

## Gate P3 → P4

Skeleton — [_gate-report.md](_gate-report.md). Phase question: **is every rule, every human task and every surface
covered by a case or does it have a recorded reason why not.**

**Numbers line:** the output of `python3 scripts/cases/check-coverage-map.py {tc-file} --note {note} --summary` as is (cases ·
reference · map rows per axis · excluded · deferred · note rules) — do not recount this by hand. Two numbers the script
does not count; add them from the source: bug candidates — from note §6; for mobile — "second platform: N + M of T"
from the `**Number:**` line (derivation and reverse check — [3-mobile-sets.md](../../references/3-mobile-sets.md)).

**In the table — first of all, in the human's language, not rule and anchor ids:**
- the human tasks and surfaces the set covers — in the user's words ("the manager corrects the order name");
- where the risk is: the largest case groups and why; cases rare in manual testing (races, concurrent actions);
- what is excluded or deferred and why — by name; every scope cut is `deferred` with a date (no case written) or a
  reference stub with `Deferred reason:` (written briefly).

**Decision:** OK on the set and on the sample case — one sentence on why the sample matters (what the human will see
and what trace stays in the data; which boundaries are taken). The full sample and the coverage map are in the TC file.

The example is in English; the report's prose is written in `cfg.project.language`, the fixed strings stay as shown.

<example>
## P3 · Test cases — order-rename
`41 cases · 6 reference (Deferred reason) · 66 map rows (rules 24 / tasks 9 / anchors 31 / boundary 2) · 5 excluded · 2 deferred · 11 note rules · 4 bug candidates`

**Conclusion:** Every rule, every human task and every place where the name is shown is covered by a case or has a recorded reason why not.

| What we found | Why it matters |
|---|---|
| Tasks: the manager corrects the order name; the mechanic sees the new name on their card and on the kanban board; the admin sees it in the report and in print | Cases come from what people do, not from the buttons on the screen |
| The largest groups are the rules of the name itself (11) and the places where it is shown (14) | The main risk is in the name rules and where the name is shown |
| 4 cases on concurrent actions: a colleague completed or deleted the order while the Edit window was open | Such races are rarely checked manually |
| Sync with the external CRM cannot be reproduced on dev: 3 cases are reference, 2 deferred until the PM answers; global search is excluded — a separate module | This part of the risk is not checked, and that is marked honestly |

**Decision:** OK on the case set and on the sample TC-1.1? In the sample we prove the save by the new name staying after a reload and showing in the order list, not by a toast. The length limit is checked as a pair, as in the old form: 25 characters are accepted, 26 are not. *I recommend this.*

Context freshness: unchanged since 2026-11-07T10:15Z
Tokens: P3 1.12M (input 9.4k · output 71k · cache write 160k · cache read 880k) · run 5.38M · API-equivalent cost: P3 $1.95 · run $12.92 (list prices as of 2026-12-01)
Security: quarantined 1 (kept 1) · code suspects 2 · blocked hosts 0 · blocked commands 0

Details: Test-case file (sample TC-1.1, coverage map) · note, section 6 (bug candidates)
</example>
