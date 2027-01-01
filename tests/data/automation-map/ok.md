# Automation — PROJ-12

- Repository: web
- Folder: e2e
- Language: typescript
- Branch: qa/PROJ-12-tests
- Approval: pending

## Cases

| Case | Test file | Status | Data created | Reason | Level | Why this level |
|---|---|---|---|---|---|---|
| PROJ-12/TC-1.1 | e2e/tests/orders.spec.ts | automate | one order | | ui | the form is the subject |
| PROJ-12/TC-1.2 | e2e/tests/orders.spec.ts | automate | — | | ui | the row is shown |
| PROJ-12/TC-1.3 | e2e/tests/orders.spec.ts | expected-failure | one order | PROJ-51 | api | a server answer |
| PROJ-12/TC-1.4 | e2e/tests/orders.spec.ts | expected-failure | — | PROJ-52 | api | a server answer |
| PROJ-12/TC-1.5 | — | left-out | — | failed, no filed bug | — | |
| PROJ-12/TC-1.6 | — | left-out | — | partly confirmed | — | |
| PROJ-12/TC-1.7 | — | left-out | — | blocked, never run | — | |
| PROJ-12/TC-1.8 | — | left-out | — | unverified | — | |
| PROJ-12/TC-1.9 | — | left-out | — | static only | — | |
| PROJ-12/TC-2.1 | — | left-out | — | deferred | — | |
| PROJ-12/TC-2.2 | — | left-out | — | no live verdict | — | |

## Screens

| Screen | Address | Elements | Cases |
|---|---|---|---|
| orders | /orders | New order button; Title field | PROJ-12/TC-1.1, PROJ-12/TC-1.2 |
| api | — | — | PROJ-12/TC-1.3, PROJ-12/TC-1.4 |

## Differences from the profile

- none

## New packages

- none
