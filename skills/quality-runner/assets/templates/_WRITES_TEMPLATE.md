# Tracker writes — {feature}

<!-- Phase 6 (phases/6-report.md, Steps 4, 6, 7 and Closure). Fixed strings: references/markers.md §"Writes file".
     Check before the P6 commit: python3 scripts/checks/check-writes.py --feature {feature}
     A write is recorded right after it happens; before any write, look here first — a recorded write is never repeated. -->

## Duplicate search

One row per finding of the run's bug table. Query: the exact JQL, or `not searched: {reason}`. Opened: the candidates
read in full (at most `tracker.dedup_open`), or `—`. Decision (the human's): `new-bug`, `duplicate of {KEY}`,
`needs-info`, `not-a-bug`.

| Finding | Query | Results | Opened | Decision |
|---|---|---|---|---|
| BUG-1 | project = {PROJ} AND issuetype = Bug AND text ~ "{key words}" AND created >= -180d ORDER BY updated DESC | {N} | {KEY, KEY} | new-bug |

## Bugs

One row per `new-bug`. Ticket: the created key · `human: {KEY}` (the human created it) · `not-filed: {reason}`.

| Finding | Title | Ticket |
|---|---|---|
| BUG-1 | {title} | {KEY} |

## Writes

Every write to the tracker, in order. Kind: `bug`, `link`, `comment`. Result: the key or URL returned, `ok`, or
`failed: {error}`.

| Time | Kind | Target | Finding | Result |
|---|---|---|---|---|
| {YYYY-MM-DDTHH:MMZ} | bug | {PROJ} | BUG-1 | {KEY} |
| {…} | link | {KEY} → {feature} (relates to) | BUG-1 | ok |
| {…} | comment | {feature} | summary | {comment URL} |
