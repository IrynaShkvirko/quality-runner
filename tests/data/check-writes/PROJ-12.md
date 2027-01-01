# Tracker writes — PROJ-12

## Duplicate search

| Finding | Query | Results | Opened | Decision |
|---|---|---|---|---|
| BUG-1 | project = PROJ AND issuetype = Bug AND text ~ "rename duplicate" AND created >= -180d ORDER BY updated DESC | 4 | PROJ-88, PROJ-91 | new-bug |
| BUG-2 | project = PROJ AND issuetype = Bug AND text ~ "viewer rename" AND created >= -180d | 1 | PROJ-77 | duplicate of PROJ-77 |
| BUG-3 | not searched: the Jira connection failed (fallback: human) | — | — | new-bug |

## Bugs

| Finding | Title | Ticket |
|---|---|---|
| BUG-1 | Two orders can get the same name | PROJ-130 |
| BUG-3 | Long name breaks the list | human: PROJ-131 |

## Writes

| Time | Kind | Target | Finding | Result |
|---|---|---|---|---|
| 2026-12-11T19:00Z | bug | PROJ | BUG-1 | PROJ-130 |
| 2026-12-11T19:00Z | link | PROJ-130 → PROJ-12 (relates to) | BUG-1 | ok |
| 2026-12-11T19:05Z | comment | PROJ-12 | summary | https://acme.atlassian.net/browse/PROJ-12?focusedCommentId=1 |
